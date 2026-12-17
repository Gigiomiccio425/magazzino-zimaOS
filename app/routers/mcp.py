"""Connettore MCP per Claude: endpoint /mcp (Streamable HTTP, JSON-RPC), OAuth 2.1 e link per le foto.

Questo router NON ha la dipendenza CSRF globale: lo chiamano i server di Claude (token Bearer) e pagine
raggiungibili dal tunnel. La pagina di autorizzazione controlla il CSRF da sola.
Percorsi da lasciare fuori dal login di Umbrel: /mcp, /oauth/*, /.well-known/*, /u/*.
"""
import json
from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from ..core.csrf import CSRFError, verify_csrf
from ..database import get_db
from ..deps import render
from ..models import Operator, UploadLink
from ..services import audit, mcp_tools, oauth, signing
from ..services.settings_store import get_setting
from ..timeutil import utcnow
from ..core.headers import CSP
from ..version import APP_VERSION

router = APIRouter()
PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = (
    "Magazzino hardware e centro di comando del server di Gigio e Dany. Per aggiungere un pezzo usa prima "
    "find_models (catalogo e pezzi già presenti), poi create_component con preset_id. Ogni componente ha una foto "
    "principale: passala a create_component (photo_base64) o usa add_photo se hai il file, altrimenti "
    "create_upload_link e dai il link all'utente; get_photo la mostra, set_main_photo la cambia. Dopo interventi sul server registra "
    "sempre cosa hai fatto con add_changelog (e open_incident/update_incident se c'è un disservizio). "
    "Ogni modifica è firmata a nome dell'operatore che ha autorizzato il connettore."
)


def public_base(request: Request, db: Session) -> str:
    """Indirizzo pubblico (tunnel) del magazzino: impostazione, altrimenti quello della richiesta."""
    url = (get_setting(db, "mcp_public_url") or "").strip().rstrip("/")
    if url:
        return url
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{request.url.scheme}://{host}".rstrip("/")


# ------------------------------------------------------------------ metadati OAuth
def _resource_meta(request: Request, db: Session) -> dict:
    base = public_base(request, db)
    return {"resource": f"{base}/mcp", "authorization_servers": [base], "scopes_supported": [oauth.SCOPE],
            "bearer_methods_supported": ["header"], "resource_name": "GD Magazzino"}


@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/mcp")
def protected_resource(request: Request, db: Session = Depends(get_db)):
    return JSONResponse(_resource_meta(request, db))


@router.get("/.well-known/oauth-authorization-server")
@router.get("/.well-known/oauth-authorization-server/mcp")
def authorization_server(request: Request, db: Session = Depends(get_db)):
    base = public_base(request, db)
    return JSONResponse({
        "issuer": base, "authorization_endpoint": f"{base}/oauth/authorize", "token_endpoint": f"{base}/oauth/token",
        "registration_endpoint": f"{base}/oauth/register", "revocation_endpoint": f"{base}/oauth/revoke",
        "response_types_supported": ["code"], "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"], "token_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": [oauth.SCOPE],
    })


def _oauth_error(exc: oauth.OAuthError) -> JSONResponse:
    return JSONResponse({"error": exc.error, "error_description": exc.description}, status_code=exc.status,
                        headers={"Cache-Control": "no-store"})


@router.post("/oauth/register")
async def register(request: Request, db: Session = Depends(get_db)):
    try:
        payload = await request.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        return _oauth_error(oauth.OAuthError("invalid_client_metadata", "Corpo JSON non valido."))
    try:
        client = oauth.register_client(db, payload)
    except oauth.OAuthError as exc:
        return _oauth_error(exc)
    db.commit()
    return JSONResponse({"client_id": client.client_id, "client_name": client.name, "redirect_uris": client.redirect_uris,
                         "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
                         "token_endpoint_auth_method": "none",
                         "client_id_issued_at": int(client.created_at.timestamp())}, status_code=201)


def _authorize_ctx(db: Session, params, client, error: str | None = None) -> dict:
    ops = db.query(Operator).filter(Operator.active.is_(True), Operator.password_hash.isnot(None)) \
        .order_by(Operator.name).all()
    return {"client": client, "params": dict(params), "operators": ops, "error": error,
            "tools": [t for t in mcp_tools.TOOLS.values()]}


def _allow_redirect(resp: Response, redirect_uri: str) -> Response:
    """La pagina di consenso deve poter mandare il browser al client (redirect dopo il form).

    Chrome applica form-action anche al redirect che segue l'invio, quindi qui aggiungiamo l'origine del
    redirect_uri (già verificato tra quelli registrati dal client).
    """
    u = urlparse(str(redirect_uri or ""))
    if u.scheme in ("http", "https") and u.netloc:
        csp = CSP.replace("form-action 'self'", f"form-action 'self' {u.scheme}://{u.netloc}")
        resp.headers["content-security-policy"] = csp
    return resp


