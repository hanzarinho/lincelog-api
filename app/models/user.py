import uuid
import bcrypt
from datetime import datetime, timezone
from sqlalchemy import Enum as SAEnum
from app.extensions import db


class RoleEnum(str):
    COMPRADOR   = "comprador"
    VENDEDOR    = "vendedor"
    OPERADOR    = "operador"
    FATURAMENTO = "faturamento"
    ADM         = "adm"


ROLE_VALUES = ["comprador", "vendedor", "operador", "faturamento", "adm"]


class User(db.Model):
    __tablename__ = "users"

    id           = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name         = db.Column(db.String(120), nullable=False)
    email        = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role         = db.Column(SAEnum(*ROLE_VALUES, name="role_enum"), nullable=False)
    active       = db.Column(db.Boolean, default=True, nullable=False)
    created_at   = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at   = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # ── Relacionamentos ───────────────────────────────────────────────────────
    orders_as_seller = db.relationship("Order", foreign_keys="Order.seller_id", back_populates="seller", lazy="dynamic")
    purchase_orders  = db.relationship("PurchaseOrder", back_populates="created_by_user", lazy="dynamic")
    audit_logs       = db.relationship("AuditLog", back_populates="user", lazy="dynamic")

    # ── Métodos de senha ──────────────────────────────────────────────────────
    def set_password(self, plain: str) -> None:
        self.password_hash = bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()

    def check_password(self, plain: str) -> bool:
        return bcrypt.checkpw(plain.encode(), self.password_hash.encode())

    def to_dict(self):
        return {
            "id":         self.id,
            "name":       self.name,
            "email":      self.email,
            "role":       self.role,
            "active":     self.active,
            "created_at": self.created_at.isoformat(),
        }

    def __repr__(self):
        return f"<User {self.email} [{self.role}]>"
