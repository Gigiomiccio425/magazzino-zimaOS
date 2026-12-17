"""Strumenti del connettore MCP: cosa Claude può leggere e fare nel magazzino.

Ogni modifica passa dalle stesse regole dell'app (codici, movimenti, registro firmato): la firma è quella
dell'operatore che ha autorizzato il connettore, e nel registro l'autore risulta "Claude (MCP)".
Gli strumenti restituiscono dati JSON; gli errori sono frasi da mostrare all'utente.
"""
import base64
import binascii
import io
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from fastapi import Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..models import (CHANGE_TYPES, INCIDENT_STATUSES, MODULE_KINDS, SERVICE_STATUSES, SEVERITIES, STATUSES,
                      TEST_RESULTS, Attachment, Category, Change, Component, Incident, IncidentUpdate, Location,
                      Machine, Maintenance, Movement, PurchaseOrder, Service, ServiceModule, TestRun, UploadLink)
from ..timeutil import utcnow
from . import audit, codes, events, photos, presets, printing
from .inventory import (COMPONENT_FIELDS, MACHINE_FIELDS, add_movement, adjust_quantity, available_quantity,
                        machine_name, make_tag, normalize_assignment, soft_delete)
from .links import is_safe_url, save_links
from .locations import location_path
from .settings_store import base_url as _base_url
from .signing import SignerInfo

AGENT = "agent"  # actor_type nel registro: modifiche fatte da Claude tramite connettore
MAX_LIST = 50
MAX_PHOTO = 15 * 1024 * 1024


class ImageResult:
    """Risultato con un'immagine: l'endpoint lo manda come contenuto image + testo JSON."""

    def __init__(self, data: dict, mime: str, b64: str):
        self.data, self.mime, self.b64 = data, mime, b64


class ToolError(Exception):
    """Errore da restituire a Claude come risultato (isError)."""


@dataclass
class Ctx:
    db: Session
    signer: SignerInfo
    request: Request

    @property
    def base(self) -> str:
        return _base_url(self.request, self.db)

    @property
    def app_name(self) -> str:
        return self.request.app.state.settings.app_name

    def audit(self, **kw):
        return audit.record(self.db, signer=self.signer, actor_type=AGENT, **kw)


@dataclass
class Tool:
    name: str
    title: str
    description: str
    schema: dict
    handler: object
    read_only: bool = False
    destructive: bool = False

    def as_dict(self) -> dict:
        return {"name": self.name, "title": self.title, "description": self.description, "inputSchema": self.schema,
                "annotations": {"title": self.title, "readOnlyHint": self.read_only,
                                "destructiveHint": self.destructive, "idempotentHint": self.read_only,
                                "openWorldHint": False}}


TOOLS: dict[str, Tool] = {}


def tool(name, title, description, properties=None, required=(), read_only=False, destructive=False):
    def deco(fn):
        TOOLS[name] = Tool(name, title, description,
                           {"type": "object", "properties": properties or {}, "required": list(required),
                            "additionalProperties": False},
                           fn, read_only, destructive)
        return fn
    return deco


# ------------------------------------------------------------------ schemi ricorrenti
S = {"type": "string"}
I = {"type": "integer"}
B = {"type": "boolean"}
REF = {"type": "string", "description": "id numerico, tag (C-000123), codice di riferimento (GD-XXXX-XXXX), "
                                        "seriale di magazzino o numero di serie"}
NOTIFY = {"type": "boolean", "description": "Pubblica anche sui webhook (Discord). Predefinito: no."}


def _s(v, limit=200) -> str:
    return " ".join(str(v or "").split())[:limit]


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        raise ToolError(f"Numero non valido: {v}") from None


def _date(v) -> date | None:
    if not v:
        return None
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        raise ToolError(f"Data non valida (usa AAAA-MM-GG): {v}") from None


def _datetime(v) -> datetime:
    try:
        dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        raise ToolError(f"Data e ora non valide (ISO 8601): {v}") from None
    from datetime import timezone
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


# ------------------------------------------------------------------ ricerca elementi
def find_component(db: Session, ref) -> Component:
    ref = _s(ref, 160)
    if not ref:
        raise ToolError("Indica il componente (id, tag, codice o seriale).")
    q = db.query(Component).filter(Component.deleted_at.is_(None))
    c = q.filter(Component.id == int(ref)).first() if ref.isdigit() else None
    c = c or q.filter(or_(Component.asset_tag == ref.upper(), Component.ref_code == ref.upper(),
                          Component.stock_serial == ref.upper(), Component.serial_number == ref)).first()
    if c is None:
        raise ToolError(f"Componente non trovato: {ref}. Usa search o list_components per trovarlo.")
    return c


def find_location(db: Session, ref) -> Location | None:
    ref = _s(ref, 120)
    if not ref:
        return None
    q = db.query(Location).filter(Location.deleted_at.is_(None))
    loc = q.filter(Location.id == int(ref)).first() if ref.isdigit() else None
    loc = loc or q.filter(or_(Location.asset_tag == ref.upper(), Location.name == ref)).first()
    if loc is None:
        raise ToolError(f"Posizione non trovata: {ref}. Usa list_locations.")
    return loc


def find_machine(db: Session, ref) -> Machine | None:
    ref = _s(ref, 120)
    if not ref:
        return None
    q = db.query(Machine).filter(Machine.deleted_at.is_(None))
    m = q.filter(Machine.id == int(ref)).first() if ref.isdigit() else None
    m = m or q.filter(or_(Machine.asset_tag == ref.upper(), Machine.name == ref, Machine.hostname == ref)).first()
    if m is None:
        raise ToolError(f"Macchina non trovata: {ref}. Usa list_machines.")
    return m


