"""CRUD componenti: scritture firmate, audit log, campi tipizzati, scorte, tag, cestino."""
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import flash, is_fetch, redirect, render
from ..models import STATUS_STOCK, STATUSES, TEST_RESULTS, TRACKING, Attachment, Category, CategoryField, Component, Machine, Movement, Tag, TestRun
from ..services import audit, codes, events, photos, presets, uploads
from ..services.component_form import FormError, apply_component_data, parse_component_form
from ..services.component_query import build_component_query
from ..services.inventory import (
    COMPONENT_FIELDS,
    add_movement,
    adjust_quantity,
    alive,
    available_quantity,
    machine_name,
    make_tag,
    normalize_assignment,
    soft_delete,
)
from ..services.locations import location_options
from ..services.settings_store import base_url
from ..services.signing import SignerInfo, require_signer

router = APIRouter()


def _refuse(request: Request, status: int, message: str, back: str):
    if is_fetch(request):
        return JSONResponse({"error": "invalid", "message": message}, status_code=status)
    flash(request, message, "error")
    return redirect(request, back)


def _ensure_category(db: Session, name: str):
    name = (name or "").strip()
    if name and not db.query(Category).filter(Category.name == name).first():
        db.add(Category(name=name))


def _fields_for(db: Session, category: str) -> list[CategoryField]:
    if not category:
        return []
    return (
        db.query(CategoryField).join(Category)
        .filter(Category.name == category, CategoryField.active.is_(True))
        .order_by(CategoryField.sort_order).all()
    )


def _all_fields(db: Session) -> dict[str, list[CategoryField]]:
    out: dict[str, list[CategoryField]] = {}
    for f in db.query(CategoryField).filter(CategoryField.active.is_(True)).order_by(CategoryField.sort_order):
        out.setdefault(f.category.name, []).append(f)
    return out


def _form_ctx(db: Session, comp: Component | None) -> dict:
    return {
        "component": comp,
        "categories": [c.name for c in db.query(Category).order_by(Category.name)],
        "machines": alive(db.query(Machine), Machine).order_by(Machine.name).all(),
        "locations": location_options(db),
        "fields_by_category": _all_fields(db),
        "TRACKING": TRACKING,
        "preset_count": len(presets.PRESETS),
    }


def _get_alive(db: Session, comp_id: int) -> Component | None:
    comp = db.get(Component, comp_id)
    return comp if comp and comp.deleted_at is None else None


def _set_tags(db: Session, comp: Component, names: list[str]) -> None:
    tags = []
    for name in names:
        tag = db.query(Tag).filter(Tag.name == name).first()
        if not tag:
            tag = Tag(name=name)
            db.add(tag)
        tags.append(tag)
    comp.tags = tags


def _save_photo(request: Request, db: Session, comp: Component, upload, signer: SignerInfo) -> str | None:
    """Salva una foto come allegato del componente e la rende principale. Ritorna un errore o None."""
    if upload is None or not getattr(upload, "filename", ""):
        return None
    try:
        att = uploads.save_upload(request.app.state.settings, db, upload, "component", comp.id, signer)
    except uploads.UploadRejected as exc:
        return exc.message
    if not att.mime.startswith("image/"):
        uploads.remove_files(request.app.state.settings, att)
        db.delete(att)
        return "La foto principale deve essere un'immagine (jpg, png, webp, gif)."
    photos.set_cover(comp, att)
    audit.record(db, entity_type="attachment", entity_id=att.id, action="create",
                 after={"for": f"component#{comp.id}", "filename": att.filename, "size": att.size, "main": True},
                 signer=signer)
    return None


async def _form_photo(request: Request):
    form = await request.form()
    return next((f for f in form.getlist("photo") if getattr(f, "filename", None)), None)


async def _read_form(request: Request, db: Session, comp: Component | None = None):
    form = await request.form()
    data = parse_component_form(form, _fields_for(db, (form.get("category") or "").strip()),
                                comp.attributes if comp else None)
    data.machine_id, data.status = normalize_assignment(data.machine_id, data.status)
    return data


@router.get("/components")
def list_components(request: Request, db: Session = Depends(get_db)):
    params = dict(request.query_params)
    fields = _fields_for(db, params.get("category", ""))
    query = build_component_query(db, params, fields)
    if str(params.get("site") or "").isdigit():
        from ..routers.reports import _site_of_locations
        site_id = int(params["site"])
        loc_ids = [lid for lid, sid in _site_of_locations(db).items() if sid == site_id]
        mach_ids = [m.id for m in db.query(Machine).filter(Machine.site_id == site_id)]
        query = query.filter(Component.location_id.in_(loc_ids) | Component.machine_id.in_(mach_ids))
    items = query.order_by(Component.updated_at.desc()).all()
    return render(request, "components_list.html", {
        "items": items,
        "covers": photos.cover_ids(db, items),
        "categories": [c.name for c in db.query(Category).order_by(Category.name)],
        "machines": alive(db.query(Machine), Machine).order_by(Machine.name).all(),
        "locations": location_options(db),
        "tags": [t.name for t in db.query(Tag).order_by(Tag.name)],
        "fields": [f for f in fields if f.filterable],
        "filters": params,
        "TRACKING": TRACKING,
    })