def _consent(request: Request, db: Session, params, client, error: str = "", status_code: int = 200) -> Response:
    resp = render(request, "oauth_authorize.html", _authorize_ctx(db, params, client, error), status_code=status_code)
    return _allow_redirect(resp, params.get("redirect_uri"))


@router.get("/oauth/authorize")
def authorize_page(request: Request, db: Session = Depends(get_db)):
    try:
        client = oauth.check_authorize(db, request.query_params)
    except oauth.OAuthError as exc:
        return render(request, "oauth_error.html", {"message": exc.description}, status_code=400)
    return _consent(request, db, request.query_params, client)


def _back_to_client(redirect_uri: str, **params) -> RedirectResponse:
    sep = "&" if urlparse(redirect_uri).query else "?"
    return RedirectResponse(redirect_uri + sep + urlencode({k: v for k, v in params.items() if v}), status_code=303)


@router.post("/oauth/authorize")
async def authorize_submit(request: Request, db: Session = Depends(get_db)):
    try:
        await verify_csrf(request)
    except CSRFError:
        return render(request, "oauth_error.html", {"message": "Sessione scaduta: torna su Claude e riprova."},
                      status_code=403)
    form = await request.form()
    try:
        client = oauth.check_authorize(db, form)
    except oauth.OAuthError as exc:
        return render(request, "oauth_error.html", {"message": exc.description}, status_code=400)
    redirect_uri, state = form.get("redirect_uri"), form.get("state")
    if form.get("decision") != "allow":
        return _back_to_client(redirect_uri, error="access_denied", state=state)
    op_id = str(form.get("operator_id") or "")
    op = db.get(Operator, int(op_id)) if op_id.isdigit() else None
    if op is None or not op.active:
        return _consent(request, db, form, client, "Scegli un operatore.", 422)
    if signing.is_locked(op):
        return _consent(request, db, form, client, "Troppi tentativi: riprova tra qualche minuto.", 429)
    if not signing.verify_password(str(form.get("password") or ""), op.password_hash):
        signing.register_failure(db, op)
        return _consent(request, db, form, client, "Password sbagliata.", 403)
    signing.register_success(db, op)
    sig = signing.create_signature(db, request, op, "password", purpose=f"Accesso Claude MCP: {client.name or client.client_id}")
    code = oauth.issue_code(db, client, op, sig.id, redirect_uri, str(form.get("code_challenge")))
    audit.record(db, entity_type="oauth_client", entity_id=client.id, action="authorize",
                 after={"client": client.name or client.client_id, "operator": op.name},
                 signer=signing.SignerInfo(op.id, op.name, bool(op.is_admin), sig.id, 0))
    db.commit()
    return _back_to_client(redirect_uri, code=code, state=state, iss=public_base(request, db))


@router.post("/oauth/token")
async def token(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    try:
        grant = form.get("grant_type")
        if grant == "authorization_code":
            body = oauth.exchange_code(db, form)
        elif grant == "refresh_token":
            body = oauth.refresh(db, form)
        else:
            raise oauth.OAuthError("unsupported_grant_type", "Solo authorization_code e refresh_token.")
    except oauth.OAuthError as exc:
        db.commit()  # i codici/token usati restano segnati
        return _oauth_error(exc)
    db.commit()
    return JSONResponse(body, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})


@router.post("/oauth/revoke")
async def revoke(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    oauth.revoke(db, str(form.get("token") or ""))
    db.commit()
    return Response(status_code=200)


# ------------------------------------------------------------------ endpoint MCP (JSON-RPC su HTTP)
def _unauthorized(request: Request, db: Session) -> Response:
    meta = f"{public_base(request, db)}/.well-known/oauth-protected-resource/mcp"
    return JSONResponse({"error": "invalid_token", "error_description": "Serve l'autorizzazione del magazzino."},
                        status_code=401,
                        headers={"WWW-Authenticate": f'Bearer realm="magazzino", resource_metadata="{meta}"'})


def _rpc_error(mid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def _handle(request: Request, db: Session, signer, msg: dict) -> dict | None:
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
        return _rpc_error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Richiesta non valida")
    mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
    if "id" not in msg:  # notifica: nessuna risposta
        return None
    if method == "initialize":
        asked = str(params.get("protocolVersion") or "")
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "gd-magazzino", "title": "GD Magazzino", "version": APP_VERSION},
            "instructions": INSTRUCTIONS}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": [t.as_dict() for t in mcp_tools.TOOLS.values()]}}
    if method in ("resources/list", "prompts/list", "resources/templates/list"):
        key = {"resources/list": "resources", "prompts/list": "prompts", "resources/templates/list": "resourceTemplates"}
        return {"jsonrpc": "2.0", "id": mid, "result": {key[method]: []}}
    if method == "tools/call":
        tool = mcp_tools.TOOLS.get(params.get("name"))
        if tool is None:
            return _rpc_error(mid, -32602, f"Strumento sconosciuto: {params.get('name')}")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return _rpc_error(mid, -32602, "arguments deve essere un oggetto")
        allowed = set(tool.schema["properties"])
        unknown = set(args) - allowed
        missing = [r for r in tool.schema["required"] if args.get(r) in (None, "")]
        try:
            if unknown:
                raise mcp_tools.ToolError("Parametri non previsti: " + ", ".join(sorted(unknown)))
            if missing:
                raise mcp_tools.ToolError("Mancano: " + ", ".join(missing))
            ctx = mcp_tools.Ctx(db=db, signer=signer, request=request)
            result = tool.handler(ctx, **args)
            db.commit()
            if isinstance(result, mcp_tools.ImageResult):
                text = json.dumps(result.data, ensure_ascii=False, default=str, indent=1)
                return {"jsonrpc": "2.0", "id": mid, "result": {"content": [
                    {"type": "image", "data": result.b64, "mimeType": result.mime},
                    {"type": "text", "text": text}], "isError": False}}
            text, is_error = json.dumps(result, ensure_ascii=False, default=str, indent=1), False
        except mcp_tools.ToolError as exc:
            db.rollback()
            text, is_error = str(exc), True
        except (TypeError, ValueError) as exc:
            db.rollback()
            text, is_error = f"Parametri non validi: {exc}", True
        return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}], "isError": is_error}}
    return _rpc_error(mid, -32601, f"Metodo non supportato: {method}")


