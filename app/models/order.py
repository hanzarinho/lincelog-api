import uuid
from datetime import datetime, timezone
from sqlalchemy import Enum as SAEnum
from app.extensions import db


class OrderStatusEnum:
    PEDIDO_GERADO    = "pedido_gerado"
    EM_SEPARACAO     = "em_separacao"
    SEPARADO         = "separado"
    PEDIDO_COM_FALTA = "pedido_com_falta"
    EM_ROTA          = "em_rota"
    ENTREGUE         = "entregue"
    CANCELADO        = "cancelado"
    ERRO             = "erro"


ORDER_STATUS_VALUES = [
    "pedido_gerado",
    "em_separacao",
    "separado",
    "pedido_com_falta",
    "em_rota",
    "entregue",
    "cancelado",
    "erro",
]

# Transições permitidas por role
# chave: status_atual → lista de próximos status permitidos
STATUS_TRANSITIONS = {
    "pedido_gerado":    ["em_separacao", "cancelado", "erro"],
    "em_separacao":     ["separado", "pedido_com_falta", "cancelado", "erro"],
    "separado":         ["em_rota", "cancelado", "erro"],
    "pedido_com_falta": ["em_separacao", "cancelado", "erro"],
    "em_rota":          ["entregue", "erro"],
    "entregue":         [],
    "cancelado":        [],
    "erro":             ["pedido_gerado", "cancelado"],
}


class Order(db.Model):
    __tablename__ = "orders"

    id           = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    order_number = db.Column(db.String(30), unique=True, nullable=False)
    client_id    = db.Column(db.String(36), db.ForeignKey("clients.id"), nullable=False)
    seller_id    = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    status       = db.Column(
        SAEnum(*ORDER_STATUS_VALUES, name="order_status_enum"),
        default="pedido_gerado",
        nullable=False,
    )
    # Preenchidos na etapa de separação
    separator_id = db.Column(db.String(36), db.ForeignKey("separators.id"), nullable=True)
    total_boxes  = db.Column(db.Integer, nullable=True)
    notes        = db.Column(db.Text)
    created_at   = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at   = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # ── Relacionamentos ───────────────────────────────────────────────────────
    client    = db.relationship("Client", back_populates="orders")
    seller    = db.relationship("User", foreign_keys=[seller_id], back_populates="orders_as_seller")
    separator = db.relationship("Separator", back_populates="orders")
    items     = db.relationship("OrderItem", back_populates="order",
                                cascade="all, delete-orphan", lazy="select")
    invoice   = db.relationship("Invoice", back_populates="order", uselist=False)
    route_orders = db.relationship("RouteOrder", back_populates="order", lazy="dynamic")

    def to_dict(self, include_items=False):
        # Verifica invoice via query direta para evitar problema de lazy loading
        from app.models.invoice import Invoice
        from app.extensions import db
        has_inv = db.session.query(Invoice.id).filter_by(order_id=self.id).first() is not None

        data = {
            "id":           self.id,
            "order_number": self.order_number,
            "client_id":    self.client_id,
            "client":       self.client.company_name if self.client else None,
            "city":         self.client.city if self.client else None,
            "seller_id":    self.seller_id,
            "seller":       self.seller.name if self.seller else None,
            "status":       self.status,
            "separator_id": self.separator_id,
            "separator":    self.separator.name if self.separator else None,
            "total_boxes":  self.total_boxes,
            "notes":        self.notes,
            "has_invoice":  has_inv,
            "created_at":   self.created_at.isoformat(),
            "updated_at":   self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_items:
            data["items"] = [i.to_dict() for i in self.items]
        return data


class OrderItem(db.Model):
    __tablename__ = "order_items"

    id         = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    order_id   = db.Column(db.String(36), db.ForeignKey("orders.id"), nullable=False)
    product_id = db.Column(db.String(36), db.ForeignKey("products.id"), nullable=False)
    quantity   = db.Column(db.Numeric(12, 3), nullable=False)

    order   = db.relationship("Order", back_populates="items")
    product = db.relationship("Product", back_populates="order_items")

    def to_dict(self):
        return {
            "id":           self.id,
            "order_id":     self.order_id,
            "product_id":   self.product_id,
            "product_code": self.product.code if self.product else None,
            "product_name": self.product.name if self.product else None,
            "unit":         self.product.unit if self.product else None,
            "quantity":     float(self.quantity),
        }
