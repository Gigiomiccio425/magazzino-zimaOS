"""Foto principale dei componenti: dalle pagine (creazione, scheda, scelta tra gli allegati) e da Claude (MCP)."""
import base64
import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.models import Attachment, AuditLog, Component
from app.services import photos
from tests.helpers import FETCH, get_csrf, sign_new
from tests.test_mcp import _call, _connect, _rpc


def _png(color="red") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 40), color).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        c.headers["X-CSRF-Token"] = get_csrf(c)
        sign_new(c, "Gigio", "segreto1")
        yield c


def test_create_with_photo_shows_in_detail_and_list(client, db):
    r = client.post("/components/new", headers=FETCH, data={"name": "SSD 870 EVO", "category": "SSD"},
                    files={"photo": ("ssd.png", _png(), "image/png")})
    assert r.status_code == 200, r.text
    c = db.query(Component).one()
    db.refresh(c)
    assert c.photo_id is not None
    att = db.get(Attachment, c.photo_id)
    assert att.entity_type == "component" and att.entity_id == c.id
    detail = client.get(f"/components/{c.id}").text
    assert f"/attachments/{att.id}/thumb" in detail and "Cambia" in detail and "Foto principale" in detail
    assert f"/attachments/{att.id}/thumb" in client.get("/components").text


def test_photo_upload_choose_and_fallback(client, db):
    c = Component(name="RAM", asset_tag="C-000001", attributes={})
    db.add(c)
    db.commit()
    assert "Carica" in client.get(f"/components/{c.id}").text
    # due input con lo stesso nome: il primo vuoto (galleria), il secondo con la foto (fotocamera)
    r = client.post(f"/components/{c.id}/photo", headers=FETCH,
                    files=[("photo", ("", b"", "application/octet-stream")), ("photo", ("a.png", _png(), "image/png"))])
    assert r.status_code == 200, r.text
    db.refresh(c)
    first = c.photo_id
    r = client.post(f"/components/{c.id}/photo", headers=FETCH, files={"photo": ("b.png", _png("blue"), "image/png")})
    db.refresh(c)
    second = c.photo_id
    assert second != first
    assert client.post(f"/components/{c.id}/photo/{first}", headers=FETCH).status_code == 200
    db.refresh(c)
    assert c.photo_id == first
    assert db.query(AuditLog).filter_by(entity_type="component", action="update").count() == 1
    # foto principale nel cestino: si usa l'ultima rimasta
    client.post(f"/attachments/{first}/delete", headers=FETCH)
    db.expire_all()
    assert photos.cover(db, c).id == second
    assert photos.cover_ids(db, [c]) == {c.id: second}


def test_photo_rejects_non_images(client, db):
    c = Component(name="Cavo", asset_tag="C-000002", attributes={})
    db.add(c)
    db.commit()
    r = client.post(f"/components/{c.id}/photo", headers=FETCH,
                    files={"photo": ("doc.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert r.status_code == 415
    assert db.query(Attachment).count() == 0
    assert client.post(f"/components/{c.id}/photo", headers=FETCH).status_code == 422
    other = Component(name="Altro", asset_tag="C-000003", attributes={})
    db.add(other)
    db.commit()
    client.post(f"/components/{other.id}/photo", headers=FETCH, files={"photo": ("x.png", _png(), "image/png")})
    att = db.query(Attachment).one()
    assert client.post(f"/components/{c.id}/photo/{att.id}", headers=FETCH).status_code == 422


def test_mcp_main_photo(client, db):
    tokens, _ = _connect(client, db)
    access = tokens["access_token"]
    b64 = base64.b64encode(_png()).decode()
    res = _rpc(client, access, "tools/call", {"name": "create_component", "arguments": {
        "name": "Noctua NH-D15", "category": "Dissipatore", "photo_base64": b64,
        "photo_filename": "noctua.png"}}).json()["result"]
    assert not res["isError"], res
    comp = json.loads(res["content"][0]["text"])
    assert comp["main_photo"]["filename"] == "noctua.png"
    tag = comp["tag"]
    # seconda foto: non diventa principale da sola, con set_as_main sì
    _, extra = _call(client, access, "add_photo", entity_type="component", ref=tag, filename="b.png",
                     data_base64=base64.b64encode(_png("blue")).decode())
    assert extra["main_photo"] is False
    _, chosen = _call(client, access, "set_main_photo", ref=tag, attachment_id=extra["attachment_id"])
    assert chosen["main_photo"]["attachment_id"] == extra["attachment_id"]
    _, full = _call(client, access, "get_component", ref=tag)
    assert [a["main_photo"] for a in full["attachments"]].count(True) == 1
    pic = _rpc(client, access, "tools/call", {"name": "get_photo", "arguments": {"ref": tag}}).json()["result"]
    assert pic["content"][0]["type"] == "image" and pic["content"][0]["mimeType"] == "image/webp"
    assert json.loads(pic["content"][1]["text"])["attachment_id"] == extra["attachment_id"]
    res, err = _call(client, access, "add_photo", entity_type="machine", ref="x", filename="a.png",
                     data_base64=b64, set_as_main=True)
    assert res["isError"]
    res, err = _call(client, access, "get_photo", ref=tag, attachment_id=999)
    assert res["isError"] and "non è una foto" in err
