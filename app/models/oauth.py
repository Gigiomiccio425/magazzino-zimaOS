"""Accessi di Claude tramite il connettore MCP (OAuth 2.1 con PKCE) e link di caricamento foto."""
from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from ..database import Base
from ..timeutil import utcnow


class OAuthClient(Base):
    """Client registrato in automatico (registrazione dinamica): es. claude.ai, Claude Desktop."""
    __tablename__ = "oauth_clients"

    id = Column(Integer, primary_key=True)
    client_id = Column(String(64), nullable=False, unique=True)
    name = Column(String(200), default="")
    redirect_uris = Column(JSON, default=list)
    created_at = Column(DateTime, default=utcnow)


class OAuthCode(Base):
    __tablename__ = "oauth_codes"

    id = Column(Integer, primary_key=True)
    code_hash = Column(String(64), nullable=False, unique=True)
    client_id = Column(String(64), nullable=False)
    operator_id = Column(Integer, ForeignKey("operators.id"), nullable=False)
    signature_id = Column(Integer, ForeignKey("signatures.id"), nullable=True)
    redirect_uri = Column(String(1000), nullable=False)
    code_challenge = Column(String(128), nullable=False)
    scope = Column(String(200), default="magazzino")
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime)


class OAuthToken(Base):
    """Accesso concesso a un client a nome di un operatore (firma all'autorizzazione)."""
    __tablename__ = "oauth_tokens"

    id = Column(Integer, primary_key=True)
    access_hash = Column(String(64), nullable=False, unique=True)
    refresh_hash = Column(String(64), unique=True)
    client_id = Column(String(64), nullable=False)
    operator_id = Column(Integer, ForeignKey("operators.id"), nullable=False)
    signature_id = Column(Integer, ForeignKey("signatures.id"), nullable=True)
    scope = Column(String(200), default="magazzino")
    expires_at = Column(DateTime, nullable=False)
    refresh_expires_at = Column(DateTime)
    created_at = Column(DateTime, default=utcnow)
    last_used_at = Column(DateTime)
    revoked_at = Column(DateTime)

    operator = relationship("Operator")


class UploadLink(Base):
    """Link temporaneo (creato da Claude) per caricare foto dal telefono su un elemento."""
    __tablename__ = "upload_links"

    id = Column(Integer, primary_key=True)
    token_hash = Column(String(64), nullable=False, unique=True)
    entity_type = Column(String(20), nullable=False)
    entity_id = Column(Integer, nullable=False)
    operator_id = Column(Integer, ForeignKey("operators.id"), nullable=False)
    signature_id = Column(Integer, ForeignKey("signatures.id"), nullable=True)
    expires_at = Column(DateTime, nullable=False)
    uploads = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=utcnow)