@router.post("/mcp")
async def mcp_endpoint(request: Request, db: Session = Depends(get_db)):
    auth = request.headers.get("authorization", "")
    tok = oauth.verify_access(db, auth[7:].strip()) if auth.lower().startswith("bearer ") else None
    if tok is None:
        return _unauthorized(request, db)
    op = tok.operator
    signer = signing.SignerInfo(op.id, op.name, bool(op.is_admin), tok.signature_id, tok.expires_at.timestamp())
    db.commit()  # ultimo uso
    try:
        payload = await request.json()
    except ValueError:
        return JSONResponse(_rpc_error(None, -32700, "JSON non valido"), status_code=400)
    batch = isinstance(payload, list)
    replies = [r for r in (_handle(request, db, signer, m) for m in (payload if batch else [payload])) if r is not None]
    if not replies:
        return Response(status_code=202)
    return JSONResponse(replies if batch else replies[0])


@router.get("/mcp")
@router.delete("/mcp")
def mcp_no_stream():
    return Response(status_code=405, headers={"Allow": "POST"})


# ------------------------------------------------------------------ foto dal telefono (link creato da Claude)
def _link(db: Session, token: str) -> UploadLink | None:
    link = db.query(UploadLink).filter_by(token_hash=oauth.digest(token)).first()
    if link is None or link.expires_at < utcnow() or link.uploads >= 20:
        return None
    return link


def _link_target(db: Session, link: UploadLink):
    from ..models import Component, Incident, Location, Machine, Service
    model = {"component": Component, "machine": Machine, "location": Location, "service": Service,
             "incident": Incident}[link.entity_type]
    return db.get(model, link.entity_id)


@router.get("/u/{token}", response_class=HTMLResponse)
def upload_page(token: str, request: Request, db: Session = Depends(get_db)):
    link = _link(db, token)
    target = _link_target(db, link) if link else None
    return render(request, "upload_link.html", {"link": link, "target": target, "token": token, "done": None},
                  status_code=200 if link else 410)


@router.post("/u/{token}", response_class=HTMLResponse)
async def upload_submit(token: str, request: Request, db: Session = Depends(get_db)):
    from ..services.uploads import UploadRejected, save_upload
    link = _link(db, token)
    if link is None:
        return render(request, "upload_link.html", {"link": None, "token": token, "done": None}, status_code=410)
    try:
        await verify_csrf(request)
    except CSRFError:
        return render(request, "upload_link.html", {"link": link, "target": _link_target(db, link), "token": token,
                                                    "done": None, "errors": ["Pagina scaduta: ricaricala e riprova."]},
                      status_code=403)
    op = db.get(Operator, link.operator_id)
    signer = signing.SignerInfo(op.id, op.name, bool(op.is_admin), link.signature_id, 0)
    form = await request.form()
    files = [f for f in form.getlist("files") if getattr(f, "filename", "")][:10]
    saved, errors = [], []
    for f in files:
        try:
            att = save_upload(request.app.state.settings, db, f, link.entity_type, link.entity_id, signer)
            audit.record(db, entity_type="attachment", entity_id=att.id, action="create", signer=signer,
                         actor_type=mcp_tools.AGENT,
                         after={"entity": link.entity_type, "entity_id": link.entity_id, "filename": att.filename,
                                "via": "link Claude"})
            saved.append(att.filename)
            link.uploads += 1
        except UploadRejected as exc:
            errors.append(f"{f.filename}: {exc}")
    db.commit()
    return render(request, "upload_link.html", {"link": link, "target": _link_target(db, link), "token": token,
                                                "done": saved, "errors": errors})