@router.get("/components/new")
def new_component(request: Request, preset: str = "", part: str = "", clone: str = "",
                  db: Session = Depends(get_db)):
    """Modulo vuoto, oppure già compilato da un modello (?preset=id), da un codice letto (?part=...)
    o da un pezzo che c'è già (?clone=id: "aggiungine uno uguale", senza seriale e codici)."""
    ctx = _form_ctx(db, None)
    source = _get_alive(db, int(clone)) if clone.isdigit() else None
    if source is not None:
        draft = Component(name=source.name, category=source.category, manufacturer=source.manufacturer,
                          model=source.model, object_code=source.object_code, attributes=dict(source.attributes or {}),
                          tracking=source.tracking, quantity=1, unit=source.unit, status="stock",
                          location_id=source.location_id, min_stock=source.min_stock, supplier=source.supplier)
        ctx.update({"draft": draft, "clone_of": source})
        return render(request, "component_form.html", ctx)
    found = presets.get(preset) if preset else (presets.recognize(part) if part else None)
    if found is not None:
        draft = Component(name=found.name, category=found.category, manufacturer=found.manufacturer,
                          model=" ".join(x for x in [found.line, found.part] if x), object_code=found.part,
                          attributes=dict(found.attributes), tracking=found.tracking, quantity=1, unit="pz", status="stock")
        ctx.update({"draft": draft, "preset": found})
    elif part:
        ctx["part_not_found"] = part
    return render(request, "component_form.html", ctx)


@router.get("/presets")
def presets_search(q: str = ""):
    return JSONResponse([p.as_dict() for p in presets.search(q, limit=40)])


@router.get("/presets/icecat")
async def presets_icecat(request: Request, brand: str = "", part: str = "", db: Session = Depends(get_db)):
    from ..services import icecat
    from ..services.settings_store import get_setting

    result = await icecat.lookup(request.app.state.http, get_setting(db, "icecat_username") or "",
                                 brand.strip()[:120], part.strip()[:120])
    return JSONResponse(result, status_code=200 if "found" in result else 404 if result["error"] == "not_found" else 422)


@router.get("/match")
def match_value(v: str = "", db: Session = Depends(get_db)):
    """Pezzi già in magazzino e modelli del catalogo che corrispondono a un testo o a un codice letto."""
    from ..services import matching

    return JSONResponse(matching.match(db, v))


@router.get("/presets/recognize")
def presets_recognize(v: str = ""):
    found = presets.recognize(v)
    return JSONResponse({"found": found.as_dict() if found else None})


@router.post("/components/new")
async def create_component(request: Request, db: Session = Depends(get_db),
                           signer: SignerInfo = Depends(require_signer())):
    try:
        data = await _read_form(request, db)
    except FormError as exc:
        return _refuse(request, 422, str(exc), "/components/new")
    if not data.name:
        return _refuse(request, 422, "Il nome del componente è obbligatorio.", "/components/new")
    comp = Component(created_by=signer.operator_id, updated_by=signer.operator_id, currency="EUR")
    apply_component_data(comp, data)
    comp.name = data.name
    _ensure_category(db, comp.category)
    db.add(comp)
    db.flush()
    comp.asset_tag = make_tag("C", comp.id)
    codes.assign_codes(db, comp)
    tags = sorted(set(data.tags) | set(presets.auto_tags(comp.category, comp.manufacturer, comp.attributes)))
    _set_tags(db, comp, tags)
    add_movement(db, comp, signer, "created", note="Componente creato", to_machine=machine_name(db, comp.machine_id))
    after = audit.snapshot(comp, COMPONENT_FIELDS + ["asset_tag", "stock_serial", "ref_code"])
    after["tags"] = tags
    audit.record(db, entity_type="component", entity_id=comp.id, action="create", after=after, signer=signer)
    photo_error = _save_photo(request, db, comp, await _form_photo(request), signer)
    db.commit()
    flash(request, f"Componente \"{comp.name}\" aggiunto ({comp.asset_tag}).")
    if photo_error:
        flash(request, f"Foto non salvata: {photo_error}", "error")
    return redirect(request, f"/components/{comp.id}")


