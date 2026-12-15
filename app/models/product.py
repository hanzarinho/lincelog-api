import uuid
from datetime import datetime, timezone
from app.extensions import db


class Product(db.Model):
    __tablename__ = "products"

    id          = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    code        = db.Column(db.String(60), unique=True, nullable=False)
    name        = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    unit        = db.Column(db.String(10), default="UN")
    stock_qty   = db.Column(db.Numeric(12, 3), default=0, nullable=False)
    min_stock   = db.Column(db.Numeric(12, 3), default=0)        # Estoque mínimo
    price       = db.Column(db.Numeric(12, 4), default=0)        # Preço de venda
    ipi         = db.Column(db.Numeric(5, 2), default=0)         # IPI (%)
    discount    = db.Column(db.Numeric(5, 2), default=0)         # Desconto (%)
    barcode     = db.Column(db.String(60))                        # Código de barras / EAN
    category    = db.Column(db.String(100))                       # Categoria / Grupo
    active      = db.Column(db.Boolean, default=True, nullable=False)
    created_at  = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at  = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # ── Relacionamentos ───────────────────────────────────────────────────────
    purchase_order_items = db.relationship("PurchaseOrderItem", back_populates="product", lazy="dynamic")
    order_items          = db.relationship("OrderItem", back_populates="product", lazy="dynamic")
    stock_movements      = db.relationship("StockMovement", back_populates="product",
                                           order_by="StockMovement.created_at.desc()", lazy="dynamic")

    def to_dict(self):
        return {
            "id":          self.id,
            "code":        self.code,
            "name":        self.name,
            "description": self.description,
            "unit":        self.unit,
            "stock_qty":   float(self.stock_qty),
            "min_stock":   float(self.min_stock or 0),
            "price":       float(self.price or 0),
            "ipi":         float(self.ipi or 0),
            "discount":    float(self.discount or 0),
            "barcode":     self.barcode,
            "category":    self.category,
            "active":      self.active,
            "created_at":  self.created_at.isoformat(),
        }


class StockMovement(db.Model):
    """Registro imutável de cada entrada ou saída de estoque."""
    __tablename__ = "stock_movements"

    id                = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    product_id        = db.Column(db.String(36), db.ForeignKey("products.id"), nullable=False)
    # "in" = entrada (recebimento), "out" = saída (pedido faturado)
    movement_type     = db.Column(db.String(30), nullable=False)
    quantity          = db.Column(db.Numeric(12, 3), nullable=False)
    reference_type    = db.Column(db.String(30))    # "purchase_order" | "order"
    reference_id      = db.Column(db.String(36))
    created_by        = db.Column(db.String(36), db.ForeignKey("users.id"))
    created_at        = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    product = db.relationship("Product", back_populates="stock_movements")

    def to_dict(self):
        return {
            "id":             self.id,
            "product_id":     self.product_id,
            "movement_type":  self.movement_type,
            "quantity":       float(self.quantity),
            "reference_type": self.reference_type,
            "reference_id":   self.reference_id,
            "created_by":     self.created_by,
            "created_at":     self.created_at.isoformat(),
        }
