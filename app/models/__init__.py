"""Modelli ORM, divisi per area. Importare da qui: `from app.models import Component`."""
from .constants import *  # noqa: F401,F403
from .inventory import (  # noqa: F401
    Attachment, Category, CategoryField, Component, InventoryAudit, InventoryAuditItem,
    Location, Machine, Movement, Project, ProjectItem, Tag, component_tags,
)
from .notify import OutboxItem, Webhook  # noqa: F401
from .ops import (  # noqa: F401
    Change, Incident, IncidentUpdate, Link, Maintenance, Problem, Service, ServiceModule,
    incident_services, maintenance_services, problem_incidents, problem_services,
)
from .security import AuditLog, Operator, OperatorCredential, Signature  # noqa: F401
from .system import PrintItem, Setting  # noqa: F401
from .verification import TestRun, TestTemplate  # noqa: F401
from .purchasing import ORDER_STATUSES, PurchaseOrder, PurchaseOrderLine, Site, Supplier, SupplierPart  # noqa: F401
from .oauth import OAuthClient, OAuthCode, OAuthToken, UploadLink  # noqa: F401
