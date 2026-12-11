import uuid
from datetime import datetime, timezone
from sqlalchemy import Enum as SAEnum
from app.extensions import db


class RouteStatusEnum:
    ATIVO     = "ativo"
    CANCELADO = "cancelado"


ROUTE_STATUS_VALUES = ["ativo", "cancelado"]


class DeliveryRoute(db.Model):
    __tablename__ = "delivery_routes"

    id           = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    route_number = db.Column(db.String(30), unique=True, nullable=False)
    carrier_id   = db.Column(db.String(36), db.ForeignKey("carriers.id"), nullable=False)
    driver_id    = db.Column(db.String(36), db.ForeignKey("drivers.id"), nullable=False)
    vehicle_id   = db.Column(db.String(36), db.ForeignKey("vehicles.id"), nullable=False)
    status       = db.Column(
        SAEnum(*ROUTE_STATUS_VALUES, name="route_status_enum"),
        default="ativo",
        nullable=False,
    )
    notes        = db.Column(db.Text)
    created_by   = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    created_at   = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at   = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # ── Relacionamentos ───────────────────────────────────────────────────────
    carrier      = db.relationship("Carrier", back_populates="delivery_routes")
    driver       = db.relationship("Driver", back_populates="delivery_routes")
    vehicle      = db.relationship("Vehicle", back_populates="delivery_routes")
    route_orders = db.relationship("RouteOrder", back_populates="route",
                                   cascade="all, delete-orphan", lazy="select")

    def to_dict(self, include_orders=False):
        data = {
            "id":           self.id,
            "route_number": self.route_number,
            "carrier_id":   self.carrier_id,
            "carrier":      self.carrier.name if self.carrier else None,
            "driver_id":    self.driver_id,
            "driver":       self.driver.name if self.driver else None,
            "vehicle_id":   self.vehicle_id,
            "plate":        self.vehicle.plate if self.vehicle else None,
            "status":       self.status,
            "notes":        self.notes,
            "created_by":   self.created_by,
            "created_at":   self.created_at.isoformat(),
            "total_orders": len(self.route_orders),
        }
        if include_orders:
            data["orders"] = [ro.to_dict() for ro in self.route_orders]
        return data


class RouteOrder(db.Model):
    """Tabela de associação entre roteiros e pedidos."""
    __tablename__ = "route_orders"

    id       = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    route_id = db.Column(db.String(36), db.ForeignKey("delivery_routes.id"), nullable=False)
    order_id = db.Column(db.String(36), db.ForeignKey("orders.id"), nullable=False)

    __table_args__ = (db.UniqueConstraint("route_id", "order_id", name="uq_route_order"),)

    route = db.relationship("DeliveryRoute", back_populates="route_orders")
    order = db.relationship("Order", back_populates="route_orders")

    def to_dict(self):
        o = self.order
        return {
            "route_order_id": self.id,
            "order_id":       self.order_id,
            "order_number":   o.order_number if o else None,
            "client":         o.client.company_name if o and o.client else None,
            "city":           o.client.city if o and o.client else None,
            "total_boxes":    o.total_boxes if o else None,
            "nfe_number":     o.invoice.nfe_number if o and o.invoice else None,
        }