def find_service(db: Session, ref) -> Service:
    ref = _s(ref, 160)
    q = db.query(Service).filter(Service.deleted_at.is_(None))
    s = q.filter(Service.id == int(ref)).first() if ref.isdigit() else None
    s = s or q.filter(or_(Service.slug == ref.lower(), Service.name.ilike(ref))).first()
    if s is None:
        raise ToolError(f"Servizio non trovato: {ref}. Usa list_services.")
    return s


def comp_dict(db: Session, c: Component, full: bool = False) -> dict:
    d = {"id": c.id, "tag": c.asset_tag, "ref_code": c.ref_code, "stock_serial": c.stock_serial, "name": c.name,
         "category": c.category, "manufacturer": c.manufacturer, "model": c.model, "object_code": c.object_code,
         "serial_number": c.serial_number, "status": c.status, "status_label": STATUSES.get(c.status, c.status),
         "tracking": c.tracking, "quantity": c.quantity, "unit": c.unit,
         "location": location_path(c.place) if c.place else None, "machine": c.machine.name if c.machine else None,
         "url": f"/components/{c.id}"}
    if full:
        d.update({"attributes": c.attributes or {}, "tags": [t.name for t in c.tags], "notes": c.notes,
                  "min_stock": c.min_stock, "available": available_quantity(db, c), "supplier": c.supplier,
                  "purchase_date": c.purchase_date.isoformat() if c.purchase_date else None,
                  "purchase_price_eur": c.purchase_price / 100 if c.purchase_price is not None else None,
                  "warranty_until": c.warranty_until.isoformat() if c.warranty_until else None})
        main = photos.cover(db, c)
        d["main_photo"] = {"attachment_id": main.id, "filename": main.filename} if main else None
    return d


# ================================================================== LETTURA
@tool("search", "Cerca nel magazzino",
      "Cerca ovunque: componenti, posizioni, macchine, servizi, incidenti, changelog e modelli del catalogo.",
      {"query": S}, ["query"], read_only=True)
def t_search(ctx: Ctx, query):
    from .search import global_search
    return [{"group": g.label, "items": [{"title": h.title, "subtitle": h.subtitle, "url": h.url} for h in g.items]}
            for g in global_search(ctx.db, _s(query, 160), limit=10)]


