"""OAuth 2.1 minimo per il connettore MCP: registrazione dinamica dei client, codice con PKCE (S256),
token di accesso (1 ora) e di rinnovo (60 giorni, ruotato a ogni uso), revoca.

I segreti non si salvano mai in chiaro: solo SHA-256. Ogni accesso è legato a un operatore e alla firma
fatta quando l'ha autorizzato: le modifiche di Claude finiscono nel registro a nome suo.
"""
import base64
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from ..models import OAuthClient, OAuthCode, OAuthToken, Operator
from ..timeutil import utcnow

SCOPE = "magazzino"
CODE_TTL = timedelta(minutes=5)
ACCESS_TTL = timedelta(hours=1)
REFRESH_TTL = timedelta(days=60)
MAX_REDIRECTS = 10


class OAuthError(Exception):
    def __init__(self, error: str, description: str, status: int = 400):
        super().__init__(description)
        self.error, self.description, self.status = error, description, status


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _valid_redirect(uri: str) -> bool:
    u = urlparse(uri)
    if u.scheme == "https" and u.netloc:
        return True
    # client locali (Claude Desktop, Claude Code): solo loopback in http
    return u.scheme == "http" and (u.hostname or "") in ("localhost", "127.0.0.1", "::1")


def register_client(db: Session, payload: dict) -> OAuthClient:
    uris = payload.get("redirect_uris")
    if not isinstance(uris, list) or not uris or len(uris) > MAX_REDIRECTS:
        raise OAuthError("invalid_redirect_uri", "redirect_uris mancante o non valido.")
    uris = [str(u)[:1000] for u in uris]
    if not all(_valid_redirect(u) for u in uris):
        raise OAuthError("invalid_redirect_uri", "Gli indirizzi di ritorno devono essere https (o localhost).")
    client = OAuthClient(client_id="mcp-" + secrets.token_urlsafe(18), name=str(payload.get("client_name") or "")[:200],
                         redirect_uris=uris)
    db.add(client)
    db.flush()
    return client


def get_client(db: Session, client_id: str) -> OAuthClient | None:
    return db.query(OAuthClient).filter_by(client_id=client_id or "").first()


def check_authorize(db: Session, params) -> OAuthClient:
    """Controlla una richiesta di autorizzazione; errore se non si può nemmeno tornare al client."""
    client = get_client(db, params.get("client_id", ""))
    if client is None:
        raise OAuthError("invalid_client", "Client sconosciuto: ricollega il connettore da Claude.")
    if params.get("redirect_uri") not in (client.redirect_uris or []):
        raise OAuthError("invalid_request", "Indirizzo di ritorno non registrato per questo client.")
    if params.get("response_type") != "code":
        raise OAuthError("unsupported_response_type", "Solo response_type=code.")
    if params.get("code_challenge_method") != "S256" or not params.get("code_challenge"):
        raise OAuthError("invalid_request", "Serve PKCE con code_challenge_method=S256.")
    return client


def issue_code(db: Session, client: OAuthClient, op: Operator, signature_id: int, redirect_uri: str,
               code_challenge: str) -> str:
    code = secrets.token_urlsafe(32)
    db.add(OAuthCode(code_hash=digest(code), client_id=client.client_id, operator_id=op.id, signature_id=signature_id,
                     redirect_uri=redirect_uri, code_challenge=code_challenge[:128], scope=SCOPE,
                     expires_at=utcnow() + CODE_TTL))
    db.flush()
    return code


def _pkce_ok(verifier: str, challenge: str) -> bool:
    if not verifier or not 43 <= len(verifier) <= 128:
        return False
    calc = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return secrets.compare_digest(calc, challenge)


def _new_tokens(db: Session, client_id: str, operator_id: int, signature_id: int | None) -> tuple[OAuthToken, dict]:
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(40)
    now = utcnow()
    tok = OAuthToken(access_hash=digest(access), refresh_hash=digest(refresh), client_id=client_id,
                     operator_id=operator_id, signature_id=signature_id, scope=SCOPE, expires_at=now + ACCESS_TTL,
                     refresh_expires_at=now + REFRESH_TTL, created_at=now)
    db.add(tok)
    db.flush()
    return tok, {"access_token": access, "token_type": "Bearer", "expires_in": int(ACCESS_TTL.total_seconds()),
                 "refresh_token": refresh, "scope": SCOPE}


def exchange_code(db: Session, form) -> dict:
    code = db.query(OAuthCode).filter_by(code_hash=digest(str(form.get("code") or ""))).first()
    now = utcnow()
    if code is None or code.used_at is not None or code.expires_at < now:
        raise OAuthError("invalid_grant", "Codice non valido o scaduto.")
    code.used_at = now  # un codice si presenta una volta sola, anche se il tentativo è sbagliato
    if code.client_id != form.get("client_id") or code.redirect_uri != form.get("redirect_uri"):
        raise OAuthError("invalid_grant", "Codice emesso per un altro client.")
    if not _pkce_ok(str(form.get("code_verifier") or ""), code.code_challenge):
        raise OAuthError("invalid_grant", "Verifica PKCE fallita.")
    _tok, body = _new_tokens(db, code.client_id, code.operator_id, code.signature_id)
    return body


def refresh(db: Session, form) -> dict:
    tok = db.query(OAuthToken).filter_by(refresh_hash=digest(str(form.get("refresh_token") or ""))).first()
    now = utcnow()
    if tok is None or tok.revoked_at is not None or (tok.refresh_expires_at and tok.refresh_expires_at < now):
        raise OAuthError("invalid_grant", "Accesso revocato o scaduto: ricollega il connettore.")
    if form.get("client_id") and form.get("client_id") != tok.client_id:
        raise OAuthError("invalid_grant", "Token emesso per un altro client.")
    op = tok.operator
    if op is None or not op.active:
        raise OAuthError("invalid_grant", "Operatore non più attivo.")
    tok.revoked_at = now  # rotazione: il vecchio non vale più
    _new, body = _new_tokens(db, tok.client_id, tok.operator_id, tok.signature_id)
    return body


def verify_access(db: Session, token: str) -> OAuthToken | None:
    tok = db.query(OAuthToken).filter_by(access_hash=digest(token or "")).first()
    now = utcnow()
    if tok is None or tok.revoked_at is not None or tok.expires_at < now:
        return None
    if tok.operator is None or not tok.operator.active:
        return None
    tok.last_used_at = now
    return tok


def revoke(db: Session, token: str) -> None:
    h = digest(token or "")
    tok = db.query(OAuthToken).filter((OAuthToken.access_hash == h) | (OAuthToken.refresh_hash == h)).first()
    if tok is not None and tok.revoked_at is None:
        tok.revoked_at = utcnow()


def active_grants(db: Session) -> list[dict]:
    """Accessi attivi raggruppati per client e operatore (per la pagina di gestione)."""
    now = utcnow()
    rows = (db.query(OAuthToken).filter(OAuthToken.revoked_at.is_(None), OAuthToken.refresh_expires_at > now)
            .order_by(OAuthToken.created_at.desc()).all())
    clients = {c.client_id: c for c in db.query(OAuthClient)}
    out = []
    for t in rows:
        c = clients.get(t.client_id)
        out.append({"token": t, "client": c.name if c and c.name else t.client_id, "operator": t.operator})
    return out
