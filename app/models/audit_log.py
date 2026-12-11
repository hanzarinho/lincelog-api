import uuid
from datetime import datetime, timezone
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import JSON
from app.extensions import db


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id          = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    entity_type = db.Column(db.String(50), nullable=False)   # 'order', 'route', 'purchase_order'…
    entity_id   = db.Column(db.String(36), nullable=False)
    action      = db.Column(db.String(50), nullable=False)   # 'status_change', 'upload', 'create'…
    old_value   = db.Column(JSONB().with_variant(JSON(), "sqlite"))
    new_value   = db.Column(JSONB().with_variant(JSON(), "sqlite"))
    user_id     = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=True)
    timestamp   = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    user = db.relationship("User", back_populates="audit_logs")

    def to_dict(self):
        return {
            "id":          self.id,
            "entity_type": self.entity_type,
            "entity_id":   self.entity_id,
            "action":      self.action,
            "old_value":   self.old_value,
            "new_value":   self.new_value,
            "user_id":     self.user_id,
            "user":        self.user.name if self.user else None,
            "timestamp":   self.timestamp.isoformat(),
        }
