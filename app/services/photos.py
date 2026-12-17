"""Foto principale dei componenti.

La foto principale è un allegato immagine del componente. Se non ne è stata scelta una (o quella scelta è
finita nel cestino) si usa l'ultima immagine caricata. Nessun file nuovo: solo un riferimento all'allegato.
"""
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Attachment, Component


def _images(db: Session):
    return db.query(Attachment).filter(Attachment.entity_type == "component", Attachment.deleted_at.is_(None),
                                       Attachment.thumb_path.isnot(None))


def is_component_image(att: Attachment | None, comp: Component) -> bool:
    return bool(att and att.deleted_at is None and att.thumb_path and att.entity_type == "component"
                and att.entity_id == comp.id)


def cover(db: Session, comp: Component) -> Attachment | None:
    if comp.photo_id:
        att = db.get(Attachment, comp.photo_id)
        if is_component_image(att, comp):
            return att
    return _images(db).filter(Attachment.entity_id == comp.id).order_by(Attachment.id.desc()).first()


def cover_ids(db: Session, comps: list[Component]) -> dict[int, int]:
    """id componente -> id allegato della foto principale, con due query per tutta la lista."""
    ids = [c.id for c in comps]
    if not ids:
        return {}
    alive = {a_id: e_id for a_id, e_id in
             _images(db).filter(Attachment.entity_id.in_(ids)).with_entities(Attachment.id, Attachment.entity_id)}
    out = {c.id: c.photo_id for c in comps if c.photo_id and alive.get(c.photo_id) == c.id}
    latest = (_images(db).filter(Attachment.entity_id.in_([i for i in ids if i not in out]))
              .with_entities(Attachment.entity_id, func.max(Attachment.id)).group_by(Attachment.entity_id))
    out.update({e_id: a_id for e_id, a_id in latest})
    return out


def set_cover(comp: Component, att: Attachment) -> None:
    comp.photo_id = att.id
