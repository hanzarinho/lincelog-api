import uuid
from datetime import datetime, timezone
from app.extensions import db


class Invoice(db.Model):
    __tablename__ = "invoices"

    id          = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    order_id    = db.Column(db.String(36), db.ForeignKey("orders.id"), unique=True, nullable=False)
    nfe_number  = db.Column(db.String(60))                # Número da NF-e
    nfe_pdf_url = db.Column(db.String(500))               # R2 — DANFE PDF
    nfe_xml_url = db.Column(db.String(500))               # R2 — XML estruturado
    boleto_url  = db.Column(db.String(500))               # R2 — Boleto bancário (nullable)
    issued_by   = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    issued_at   = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at  = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # ── Relacionamentos ───────────────────────────────────────────────────────
    order     = db.relationship("Order", back_populates="invoice")
    issued_by_user = db.relationship("User")

    def to_dict(self):
        return {
            "id":          self.id,
            "order_id":    self.order_id,
            "nfe_number":  self.nfe_number,
            "nfe_pdf_url": self.nfe_pdf_url,
            "nfe_xml_url": self.nfe_xml_url,
            "boleto_url":  self.boleto_url,
            "issued_by":   self.issued_by,
            "issued_at":   self.issued_at.isoformat(),
        }
