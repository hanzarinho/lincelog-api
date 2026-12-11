import uuid
from datetime import datetime, timezone
from app.extensions import db


class Client(db.Model):
    __tablename__ = "clients"

    id           = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    company_name = db.Column(db.String(255), nullable=False)   # Razão social
    trade_name   = db.Column(db.String(255))                   # Nome fantasia
    cnpj         = db.Column(db.String(20), unique=True, nullable=False)
    ie           = db.Column(db.String(30))                    # Inscrição estadual
    address      = db.Column(db.String(255))
    city         = db.Column(db.String(100))
    state        = db.Column(db.String(2))
    zip_code     = db.Column(db.String(10))
    phone        = db.Column(db.String(20))
    email        = db.Column(db.String(255))
    active       = db.Column(db.Boolean, default=True, nullable=False)
    created_at   = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    orders = db.relationship("Order", back_populates="client", lazy="dynamic")

    def to_dict(self):
        return {
            "id":           self.id,
            "company_name": self.company_name,
            "trade_name":   self.trade_name,
            "cnpj":         self.cnpj,
            "ie":           self.ie,
            "address":      self.address,
            "city":         self.city,
            "state":        self.state,
            "zip_code":     self.zip_code,
            "phone":        self.phone,
            "email":        self.email,
            "active":       self.active,
            "created_at":   self.created_at.isoformat(),
        }


class Carrier(db.Model):
    __tablename__ = "carriers"

    id         = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name       = db.Column(db.String(255), nullable=False)
    cnpj       = db.Column(db.String(20))
    phone      = db.Column(db.String(20))
    email      = db.Column(db.String(255))
    active     = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    purchase_orders  = db.relationship("PurchaseOrder", back_populates="carrier", lazy="dynamic")
    delivery_routes  = db.relationship("DeliveryRoute", back_populates="carrier", lazy="dynamic")
    vehicles         = db.relationship("Vehicle", back_populates="carrier", lazy="dynamic")

    def to_dict(self):
        return {
            "id":         self.id,
            "name":       self.name,
            "cnpj":       self.cnpj,
            "phone":      self.phone,
            "email":      self.email,
            "active":     self.active,
            "created_at": self.created_at.isoformat(),
        }


class Driver(db.Model):
    __tablename__ = "drivers"

    id         = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name       = db.Column(db.String(120), nullable=False)
    cpf        = db.Column(db.String(14), unique=True)
    cnh        = db.Column(db.String(20))
    phone      = db.Column(db.String(20))
    active     = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    delivery_routes = db.relationship("DeliveryRoute", back_populates="driver", lazy="dynamic")

    def to_dict(self):
        return {
            "id":         self.id,
            "name":       self.name,
            "cpf":        self.cpf,
            "cnh":        self.cnh,
            "phone":      self.phone,
            "active":     self.active,
            "created_at": self.created_at.isoformat(),
        }


class Vehicle(db.Model):
    __tablename__ = "vehicles"

    id         = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    plate      = db.Column(db.String(10), unique=True, nullable=False)
    model      = db.Column(db.String(100))
    carrier_id = db.Column(db.String(36), db.ForeignKey("carriers.id"), nullable=True)
    active     = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    carrier         = db.relationship("Carrier", back_populates="vehicles")
    delivery_routes = db.relationship("DeliveryRoute", back_populates="vehicle", lazy="dynamic")

    def to_dict(self):
        return {
            "id":         self.id,
            "plate":      self.plate,
            "model":      self.model,
            "carrier_id": self.carrier_id,
            "carrier":    self.carrier.name if self.carrier else None,
            "active":     self.active,
            "created_at": self.created_at.isoformat(),
        }


class Separator(db.Model):
    __tablename__ = "separators"

    id         = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name       = db.Column(db.String(120), nullable=False)
    badge      = db.Column(db.String(30))                 # Número de crachá / matrícula
    active     = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    orders = db.relationship("Order", back_populates="separator", lazy="dynamic")

    def to_dict(self):
        return {
            "id":         self.id,
            "name":       self.name,
            "badge":      self.badge,
            "active":     self.active,
            "created_at": self.created_at.isoformat(),
        }
