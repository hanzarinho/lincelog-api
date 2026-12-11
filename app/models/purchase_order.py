import uuid
from datetime import datetime, timezone
from app.extensions import db


class PurchaseOrder(db.Model):
    __tablename__ = "purchase_orders"

    id           = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    order_number = db.Column(db.String(60), unique=True, nullable=False)
    supplier_name = db.Column(db.String(255), nullable=False)
    carrier_id   = db.Column(db.String(36), db.ForeignKey("carriers.id"), nullable=True)
    file_url     = db.Column(db.String(500))          # URL R2 do PDF
    notes        = db.Column(db.Text)
    received     = db.Column(db.Boolean, default=False, nullable=False)  # True após conferência
    created_by   = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    created_at   = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at   = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # ── Relacionamentos ───────────────────────────────────────────────────────
    carrier        = db.relationship("Carrier", back_populates="purchase_orders")
    created_by_user = db.relationship("User", back_populates="purchase_orders")
    items          = db.relationship("PurchaseOrderItem", back_populates="purchase_order",
                                     cascade="all, delete-orphan", lazy="select")

    def to_dict(self, include_items=False):
        data = {
            "id":            self.id,
            "order_number":  self.order_number,
            "supplier_name": self.supplier_name,
            "carrier_id":    self.carrier_id,
            "carrier":       self.carrier.name if self.carrier else None,
            "file_url":      self.file_url,
            "notes":         self.notes,
            "received":      self.received,
            "created_by":    self.created_by,
            "created_at":    self.created_at.isoformat(),
            "updated_at":    self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_items:
            data["items"] = [i.to_dict() for i in self.items]
        return data


class PurchaseOrderItem(db.Model):
    __tablename__ = "purchase_order_items"

    id                = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    purchase_order_id = db.Column(db.String(36), db.ForeignKey("purchase_orders.id"), nullable=False)
    product_id        = db.Column(db.String(36), db.ForeignKey("products.id"), nullable=True)
    product_name      = db.Column(db.String(255))   # Fallback quando o produto ainda não existe no catálogo
    quantity          = db.Column(db.Numeric(12, 3), nullable=False)
    unit              = db.Column(db.String(10))

    purchase_order = db.relationship("PurchaseOrder", back_populates="items")
    product        = db.relationship("Product", back_populates="purchase_order_items")

    def to_dict(self):
        return {
            "id":                self.id,
            "purchase_order_id": self.purchase_order_id,
            "product_id":        self.product_id,
            "product_name":      self.product_name or (self.product.name if self.product else None),
            "quantity":          float(self.quantity),
            "unit":              self.unit,
        }