@router.get("/components/{comp_id}")
def component_detail(comp_id: int, request: Request, db: Session = Depends(get_db)):
    comp = _get_alive(db, comp_id)
    if not comp:
        flash(request, "Componente non trovato.", "error")
        return redirect(request, "/components")
    labels = {f.key: f for f in _fields_for(db, comp.category)}
    return render(request, "component_detail.html", {
        "component": comp, "field_by_key": labels, "available": available_quantity(db, comp),
        "cover": photos.cover(db, comp),
        "location_path": dict(location_options(db)).get(comp.location_id, ""),
        "notify_stock": events.default_notify(db, "stock.low"),
        "attachments": db.query(Attachment).filter_by(entity_type="component", entity_id=comp.id, deleted_at=None)
        .order_by(Attachment.id).all(),
        "test_runs": db.query(TestRun).filter_by(component_id=comp.id).order_by(TestRun.id.desc()).limit(20).all(),
        "RESULTS": TEST_RESULTS,
        **_detail_extra(db, comp),
    })


def _detail_extra(db: Session, comp: Component) -> dict:
    from ..models import Project, ProjectItem, Supplier, SupplierPart
    from ..services.inventory import ACTIVE_PROJECT_STATUSES
    from ..services import valuation

    life = valuation.life_by_category(db).get(comp.category)
    reserved = (db.query(ProjectItem).join(Project)
                .filter(ProjectItem.component_id == comp.id, Project.status.in_(ACTIVE_PROJECT_STATUSES),
                        Project.deleted_at.is_(None)).all())
    return {
        "current_value": valuation.current_value(comp, life), "life_months": life or valuation.DEFAULT_LIFE_MONTHS,
        "supplier_parts": db.query(SupplierPart).filter_by(component_id=comp.id).all(),
        "suppliers": db.query(Supplier).filter(Supplier.deleted_at.is_(None)).order_by(Supplier.name).all(),
        "reservations": reserved,
        "open_projects": db.query(Project).filter(Project.status.in_(ACTIVE_PROJECT_STATUSES),
                                                  Project.deleted_at.is_(None)).order_by(Project.name).all(),
    }


@router.get("/components/{comp_id}/edit")
def edit_component(comp_id: int, request: Request, db: Session = Depends(get_db)):
    comp = _get_alive(db, comp_id)
    if not comp:
        flash(request, "Componente non trovato.", "error")
        return redirect(request, "/components")
    return render(request, "component_form.html", _form_ctx(db, comp))


@router.post("/components/{comp_id}/edit")
async def update_component(comp_id: int, request: Request, db: Session = Depends(get_db),
                           signer: SignerInfo = Depends(require_signer())):
    comp = _get_alive(db, comp_id)
    if not comp:
        return _refuse(request, 404, "Componente non trovato.", "/components")
    try:
        data = await _read_form(request, db, comp)
    except FormError as exc:
        return _refuse(request, 422, str(exc), f"/components/{comp_id}/edit")
    before = audit.snapshot(comp, COMPONENT_FIELDS)
    before["tags"] = [t.name for t in comp.tags]
    old_machine, old_status = comp.machine_id, comp.status
    apply_component_data(comp, data)
    comp.updated_by = signer.operator_id
    _ensure_category(db, comp.category)
    _set_tags(db, comp, data.tags)
    if comp.machine_id != old_machine:
        add_movement(db, comp, signer, "moved", note="Spostamento",
                     from_machine=machine_name(db, old_machine), to_machine=machine_name(db, comp.machine_id))
    elif comp.status != old_status:
        add_movement(db, comp, signer, "status",
                     note=f"Stato: {STATUSES.get(old_status, old_status)} -> {STATUSES.get(comp.status, comp.status)}")
    after = audit.snapshot(comp, COMPONENT_FIELDS)
    after["tags"] = data.tags
    b, a = audit.changed(before, after)
    if a or b:
        audit.record(db, entity_type="component", entity_id=comp.id, action="update", before=b, after=a, signer=signer)
    photo_error = _save_photo(request, db, comp, await _form_photo(request), signer)
    db.commit()
    flash(request, "Componente aggiornato.")
    if photo_error:
        flash(request, f"Foto non salvata: {photo_error}", "error")
    return redirect(request, f"/components/{comp.id}")


@router.post("/components/{comp_id}/photo")
async def component_photo_upload(comp_id: int, request: Request, db: Session = Depends(get_db),
                                 signer: SignerInfo = Depends(require_signer())):
    comp = _get_alive(db, comp_id)
    if not comp:
        return _refuse(request, 404, "Componente non trovato.", "/components")
    photo = await _form_photo(request)
    if photo is None:
        return _refuse(request, 422, "Scegli o scatta una foto.", f"/components/{comp_id}")
    error = _save_photo(request, db, comp, photo, signer)
    if error:
        db.rollback()
        return _refuse(request, 415, error, f"/components/{comp_id}")
    comp.updated_by = signer.operator_id
    db.commit()
    flash(request, "Foto principale aggiornata.")
    return redirect(request, f"/components/{comp_id}")


