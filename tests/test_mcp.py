"""Connettore Claude: OAuth 2.1 con PKCE, endpoint MCP, strumenti, link foto."""
import base64
import hashlib
import io
import json
import secrets
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.models import (AuditLog, Change, Component, Incident, Location, OAuthToken, Service, ServiceModule,
                        UploadLink)
from tests.helpers import get_csrf, sign_new

REDIRECT = "https://claude.ai/api/mcp/auth_callback"


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        c.headers["X-CSRF-Token"] = get_csrf(c)
        sign_new(c, "Gigio", "segreto1")
        yield c


def _pkce():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _connect(client, db, password="segreto1"):
    meta = client.get("/.well-known/oauth-authorization-server").json()
    assert meta["code_challenge_methods_supported"] == ["S256"]
    reg = client.post("/oauth/register", json={"client_name": "Claude", "redirect_uris": [REDIRECT]})
    assert reg.status_code == 201
    cid = reg.json()["client_id"]
    verifier, challenge = _pkce()
    params = {"client_id": cid, "redirect_uri": REDIRECT, "response_type": "code", "code_challenge": challenge,
              "code_challenge_method": "S256", "state": "xyz", "scope": "magazzino"}
    page = client.get("/oauth/authorize", params=params)
    assert page.status_code == 200 and "Collegare Claude" in page.text and "Gigio" in page.text
    from app.models import Operator
    op = db.query(Operator).one()
    r = client.post("/oauth/authorize", data={**params, "operator_id": str(op.id), "password": password,
                                              "decision": "allow", "csrf_token": client.headers["X-CSRF-Token"]},
                    follow_redirects=False)
    if r.status_code != 303:
        return r, None
    q = parse_qs(urlparse(r.headers["location"]).query)
    assert q["state"] == ["xyz"]
    tok = client.post("/oauth/token", data={"grant_type": "authorization_code", "code": q["code"][0], "client_id": cid,
                                            "redirect_uri": REDIRECT, "code_verifier": verifier})
    assert tok.status_code == 200, tok.text
    return tok.json(), cid


def _rpc(client, token, method, params=None, mid=1):
    return client.post("/mcp", json={"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}},
                       headers={"Authorization": f"Bearer {token}"})


def _call(client, token, name, **args):
    r = _rpc(client, token, "tools/call", {"name": name, "arguments": args}).json()["result"]
    return r, (json.loads(r["content"][0]["text"]) if not r["isError"] else r["content"][0]["text"])


def test_unauthorized_points_to_metadata(client):
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert r.status_code == 401 and "resource_metadata=" in r.headers["www-authenticate"]
    meta = client.get("/.well-known/oauth-protected-resource/mcp").json()
    assert meta["resource"].endswith("/mcp") and meta["authorization_servers"]


def test_wrong_password_and_deny(client, db):
    r, _ = _connect(client, db, password="sbagliata")
    assert r.status_code == 403 and "Password sbagliata" in r.text


def test_full_flow_tools_and_audit(client, db):
    tokens, cid = _connect(client, db)
    access = tokens["access_token"]
    init = _rpc(client, access, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                               "clientInfo": {"name": "t", "version": "1"}}).json()
    assert init["result"]["protocolVersion"] == "2025-06-18" and init["result"]["capabilities"]["tools"]
    assert client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"},
                       headers={"Authorization": f"Bearer {access}"}).status_code == 202
    names = {t["name"] for t in _rpc(client, access, "tools/list").json()["result"]["tools"]}
    assert {"create_component", "add_changelog", "find_models", "create_upload_link", "trash"} <= names

    shelf = Location(name="A-01", kind="ripiano")
    db.add(shelf)
    db.commit()
    res, comp = _call(client, access, "create_component", preset_id="kvr26n19s8-16", location="A-01",
                      serial_number="SN123", tags=["nuovo"])
    assert not res["isError"] and comp["object_code"] == "KVR26N19S8/16" and comp["location"] == "A-01"
    assert comp["stock_serial"].startswith("RAM-KIN-") and "ddr4" in comp["tags"] and "nuovo" in comp["tags"]
    res, err = _call(client, access, "get_component", ref="C-999999")
    assert res["isError"] and "non trovato" in err
    _call(client, access, "set_status", ref=comp["tag"], status="to_test")
    _, upd = _call(client, access, "update_component", ref=comp["ref_code"], notes="Da provare",
                   attributes={"Latenza (CL)": 19})
    assert upd["notes"] == "Da provare" and upd["attributes"]["Latenza (CL)"] == 19

    svc = Service(slug="immich", name="Immich")
    db.add(svc)
    db.flush()
    db.add(ServiceModule(service_id=svc.id, name="server", kind="web", current_version="v3.4.2"))
    db.commit()
    _, ch = _call(client, access, "add_changelog", service="immich", title="Aggiornato a 3.5", type="update",
                  version="v3.5.0", module="server", body_md="Backup fatto prima.",
                  links=[{"url": "https://github.com/immich-app/immich/releases/tag/v3.5.0"}])
    db.expire_all()
    assert db.get(Change, ch["change_id"]).version == "v3.5.0"
    assert db.query(ServiceModule).one().current_version == "v3.5.0"
    _, inc = _call(client, access, "open_incident", title="Immich lento", severity="SEV3", services=["Immich"])
    _call(client, access, "update_incident", incident_id=inc["incident_id"], status="resolved", message="Risolto")
    db.expire_all()
    assert db.get(Incident, inc["incident_id"]).status == "resolved"
    agent_rows = db.query(AuditLog).filter_by(actor_type="agent").count()
    assert agent_rows >= 6
    _, tr = _call(client, access, "trash", entity_type="component", ref=comp["tag"], reason="prova")
    db.expire_all()
    assert db.get(Component, comp["id"]).deleted_at is not None
    res, err = _call(client, access, "create_component", nome="x")
    assert res["isError"] and "non previsti" in err

    # rinnovo e revoca
    new = client.post("/oauth/token", data={"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"],
                                            "client_id": cid}).json()
    assert new["access_token"] != access
    assert _rpc(client, access, "ping").status_code == 401  # il vecchio non vale più dopo la rotazione
    assert client.post("/oauth/token", data={"grant_type": "refresh_token",
                                             "refresh_token": tokens["refresh_token"]}).status_code == 400
    assert _rpc(client, new["access_token"], "ping").json()["result"] == {}
    grant = db.query(OAuthToken).filter(OAuthToken.revoked_at.is_(None)).one()
    assert "Accessi attivi" in client.get("/claude").text
    client.post(f"/claude/grants/{grant.id}/revoke", headers={"X-Requested-With": "fetch"})
    assert _rpc(client, new["access_token"], "ping").status_code == 401


