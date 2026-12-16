"""Pagina "Claude": come collegare il connettore, accessi attivi (revocabili), azioni fatte da Claude."""
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import flash, is_fetch, redirect, render
from ..models import AuditLog, OAuthToken
from ..services import audit, mcp_tools, oauth
from ..services.settings_store import get_setting, set_setting
from ..services.signing import SignerInfo, require_signer
from ..timeutil import utcnow
from .mcp import public_base

router = APIRouter()


@router.get("/claude")
def claude_page(request: Request, db: Session = Depends(get_db)):
    actions = (db.query(AuditLog).filter(AuditLog.actor_type == mcp_tools.AGENT)
               .order_by(AuditLog.id.desc()).limit(40).all())
    return render(request, "claude.html", {
        "grants": oauth.active_grants(db), "actions": actions, "public_url": get_setting(db, "mcp_public_url") or "",
        "endpoint": f"{public_base(request, db)}/mcp", "tools": list(mcp_tools.TOOLS.values()),
    })


@router.post("/claude/url")
async def claude_url(request: Request, db: Session = Depends(get_db),
                     signer: SignerInfo = Depends(require_signer(critical=True))):
    form = await request.form()
    url = str(form.get("mcp_public_url") or "").strip().rstrip("/")
    if url:
        u = urlparse(url)
        if u.scheme != "https" or not u.netloc or u.path not in ("", "/"):
            msg = "Serve l'indirizzo https del tunnel, senza percorso (es. https://magazzino.tuodominio.it)."
            if is_fetch(request):
                return JSONResponse({"error": "invalid", "message": msg}, status_code=422)
            flash(request, msg, "error")
            return redirect(request, "/claude")
    before = get_setting(db, "mcp_public_url") or ""
    set_setting(db, "mcp_public_url", url)
    audit.record(db, entity_type="settings", entity_id=None, action="update", before={"mcp_public_url": before},
                 after={"mcp_public_url": url}, signer=signer)
    db.commit()
    flash(request, "Indirizzo pubblico salvato.")
    return redirect(request, "/claude")


@router.post("/claude/grants/{gid}/revoke")
def claude_revoke(gid: int, request: Request, db: Session = Depends(get_db),
                  signer: SignerInfo = Depends(require_signer())):
    tok = db.get(OAuthToken, gid)
    if tok is not None and tok.revoked_at is None:
        tok.revoked_at = utcnow()
        audit.record(db, entity_type="oauth_token", entity_id=tok.id, action="revoke",
                     after={"client_id": tok.client_id, "operator_id": tok.operator_id}, signer=signer)
        db.commit()
        flash(request, "Accesso di Claude revocato.")
    return redirect(request, "/claude")