@router.post("/components/{comp_id}/photo/{att_id}")
def component_photo_choose(comp_id: int, att_id: int, request: Request, db: Session = Depends(get_db),
                           signer: SignerInfo = Depends(require_signer())):
    comp = _get_alive(db, comp_id)
    if not comp:
        return _refuse(request, 404, "Componente non trovato.", "/components")
    att = db.get(Attachment, att_id)
    if not photos.is_component_image(att, comp):
        return _refuse(request, 422, "Questo allegato non è una foto del componente.", f"/components/{comp_id}")
    before = comp.photo_id
    photos.set_cover(comp, att)
    comp.updated_by = signer.operator_id
    audit.record(db, entity_type="component", entity_id=comp.id, action="update",
                 before={"photo_id": before}, after={"photo_id": att.id}, signer=signer)
    db.commit()
    flash(request, "Foto principale scelta.")
    return redirect(request, f"/components/{comp_id}")


@router.post("/components/{comp_id}/qty")
def component_qty(comp_id: int, request: Request, delta: str = Form("0"), reason: str = Form(""),
                  notify: str = Form(""), db: Session = Depends(get_db),
                  signer: SignerInfo = Depends(require_signer())):
    comp = _get_alive(db, comp_id)
    if not comp:
        return _refuse(request, 404, "Componente non trovato.", "/components")
    try:
        amount = int(delta)
    except ValueError:
        return _refuse(request, 422, "Quantità non valida.", f"/components/{comp_id}")
    if amount == 0:
        return _refuse(request, 422, "Indica di quanto cambia la quantità.", f"/components/{comp_id}")
    try:
        adjust_quantity(db, comp, amount, reason.strip()[:200], signer, base_url(request, db), notify=notify == "1",
                        app_name=request.app.state.settings.app_name)
    except ValueError as exc:
        db.rollback()
        return _refuse(request, 422, str(exc), f"/components/{comp_id}")
    db.commit()
    flash(request, f"Quantità aggiornata: {comp.quantity} {comp.unit or 'pz'}.")
    return redirect(request, f"/components/{comp.id}")


@router.post("/components/{comp_id}/delete")
def delete_component(comp_id: int, request: Request, db: Session = Depends(get_db),
                     signer: SignerInfo = Depends(require_signer(critical=True))):
    comp = _get_alive(db, comp_id)
    if comp:
        soft_delete(db, comp, signer)
        db.commit()
        flash(request, f"\"{comp.name}\" spostato nel cestino.")
    return redirect(request, "/components")


@router.post("/components/{comp_id}/duplicate")
def duplicate_component(comp_id: int, request: Request, db: Session = Depends(get_db),
                        signer: SignerInfo = Depends(require_signer())):
    src = _get_alive(db, comp_id)
    if not src:
        flash(request, "Componente non trovato.", "error")
        return redirect(request, "/components")
    # Copia i campi "noiosi" ma azzera quelli unici per unita': seriale, codice oggetto, asset tag.
    copy = Component(
        object_code="", serial_number="", name=(src.name + " (copia)")[:160], category=src.category,
        model=src.model, manufacturer=src.manufacturer, quantity=src.quantity, status=STATUS_STOCK,
        location=src.location, location_id=src.location_id, notes=src.notes,
        attributes=dict(src.attributes or {}), tracking=src.tracking, unit=src.unit, min_stock=src.min_stock,
        supplier=src.supplier, currency=src.currency, machine_id=None,
        created_by=signer.operator_id, updated_by=signer.operator_id,
    )
    db.add(copy)
    db.flush()
    copy.asset_tag = make_tag("C", copy.id)
    copy.tags = list(src.tags)
    add_movement(db, copy, signer, "created", note=f"Duplicato da: {src.name}")
    audit.record(db, entity_type="component", entity_id=copy.id, action="duplicate",
                 after={"from": src.id, "asset_tag": copy.asset_tag}, signer=signer)
    db.commit()
    flash(request, "Componente duplicato. Inserisci seriale e codice oggetto.")
    return redirect(request, f"/components/{copy.id}/edit")


@router.get("/movements")
def movements(request: Request, db: Session = Depends(get_db)):
    items = db.query(Movement).order_by(Movement.timestamp.desc()).limit(200).all()
    return render(request, "movements.html", {"items": items})