def test_code_single_use_and_pkce(client, db):
    reg = client.post("/oauth/register", json={"redirect_uris": [REDIRECT]}).json()
    assert client.post("/oauth/register", json={"redirect_uris": ["http://evil.example/cb"]}).status_code == 400
    verifier, challenge = _pkce()
    from app.models import Operator
    op = db.query(Operator).one()
    params = {"client_id": reg["client_id"], "redirect_uri": REDIRECT, "response_type": "code",
              "code_challenge": challenge, "code_challenge_method": "S256", "state": "s"}
    r = client.post("/oauth/authorize", data={**params, "operator_id": str(op.id), "password": "segreto1",
                                              "decision": "allow", "csrf_token": client.headers["X-CSRF-Token"]},
                    follow_redirects=False)
    code = parse_qs(urlparse(r.headers["location"]).query)["code"][0]
    bad = client.post("/oauth/token", data={"grant_type": "authorization_code", "code": code, "client_id": reg["client_id"],
                                            "redirect_uri": REDIRECT, "code_verifier": "x" * 50})
    assert bad.status_code == 400 and bad.json()["error"] == "invalid_grant"
    again = client.post("/oauth/token", data={"grant_type": "authorization_code", "code": code,
                                              "client_id": reg["client_id"], "redirect_uri": REDIRECT,
                                              "code_verifier": verifier})
    assert again.status_code == 400  # già usato (anche se il primo tentativo era sbagliato)


def test_authorize_without_csrf_refused(client, db):
    reg = client.post("/oauth/register", json={"redirect_uris": [REDIRECT]}).json()
    _, challenge = _pkce()
    r = client.post("/oauth/authorize", data={"client_id": reg["client_id"], "redirect_uri": REDIRECT,
                                              "response_type": "code", "code_challenge": challenge,
                                              "code_challenge_method": "S256", "decision": "allow"},
                    headers={"X-CSRF-Token": ""})
    assert r.status_code == 403


def test_photo_tools_and_upload_link(client, db):
    tokens, _ = _connect(client, db)
    access = tokens["access_token"]
    c = Component(name="RTX 3080", category="GPU", asset_tag="C-000010", attributes={})
    db.add(c)
    db.commit()
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), "red").save(buf, "PNG")
    res, att = _call(client, access, "add_photo", entity_type="component", ref="C-000010", filename="gpu.png",
                     data_base64=base64.b64encode(buf.getvalue()).decode())
    assert not res["isError"] and att["mime"].startswith("image/")
    _, link = _call(client, access, "create_upload_link", entity_type="component", ref="C-000010")
    path = urlparse(link["url"]).path
    page = client.get(path)
    assert page.status_code == 200 and "RTX 3080" in page.text
    up = client.post(path, files={"files": ("foto.png", buf.getvalue(), "image/png")},
                     data={"csrf_token": client.headers["X-CSRF-Token"]})
    assert "Caricate: foto.png" in up.text
    assert db.query(UploadLink).one().uploads == 1
    assert client.get("/u/inesistente").status_code == 410


def test_consent_page_csp_allows_client_redirect(client, db):
    reg = client.post("/oauth/register", json={"client_name": "Claude", "redirect_uris": [REDIRECT]}).json()
    _, challenge = _pkce()
    page = client.get("/oauth/authorize", params={
        "client_id": reg["client_id"], "redirect_uri": REDIRECT, "response_type": "code",
        "code_challenge": challenge, "code_challenge_method": "S256", "state": "s"})
    csp = page.headers["content-security-policy"]
    assert "form-action 'self' https://claude.ai" in csp and "script-src 'self'" in csp
    assert "https://claude.ai" not in client.get("/components").headers["content-security-policy"]
