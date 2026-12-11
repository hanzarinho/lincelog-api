# Expõe todos os modelos para que o Alembic os detecte automaticamente
from .user import User, RoleEnum  # noqa: F401
from .purchase_order import PurchaseOrder, PurchaseOrderItem  # noqa: F401
from .product import Product, StockMovement  # noqa: F401
from .order import Order, OrderItem, OrderStatusEnum  # noqa: F401
from .invoice import Invoice  # noqa: F401
from .route import DeliveryRoute, RouteOrder, RouteStatusEnum  # noqa: F401
from .master import Client, Carrier, Driver, Vehicle, Separator  # noqa: F401
from .audit_log import AuditLog  # noqa: F401
