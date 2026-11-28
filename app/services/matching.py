"""Cosa corrisponde a un testo cercato o letto (codice, QR, OCR): pezzi già in magazzino e modelli del catalogo.

Serve alla finestra di scelta: l'operatore apre un pezzo che ha già, ne aggiunge uno uguale,
oppure parte da un modello del catalogo.
"""
import re

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from ..models import Component
from . import presets

MAX_EXISTING = 8
MAX_PRESETS = 8


def _existing(db: Session, value: str, part: str | None) -> list[Component]:
    like = f"%{value}%"
    words = [w for w in re.split(r"\s+", value) if len(w) >= 2][:6]
    conds = [Component.asset_tag.ilike(like), Component.serial_number.ilike(like), Component.stock_serial.ilike(like),
             Component.ref_code.ilike(like), Component.object_code.ilike(like), Component.model.ilike(like)]
    if words:
        conds.append(and_(*[Component.name.ilike(f"%{w}%") for w in words]))
    if part:
        conds += [Component.object_code.ilike(part), Component.model.ilike(f"%{part}%")]
    return (db.query(Component).filter(Component.deleted_at.is_(None), or_(*conds))
            .order_by(Component.name).limit(MAX_EXISTING).all())


def _place(c: Component) -> str:
    if c.machine_id and c.machine:
        return c.machine.name
    if c.location_id and c.place:
        return c.place.name
    return ""


def match(db: Session, value: str) -> dict:
    value = " ".join((value or "").split())[:160]
    if len(value) < 2:
        return {"query": value, "existing": [], "presets": [], "recognized": None}
    found = presets.recognize(value)
    hits = [found] if found else []
    for p in presets.search(value, limit=MAX_PRESETS) + (presets.search(found.part, limit=3) if found and found.part else []):
        if all(p.id != h.id for h in hits):
            hits.append(p)
    existing = _existing(db, value, found.part if found else None)
    return {
        "query": value,
        "recognized": found.id if found else None,
        "existing": [{"id": c.id, "name": c.name, "tag": c.asset_tag or "", "serial": c.stock_serial or "",
                      "place": _place(c), "quantity": c.quantity if c.tracking == "quantity" else None,
                      "url": f"/components/{c.id}", "clone": f"/components/new?clone={c.id}"} for c in existing],
        "presets": [{**p.as_dict(), "url": f"/components/new?preset={p.id}"} for p in hits[:MAX_PRESETS]],
    }