@tool("list_components", "Elenca componenti",
      "Componenti con filtri facoltativi. status: " + ", ".join(STATUSES) + ".",
      {"query": S, "category": S, "status": S, "location": S, "machine": S,
       "low_stock": {"type": "boolean", "description": "Solo articoli a scorta sotto il minimo"},
       "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIST}}, read_only=True)
def t_list_components(ctx: Ctx, query=None, category=None, status=None, location=None, machine=None,
                      low_stock=False, limit=20):
    q = ctx.db.query(Component).filter(Component.deleted_at.is_(None))
    if query:
        like = f"%{_s(query, 160)}%"
        q = q.filter(or_(Component.name.ilike(like), Component.asset_tag.ilike(like), Component.object_code.ilike(like),
                         Component.model.ilike(like), Component.serial_number.ilike(like),
                         Component.stock_serial.ilike(like), Component.ref_code.ilike(like)))
    if category:
        q = q.filter(Component.category == _s(category, 80))
    if status:
        q = q.filter(Component.status == status)
    if location:
        q = q.filter(Component.location_id == find_location(ctx.db, location).id)
    if machine:
        q = q.filter(Component.machine_id == find_machine(ctx.db, machine).id)
    if low_stock:
        q = q.filter(Component.tracking == "quantity", Component.min_stock.isnot(None),
                     Component.quantity <= Component.min_stock)
    rows = q.order_by(Component.updated_at.desc()).limit(max(1, min(MAX_LIST, int(limit or 20)))).all()
    return {"count": len(rows), "components": [comp_dict(ctx.db, c) for c in rows]}


@tool("get_component", "Scheda componente",
      "Tutti i dati di un componente, con ultimi movimenti, test e allegati.", {"ref": REF}, ["ref"], read_only=True)
def t_get_component(ctx: Ctx, ref):
    c = find_component(ctx.db, ref)
    d = comp_dict(ctx.db, c, full=True)
    d["movements"] = [{"when": m.timestamp.isoformat(), "action": m.action, "note": m.note}
                      for m in ctx.db.query(Movement).filter_by(component_id=c.id).order_by(Movement.id.desc()).limit(10)]
    d["tests"] = [{"when": t.finished_at.isoformat() if t.finished_at else None, "result": t.result, "notes": t.notes}
                  for t in ctx.db.query(TestRun).filter_by(component_id=c.id).order_by(TestRun.id.desc()).limit(5)]
    main_id = (d.get("main_photo") or {}).get("attachment_id")
    d["attachments"] = [{"id": a.id, "filename": a.filename, "mime": a.mime, "main_photo": a.id == main_id} for a in
                        ctx.db.query(Attachment).filter_by(entity_type="component", entity_id=c.id, deleted_at=None)]
    return d


@tool("get_photo", "Guarda la foto",
      "Mostra la foto principale di un componente (o un allegato immagine preciso con attachment_id), in miniatura.",
      {"ref": REF, "attachment_id": {"type": "integer"}}, ["ref"], read_only=True)
def t_get_photo(ctx: Ctx, ref, attachment_id=None):
    c = find_component(ctx.db, ref)
    att = ctx.db.get(Attachment, int(attachment_id)) if attachment_id else photos.cover(ctx.db, c)
    if att is None or not photos.is_component_image(att, c):
        raise ToolError("Nessuna foto per questo componente." if not attachment_id
                        else "Allegato non trovato o non è una foto di questo componente.")
    path = ctx.request.app.state.settings.uploads_dir / att.thumb_path
    if not path.exists():
        raise ToolError("File della foto mancante sul server.")
    return ImageResult({"component": c.name, "tag": c.asset_tag, "attachment_id": att.id, "filename": att.filename,
                        "main_photo": att.id == (photos.cover(ctx.db, c) or att).id},
                       "image/webp", base64.b64encode(path.read_bytes()).decode())


@tool("find_models", "Cerca modelli e pezzi simili",
      "Da un testo o da un codice letto (sigla, QR, OCR): pezzi già in magazzino e modelli del catalogo "
      "(RAM, CPU, GPU, schede madri, dischi, rete, cavi...). Usa preset_id con create_component.",
      {"query": S}, ["query"], read_only=True)
def t_find_models(ctx: Ctx, query):
    from .matching import match
    return match(ctx.db, query)


@tool("list_locations", "Elenca posizioni", "Posizioni del magazzino (stanze, scaffali, box) con il percorso.",
      read_only=True)
def t_list_locations(ctx: Ctx):
    locs = ctx.db.query(Location).filter(Location.deleted_at.is_(None)).all()
    return sorted([{"id": l.id, "tag": l.asset_tag, "name": l.name, "path": location_path(l), "kind": l.kind}
                   for l in locs], key=lambda x: x["path"].casefold())


@tool("list_machines", "Elenca macchine", "Macchine e server, con i componenti montati.", read_only=True)
def t_list_machines(ctx: Ctx):
    out = []
    for m in ctx.db.query(Machine).filter(Machine.deleted_at.is_(None)).order_by(Machine.name):
        parts = ctx.db.query(Component).filter(Component.machine_id == m.id, Component.deleted_at.is_(None)).all()
        out.append({"id": m.id, "tag": m.asset_tag, "name": m.name, "kind": m.kind, "hostname": m.hostname,
                    "ip": m.ip_address, "os": m.os, "components": [{"id": c.id, "name": c.name, "category": c.category}
                                                                    for c in parts]})
    return out


@tool("list_services", "Elenca servizi", "Servizi e app del server con stato, macchina e moduli.", read_only=True)
def t_list_services(ctx: Ctx):
    return [{"id": s.id, "slug": s.slug, "name": s.name, "status": s.status, "machine": s.machine.name if s.machine else None,
             "url": s.url, "modules": [{"name": m.name, "kind": m.kind, "version": m.current_version} for m in s.modules]}
            for s in ctx.db.query(Service).filter(Service.deleted_at.is_(None)).order_by(Service.name)]


@tool("get_service", "Scheda servizio", "Un servizio con moduli, ultime voci di changelog, incidenti e runbook.",
      {"service": {"type": "string", "description": "id, slug o nome"}}, ["service"], read_only=True)
def t_get_service(ctx: Ctx, service):
    s = find_service(ctx.db, service)
    changes = ctx.db.query(Change).filter_by(service_id=s.id).order_by(Change.occurred_at.desc()).limit(15).all()
    incs = ctx.db.query(Incident).filter(Incident.services.any(Service.id == s.id)).order_by(Incident.started_at.desc()).limit(5)
    return {"id": s.id, "name": s.name, "status": s.status, "description": s.description, "runbook_md": s.runbook_md,
            "modules": [{"name": m.name, "kind": m.kind, "version": m.current_version, "repo": m.repo_url} for m in s.modules],
            "changelog": [{"when": c.occurred_at.isoformat(), "type": c.type, "version": c.version, "title": c.title}
                          for c in changes],
            "incidents": [{"id": i.id, "title": i.title, "severity": i.severity, "status": i.status} for i in incs]}


@tool("list_incidents", "Elenca incidenti", "Incidenti; con open_only solo quelli non risolti.",
      {"open_only": B}, read_only=True)
def t_list_incidents(ctx: Ctx, open_only=True):
    q = ctx.db.query(Incident)
    if open_only:
        q = q.filter(Incident.status != "resolved")
    return [{"id": i.id, "title": i.title, "severity": i.severity, "status": i.status, "started_at": i.started_at.isoformat(),
             "services": [s.name for s in i.services]} for i in q.order_by(Incident.started_at.desc()).limit(30)]


@tool("warehouse_overview", "Riepilogo magazzino",
      "Numeri principali, scorte basse, garanzie in scadenza, riordino e ordini aperti.", read_only=True)
def t_overview(ctx: Ctx):
    from . import alerts, purchasing, valuation
    comps = ctx.db.query(Component).filter(Component.deleted_at.is_(None)).all()
    vals = valuation.totals(ctx.db, comps)
    groups = purchasing.reorder_list(ctx.db)
    return {"components": len(comps), "by_status": {k: sum(1 for c in comps if c.status == k) for k in STATUSES},
            "value_bought_eur": vals["bought"] / 100, "value_current_eur": vals["current"] / 100,
            "to_reorder": [{"id": it.component.id, "name": it.component.name, "available": it.available,
                            "suggested": it.suggested} for items in groups.values() for it in items],
            "warranties_expiring": [{"id": c.id, "name": c.name, "until": c.warranty_until.isoformat()}
                                    for c in alerts.expiring_warranties(ctx.db, 60)],
            "open_orders": [{"id": o.id, "number": o.number, "status": o.status} for o in
                            ctx.db.query(PurchaseOrder).filter(PurchaseOrder.status.in_(("draft", "ordered", "partial")))]}


# ================================================================== COMPONENTI
COMP_PROPS = {
    "name": S, "category": S, "manufacturer": S, "model": S,
    "object_code": {"type": "string", "description": "Part number / codice del produttore"},
    "serial_number": S, "notes": S, "supplier": S,
    "tracking": {"type": "string", "enum": ["serial", "quantity"], "description": "serial = pezzo singolo, quantity = scorta"},
    "quantity": I, "unit": S, "min_stock": I,
    "status": {"type": "string", "enum": list(STATUSES)},
    "location": {"type": "string", "description": "Posizione (id, tag o nome)"},
    "machine": {"type": "string", "description": "Macchina su cui è montato (id, tag o nome)"},
    "attributes": {"type": "object", "description": "Caratteristiche, es. {\"Capacita (GB)\": 16, \"Tipo\": \"DDR4\"}"},
    "tags": {"type": "array", "items": S},
    "purchase_price_eur": {"type": "number"}, "purchase_date": {"type": "string", "description": "AAAA-MM-GG"},
    "warranty_until": {"type": "string", "description": "AAAA-MM-GG"},
}


def _apply(ctx: Ctx, c: Component, a: dict) -> None:
    for key in ("name", "category", "manufacturer", "model", "object_code", "serial_number", "supplier", "unit"):
        if a.get(key) is not None:
            setattr(c, key, _s(a[key], 160))
    if a.get("notes") is not None:
        c.notes = str(a["notes"]).strip()[:5000]
    if a.get("tracking") in ("serial", "quantity"):
        c.tracking = a["tracking"]
    if a.get("quantity") is not None:
        q = int(a["quantity"])
        if q < 0:
            raise ToolError("La quantità non può essere negativa.")
        c.quantity = q
    if a.get("min_stock") is not None:
        c.min_stock = max(0, int(a["min_stock"]))
    if a.get("attributes") is not None:
        if not isinstance(a["attributes"], dict):
            raise ToolError("attributes deve essere un oggetto chiave: valore.")
        merged = dict(c.attributes or {})
        for k, v in list(a["attributes"].items())[:60]:
            key = _s(k, 80)
            if v is None or v == "":
                merged.pop(key, None)
            else:
                merged[key] = v if isinstance(v, (int, float, bool)) else _s(v, 300)
        c.attributes = merged
    if "purchase_price_eur" in a and a["purchase_price_eur"] is not None:
        c.purchase_price = round(_num(a["purchase_price_eur"]) * 100)
    if a.get("purchase_date"):
        c.purchase_date = _date(a["purchase_date"])
    if a.get("warranty_until"):
        c.warranty_until = _date(a["warranty_until"])
    if a.get("location") is not None:
        c.location_id = find_location(ctx.db, a["location"]).id if a["location"] else None
    if a.get("machine") is not None:
        c.machine_id = find_machine(ctx.db, a["machine"]).id if a["machine"] else None
    status = a.get("status") if a.get("status") in STATUSES else c.status
    c.machine_id, c.status = normalize_assignment(c.machine_id, status)


@tool("create_component", "Aggiungi componente",
      "Crea un componente. Con preset_id (da find_models) parte già compilato dal modello del catalogo; i campi "
      "passati prevalgono. Assegna tag, seriale di magazzino e codice di riferimento in automatico.",
      {"preset_id": S, **COMP_PROPS,
       "photo_base64": {"type": "string", "description": "Facoltativa: foto del pezzo (base64), diventa la principale"},
       "photo_filename": S})
def t_create_component(ctx: Ctx, preset_id=None, photo_base64=None, photo_filename=None, **a):
    from ..models import Category
    from ..routers.components import _set_tags
    p = presets.get(preset_id) if preset_id else None
    if preset_id and p is None:
        raise ToolError(f"Modello non trovato: {preset_id}. Usa find_models.")
    base = {}
    if p:
        base = {"name": p.name, "category": p.category, "manufacturer": p.manufacturer,
                "model": " ".join(x for x in [p.line, p.part] if x), "object_code": p.part,
                "attributes": dict(p.attributes), "tracking": p.tracking}
    data = {**base, **{k: v for k, v in a.items() if v is not None}}
    if not _s(data.get("name")):
        raise ToolError("Serve almeno il nome (o un preset_id).")
    c = Component(created_by=ctx.signer.operator_id, updated_by=ctx.signer.operator_id, currency="EUR", attributes={},
                  status="stock", tracking="serial", quantity=1, unit="pz")
    _apply(ctx, c, data)
    if c.category and not ctx.db.query(Category).filter(Category.name == c.category).first():
        ctx.db.add(Category(name=c.category))
    ctx.db.add(c)
    ctx.db.flush()
    c.asset_tag = make_tag("C", c.id)
    codes.assign_codes(ctx.db, c)
    tags = sorted({_s(t, 60).lower() for t in data.get("tags") or [] if _s(t)} |
                  set(presets.auto_tags(c.category, c.manufacturer, c.attributes)))
    _set_tags(ctx.db, c, tags)
    add_movement(ctx.db, c, ctx.signer, "created", note="Creato da Claude (MCP)", to_machine=machine_name(ctx.db, c.machine_id))
    after = audit.snapshot(c, COMPONENT_FIELDS + ["asset_tag", "stock_serial", "ref_code"])
    after["tags"] = tags
    ctx.audit(entity_type="component", entity_id=c.id, action="create", after=after)
    if photo_base64:
        _save_b64(ctx, "component", c, photo_filename, photo_base64, main=True)
    return comp_dict(ctx.db, c, full=True)


@tool("update_component", "Modifica componente",
      "Cambia solo i campi passati. attributes si fonde con quelli esistenti (valore vuoto = toglie). "
      "Per spostare usa move_component, per la scorta adjust_quantity.",
      {"ref": REF, **{k: v for k, v in COMP_PROPS.items() if k not in ("location", "machine", "quantity")}}, ["ref"])
def t_update_component(ctx: Ctx, ref, **a):
    from ..routers.components import _set_tags
    c = find_component(ctx.db, ref)
    before = audit.snapshot(c, COMPONENT_FIELDS)
    _apply(ctx, c, {k: v for k, v in a.items() if k != "tags"})
    if a.get("tags") is not None:
        _set_tags(ctx.db, c, sorted({_s(t, 60).lower() for t in a["tags"] if _s(t)}))
    c.updated_by = ctx.signer.operator_id
    b, after = audit.changed(before, audit.snapshot(c, COMPONENT_FIELDS))
    if b or after or a.get("tags") is not None:
        ctx.audit(entity_type="component", entity_id=c.id, action="update", before=b, after=after)
    return comp_dict(ctx.db, c, full=True)


@tool("move_component", "Sposta componente",
      "Mette il pezzo in una posizione a magazzino oppure lo monta su una macchina (stato 'in uso').",
      {"ref": REF, "location": {"type": "string", "description": "Posizione di destinazione"},
       "machine": {"type": "string", "description": "Macchina su cui montarlo (vuoto = smonta)"}, "note": S}, ["ref"])
def t_move_component(ctx: Ctx, ref, location=None, machine=None, note=""):
    c = find_component(ctx.db, ref)
    before = {"location_id": c.location_id, "machine_id": c.machine_id, "status": c.status}
    from_m = machine_name(ctx.db, c.machine_id)
    if location is not None:
        c.location_id = find_location(ctx.db, location).id if location else None
    if machine is not None:
        c.machine_id = find_machine(ctx.db, machine).id if machine else None
        c.machine_id, c.status = normalize_assignment(c.machine_id, "in_use" if c.machine_id else "stock")
    to_m = machine_name(ctx.db, c.machine_id)
    add_movement(ctx.db, c, ctx.signer, "moved", note=_s(note, 300) or "Spostato da Claude (MCP)", from_machine=from_m,
                 to_machine=to_m)
    ctx.audit(entity_type="component", entity_id=c.id, action="move", before=before,
              after={"location_id": c.location_id, "machine_id": c.machine_id, "status": c.status})
    return comp_dict(ctx.db, c)


@tool("adjust_quantity", "Carica o preleva scorta",
      "Aggiunge (delta positivo) o toglie (negativo) pezzi da un articolo a scorta, con il motivo.",
      {"ref": REF, "delta": I, "reason": S, "notify": NOTIFY}, ["ref", "delta", "reason"])
def t_adjust_quantity(ctx: Ctx, ref, delta, reason, notify=False):
    c = find_component(ctx.db, ref)
    if c.tracking != "quantity":
        raise ToolError("Il componente non è a scorta: per i pezzi singoli usa set_status o move_component.")
    if (c.quantity or 0) + int(delta) < 0:
        raise ToolError(f"Ne restano solo {c.quantity}.")
    adjust_quantity(ctx.db, c, int(delta), _s(reason, 300) or "Claude (MCP)", ctx.signer, ctx.base,
                    notify=bool(notify), app_name=ctx.app_name)
    ctx.audit(entity_type="component", entity_id=c.id, action="quantity", after={"delta": int(delta), "reason": reason})
    return comp_dict(ctx.db, c)


@tool("set_status", "Cambia stato",
      "Stato di un componente: " + ", ".join(f"{k} ({v})" for k, v in STATUSES.items()) + ".",
      {"ref": REF, "status": {"type": "string", "enum": list(STATUSES)}, "note": S}, ["ref", "status"])
def t_set_status(ctx: Ctx, ref, status, note=""):
    c = find_component(ctx.db, ref)
    old = c.status
    c.machine_id, c.status = normalize_assignment(c.machine_id, status)
    if old != c.status:
        add_movement(ctx.db, c, ctx.signer, "status", note=f"Stato: {STATUSES.get(old)} -> {STATUSES[c.status]}"
                     + (f" · {_s(note, 200)}" if note else ""))
        ctx.audit(entity_type="component", entity_id=c.id, action="status", before={"status": old},
                  after={"status": c.status, "note": note})
    return comp_dict(ctx.db, c)


@tool("record_test", "Registra test", "Esito di un test sul pezzo (es. MemTest, stress GPU, SMART).",
      {"ref": REF, "result": {"type": "string", "enum": list(TEST_RESULTS)}, "tool": S, "notes": S,
       "values": {"type": "object"}}, ["ref", "result"])
def t_record_test(ctx: Ctx, ref, result, tool=None, notes="", values=None):
    c = find_component(ctx.db, ref)
    now = utcnow()
    run = TestRun(component_id=c.id, result=result, tool=_s(tool, 160), notes=str(notes or "")[:3000],
                  values=values if isinstance(values, dict) else {}, started_at=now, finished_at=now,
                  operator_id=ctx.signer.operator_id, signature_id=ctx.signer.signature_id)
    ctx.db.add(run)
    ctx.db.flush()
    c.last_test_at, c.last_test_result = now, result
    if result == "pass" and c.status == "to_test":
        c.status = "tested_ok"
    ctx.audit(entity_type="test_run", entity_id=run.id, action="create",
              after={"component": c.id, "result": result, "tool": run.tool})
    if result == "fail":
        events.emit(ctx.db, "test.failed", {"title": f"Test fallito: {c.name}", "description": run.notes or None,
                                            "url_path": f"/components/{c.id}", "fields": [["Tag", c.asset_tag or "—"]],
                                            "operator": ctx.signer.operator_name},
                    base_url=ctx.base, notify=events.default_notify(ctx.db, "test.failed"), app_name=ctx.app_name)
    return {"test_id": run.id, "component": comp_dict(ctx.db, c)}


ENTITY = {"type": "string", "enum": ["component", "machine", "location", "service", "incident"]}


def _entity(ctx: Ctx, kind: str, ref):
    if kind == "component":
        return find_component(ctx.db, ref)
    if kind == "machine":
        return find_machine(ctx.db, ref)
    if kind == "location":
        return find_location(ctx.db, ref)
    if kind == "service":
        return find_service(ctx.db, ref)
    if kind == "incident":
        inc = ctx.db.get(Incident, int(ref)) if str(ref).isdigit() else None
        if inc is None:
            raise ToolError(f"Incidente non trovato: {ref}")
        return inc
    raise ToolError("Tipo di elemento non valido.")


class _Upload:
    def __init__(self, data: bytes, filename: str):
        self.file, self.filename = io.BytesIO(data), filename


def _save_b64(ctx: Ctx, entity_type: str, obj, filename, data_base64, main: bool | None = None):
    from .uploads import UploadRejected, save_upload
    raw = str(data_base64 or "")
    if "," in raw[:100] and raw.startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        raise ToolError("data_base64 non è base64 valido.") from None
    if len(data) > MAX_PHOTO:
        raise ToolError("File troppo grande (massimo 15 MB).")
    try:
        att = save_upload(ctx.request.app.state.settings, ctx.db, _Upload(data, _s(filename, 120) or "foto.jpg"),
                          entity_type, obj.id, ctx.signer)
    except UploadRejected as exc:
        raise ToolError(str(exc)) from None
    is_main = False
    if entity_type == "component" and att.mime.startswith("image/"):
        if main is None:
            main = photos.cover(ctx.db, obj) is None
        if main:
            photos.set_cover(obj, att)
            obj.updated_by = ctx.signer.operator_id
            is_main = True
    elif main:
        raise ToolError("Come foto principale serve un'immagine (jpg, png, webp, gif).")
    ctx.audit(entity_type="attachment", entity_id=att.id, action="create",
              after={"entity": entity_type, "entity_id": obj.id, "filename": att.filename, "main": is_main})
    return {"attachment_id": att.id, "filename": att.filename, "mime": att.mime, "main_photo": is_main}


@tool("add_photo", "Allega foto o file",
      "Allega una foto o un file (base64) a un elemento. Per i componenti la foto diventa la principale se non ce "
      "n'è ancora una, o se set_as_main è vero. Se l'immagine non è disponibile come file (es. foto caricata in "
      "chat), usa create_upload_link e dai il link all'utente.",
      {"entity_type": ENTITY, "ref": S, "filename": S, "data_base64": S,
       "set_as_main": {"type": "boolean", "description": "Solo componenti: rendila la foto principale"}},
      ["entity_type", "ref", "filename", "data_base64"])
def t_add_photo(ctx: Ctx, entity_type, ref, filename, data_base64, set_as_main=None):
    obj = _entity(ctx, entity_type, ref)
    if set_as_main and entity_type != "component":
        raise ToolError("La foto principale esiste solo per i componenti.")
    return _save_b64(ctx, entity_type, obj, filename, data_base64, main=set_as_main)


@tool("set_main_photo", "Scegli la foto principale",
      "Rende foto principale di un componente una delle sue immagini già allegate (id da get_component).",
      {"ref": REF, "attachment_id": {"type": "integer"}}, ["ref", "attachment_id"])
def t_set_main_photo(ctx: Ctx, ref, attachment_id):
    c = find_component(ctx.db, ref)
    att = ctx.db.get(Attachment, int(attachment_id))
    if not photos.is_component_image(att, c):
        raise ToolError("Allegato non trovato o non è una foto di questo componente.")
    before = c.photo_id
    photos.set_cover(c, att)
    c.updated_by = ctx.signer.operator_id
    ctx.audit(entity_type="component", entity_id=c.id, action="update",
              before={"photo_id": before}, after={"photo_id": att.id})
    return {"component": c.name, "main_photo": {"attachment_id": att.id, "filename": att.filename}}


@tool("create_upload_link", "Link per caricare foto",
      "Crea un link valido 30 minuti per caricare foto dal telefono su un elemento (senza login). "
      "Dallo all'utente: le foto finiscono negli allegati, firmate a suo nome.",
      {"entity_type": ENTITY, "ref": S}, ["entity_type", "ref"])
def t_upload_link(ctx: Ctx, entity_type, ref):
    import secrets
    from .oauth import digest
    obj = _entity(ctx, entity_type, ref)
    token = secrets.token_urlsafe(24)
    expires = utcnow() + timedelta(minutes=30)
    ctx.db.add(UploadLink(token_hash=digest(token), entity_type=entity_type, entity_id=obj.id,
                          operator_id=ctx.signer.operator_id, signature_id=ctx.signer.signature_id, expires_at=expires))
    ctx.audit(entity_type=entity_type, entity_id=obj.id, action="upload_link", after={"expires_at": expires.isoformat()})
    return {"url": f"{ctx.base}/u/{token}", "expires_in_minutes": 30,
            "for": getattr(obj, "name", None) or getattr(obj, "title", "")}


@tool("add_to_print_queue", "Aggiungi alla stampa etichette",
      "Mette componenti nella coda di stampa delle etichette (label 70x37, qr, flag = bandiera per cavi).",
      {"refs": {"type": "array", "items": S}, "format": {"type": "string", "enum": ["label", "qr", "flag"]}}, ["refs"])
def t_print_queue(ctx: Ctx, refs, format=None):
    ids = [find_component(ctx.db, r).id for r in refs[:100]]
    n = printing.add_to_queue(ctx.db, "component", ids, format, ctx.signer.operator_name)
    return {"added_or_updated": n, "print_page": f"{ctx.base}/print"}


@tool("trash", "Sposta nel cestino",
      "Sposta nel cestino un componente, una posizione o una macchina (si recupera dal Cestino dell'app).",
      {"entity_type": {"type": "string", "enum": ["component", "location", "machine"]}, "ref": S, "reason": S},
      ["entity_type", "ref", "reason"], destructive=True)
def t_trash(ctx: Ctx, entity_type, ref, reason):
    obj = _entity(ctx, entity_type, ref)
    soft_delete(ctx.db, obj, ctx.signer)
    ctx.audit(entity_type=entity_type, entity_id=obj.id, action="trash_reason", after={"reason": _s(reason, 300)})
    return {"trashed": entity_type, "id": obj.id, "name": obj.name}


@tool("create_location", "Crea posizione", "Nuova posizione (stanza, scaffale, ripiano, box), anche dentro un'altra.",
      {"name": S, "parent": {"type": "string", "description": "Posizione che la contiene"}, "kind": S}, ["name"])
def t_create_location(ctx: Ctx, name, parent=None, kind="altro"):
    par = find_location(ctx.db, parent) if parent else None
    loc = Location(name=_s(name, 120), kind=_s(kind, 20) or "altro", parent_id=par.id if par else None)
    ctx.db.add(loc)
    ctx.db.flush()
    loc.asset_tag = make_tag("L", loc.id)
    ctx.audit(entity_type="location", entity_id=loc.id, action="create",
              after={"name": loc.name, "parent_id": loc.parent_id, "asset_tag": loc.asset_tag})
    return {"id": loc.id, "tag": loc.asset_tag, "path": location_path(loc)}


@tool("create_machine", "Crea macchina", "Nuova macchina o server.",
      {"name": S, "kind": S, "hostname": S, "ip_address": S, "os": S, "description": S}, ["name"])
def t_create_machine(ctx: Ctx, name, **a):
    name = _s(name, 120)
    if ctx.db.query(Machine).filter(Machine.name == name).first():
        raise ToolError("Esiste già una macchina con questo nome (controlla anche il cestino).")
    m = Machine(name=name, kind=_s(a.get("kind"), 60), hostname=_s(a.get("hostname"), 120),
                ip_address=_s(a.get("ip_address"), 60), os=_s(a.get("os"), 120), description=str(a.get("description") or "")[:2000])
    ctx.db.add(m)
    ctx.db.flush()
    m.asset_tag = make_tag("M", m.id)
    ctx.audit(entity_type="machine", entity_id=m.id, action="create", after=audit.snapshot(m, MACHINE_FIELDS + ["asset_tag"]))
    return {"id": m.id, "tag": m.asset_tag, "name": m.name}


# ================================================================== SERVER: CHANGELOG E OPERAZIONI
@tool("add_changelog", "Aggiungi voce di changelog",
      "Registra un cambiamento su un servizio: rilascio, aggiornamento, fix, debug, configurazione... "
      "Con module e version aggiorna anche la versione del modulo. type: " + ", ".join(CHANGE_TYPES) + ".",
      {"service": S, "title": S, "type": {"type": "string", "enum": list(CHANGE_TYPES)}, "version": S,
       "body_md": {"type": "string", "description": "Dettagli in Markdown: cosa, perché, comandi eseguiti"},
       "module": {"type": "string", "description": "Nome del modulo del servizio"},
       "update_module_version": B,
       "links": {"type": "array", "items": {"type": "object", "properties": {"url": S, "title": S}, "required": ["url"]}},
       "notify": NOTIFY}, ["service", "title"])
def t_add_changelog(ctx: Ctx, service, title, type="note", version="", body_md="", module=None,
                    update_module_version=True, links=None, notify=False):
    s = find_service(ctx.db, service)
    mod = None
    if module:
        mod = next((m for m in s.modules if m.name.lower() == _s(module, 160).lower()), None)
        if mod is None:
            raise ToolError(f"Modulo '{module}' non trovato in {s.name}: " + ", ".join(m.name for m in s.modules))
    pairs = []
    for item in (links or [])[:10]:
        url = str((item or {}).get("url") or "").strip()
        if url and not is_safe_url(url):
            raise ToolError(f"Link non valido: {url}")
        if url:
            pairs.append((url, _s(item.get("title"), 200)))
    ch = Change(service_id=s.id, module_id=mod.id if mod else None, type=type if type in CHANGE_TYPES else "note",
                version=_s(version, 60), title=_s(title, 200), body_md=str(body_md or "")[:20000], occurred_at=utcnow(),
                operator_id=ctx.signer.operator_id, signature_id=ctx.signer.signature_id)
    ctx.db.add(ch)
    ctx.db.flush()
    save_links(ctx.db, "change", ch.id, pairs)
    if mod and ch.version and update_module_version and mod.current_version != ch.version:
        ctx.audit(entity_type="service_module", entity_id=mod.id, action="update",
                  before={"current_version": mod.current_version}, after={"current_version": ch.version})
        mod.current_version = ch.version
    ctx.audit(entity_type="change", entity_id=ch.id, action="create",
              after={"service": s.id, "module": ch.module_id, "type": ch.type, "version": ch.version, "title": ch.title,
                     "links": [u for u, _ in pairs]})
    fields = [["Servizio", s.name], ["Tipo", CHANGE_TYPES[ch.type]]] + ([["Versione", ch.version]] if ch.version else [])
    events.emit(ctx.db, "change.published", {"title": ch.title, "description": ch.body_md[:1500] or None,
                                             "url_path": f"/services/{s.id}", "fields": fields,
                                             "operator": f"{ctx.signer.operator_name} (Claude)"},
                base_url=ctx.base, service_ids=[s.id], notify=bool(notify), app_name=ctx.app_name)
    return {"change_id": ch.id, "service": s.name, "url": f"/services/{s.id}"}


@tool("set_service_status", "Cambia stato servizio",
      "Stato di un servizio: " + ", ".join(SERVICE_STATUSES) + ".",
      {"service": S, "status": {"type": "string", "enum": list(SERVICE_STATUSES)}, "note": S, "notify": NOTIFY},
      ["service", "status"])
def t_service_status(ctx: Ctx, service, status, note="", notify=False):
    from ..routers.services import emit_status
    s = find_service(ctx.db, service)
    old = s.status
    if old != status:
        s.status = status
        ctx.audit(entity_type="service", entity_id=s.id, action="status", before={"status": old},
                  after={"status": status, "note": note})
        emit_status(ctx.request, ctx.db, s, old, ctx.signer, _s(note, 500), bool(notify))
    return {"service": s.name, "status": s.status}


@tool("create_service", "Crea servizio", "Nuovo servizio o app del server (con moduli facoltativi).",
      {"name": S, "description": S, "url": S, "machine": S, "runbook_md": S,
       "modules": {"type": "array", "items": {"type": "object", "properties": {
           "name": S, "kind": {"type": "string", "enum": list(MODULE_KINDS)}, "version": S, "repo_url": S},
           "required": ["name"]}}}, ["name"])
def t_create_service(ctx: Ctx, name, description="", url="", machine=None, runbook_md="", modules=None):
    from ..routers.services import _slug
    name = _s(name, 160)
    if ctx.db.query(Service).filter(Service.name.ilike(name), Service.deleted_at.is_(None)).first():
        raise ToolError("Esiste già un servizio con questo nome.")
    if url and not is_safe_url(url):
        raise ToolError("L'indirizzo deve iniziare con http:// o https://")
    m = find_machine(ctx.db, machine) if machine else None
    s = Service(slug=_slug(ctx.db, name), name=name, description=str(description or "")[:5000], url=url or "",
                runbook_md=str(runbook_md or "")[:20000], machine_id=m.id if m else None, status="operational")
    ctx.db.add(s)
    ctx.db.flush()
    for mod in (modules or [])[:30]:
        repo = str(mod.get("repo_url") or "")
        ctx.db.add(ServiceModule(service_id=s.id, name=_s(mod.get("name"), 160),
                                 kind=mod.get("kind") if mod.get("kind") in MODULE_KINDS else "altro",
                                 current_version=_s(mod.get("version"), 60), repo_url=repo if is_safe_url(repo) else ""))
    ctx.audit(entity_type="service", entity_id=s.id, action="create", after={"name": name, "machine_id": s.machine_id})
    return {"id": s.id, "slug": s.slug, "name": s.name}


@tool("open_incident", "Apri incidente",
      "Apre un incidente (SEV1 = grave ... SEV4 = minore) sui servizi indicati, con riepilogo.",
      {"title": S, "severity": {"type": "string", "enum": list(SEVERITIES)}, "services": {"type": "array", "items": S},
       "summary": S, "notify": NOTIFY}, ["title"])
def t_open_incident(ctx: Ctx, title, severity="SEV3", services=None, summary="", notify=False):
    from ..routers.incidents import _event_data
    svcs = [find_service(ctx.db, s) for s in (services or [])[:20]]
    inc = Incident(title=_s(title, 200), severity=severity if severity in SEVERITIES else "SEV3", status="open",
                   summary=str(summary or "")[:5000], started_at=utcnow(), operator_id=ctx.signer.operator_id)
    inc.services = svcs
    ctx.db.add(inc)
    ctx.db.flush()
    ctx.db.add(IncidentUpdate(incident_id=inc.id, status="open", message=inc.summary or "Incidente aperto (Claude)",
                              operator_id=ctx.signer.operator_id, signature_id=ctx.signer.signature_id, notified=bool(notify)))
    ctx.audit(entity_type="incident", entity_id=inc.id, action="create",
              after={"title": inc.title, "severity": inc.severity, "services": [s.id for s in svcs]})
    events.emit(ctx.db, "incident.opened", _event_data(inc, inc.summary, f"{ctx.signer.operator_name} (Claude)"),
                base_url=ctx.base, severity=inc.severity, service_ids=[s.id for s in svcs], notify=bool(notify),
                app_name=ctx.app_name)
    return {"incident_id": inc.id, "url": f"/incidents/{inc.id}"}


@tool("update_incident", "Aggiorna incidente",
      "Aggiunge un aggiornamento e cambia lo stato: " + ", ".join(INCIDENT_STATUSES) + ". "
      "Con resolved si possono indicare causa e postmortem.",
      {"incident_id": I, "status": {"type": "string", "enum": list(INCIDENT_STATUSES)}, "message": S,
       "root_cause": S, "postmortem_md": S, "notify": NOTIFY}, ["incident_id", "status", "message"])
def t_update_incident(ctx: Ctx, incident_id, status, message, root_cause=None, postmortem_md=None, notify=False):
    from ..routers.incidents import _event_data
    inc = ctx.db.get(Incident, int(incident_id))
    if inc is None:
        raise ToolError(f"Incidente non trovato: {incident_id}")
    old = inc.status
    inc.status = status
    if status == "resolved" and not inc.resolved_at:
        inc.resolved_at = utcnow()
    if root_cause:
        inc.root_cause = str(root_cause)[:5000]
    if postmortem_md:
        inc.postmortem_md = str(postmortem_md)[:20000]
    ctx.db.add(IncidentUpdate(incident_id=inc.id, status=status, message=str(message)[:5000],
                              operator_id=ctx.signer.operator_id, signature_id=ctx.signer.signature_id, notified=bool(notify)))
    ctx.audit(entity_type="incident", entity_id=inc.id, action="update", before={"status": old},
              after={"status": status, "message": _s(message, 300)})
    event = "incident.resolved" if status == "resolved" else "incident.updated"
    events.emit(ctx.db, event, _event_data(inc, message, f"{ctx.signer.operator_name} (Claude)"), base_url=ctx.base,
                severity=inc.severity, service_ids=[s.id for s in inc.services], notify=bool(notify), app_name=ctx.app_name)
    return {"incident_id": inc.id, "status": inc.status}


@tool("schedule_maintenance", "Programma manutenzione",
      "Programma una manutenzione sui servizi (date ISO 8601, es. 2026-12-20T22:00:00+01:00).",
      {"title": S, "starts_at": S, "ends_at": S, "services": {"type": "array", "items": S}, "description_md": S},
      ["title", "starts_at", "ends_at"])
def t_schedule_maintenance(ctx: Ctx, title, starts_at, ends_at, services=None, description_md=""):
    start, end = _datetime(starts_at), _datetime(ends_at)
    if end <= start:
        raise ToolError("La fine deve essere dopo l'inizio.")
    m = Maintenance(title=_s(title, 200), description_md=str(description_md or "")[:5000], starts_at=start, ends_at=end,
                    status="scheduled")
    m.services = [find_service(ctx.db, s) for s in (services or [])[:20]]
    ctx.db.add(m)
    ctx.db.flush()
    ctx.audit(entity_type="maintenance", entity_id=m.id, action="create",
              after={"title": m.title, "starts_at": start.isoformat(), "ends_at": end.isoformat()})
    return {"maintenance_id": m.id}
