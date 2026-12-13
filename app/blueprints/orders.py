"""
Blueprint: Pedidos de Venda
Prefixo: /api/orders
Roles:    vendedor, faturamento, adm

Endpoints:
  GET    /           — Lista pedidos (filtros: status, date_from, date_to, company_name, city)
  POST   /           — Cria pedido manual
  POST   /import     — Importa pedido via JSON externo
  GET    /<id>       — Detalhe com itens
  PATCH  /<id>       — Atualiza dados do pedido (somente pedido_gerado)
  DELETE /<id>       — Cancela pedido
  GET    /dashboard  — Contadores por status para o dashboard
"""

import uuid
from datetime import datetime
from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.extensions import db
from app.models.order import Order, OrderItem, STATUS_TRANSITIONS
from app.models.product import Product
from app.models.user import User
from app.utils.decorators import role_required
from app.utils.pagination import paginate
from app.utils.responses import success, created, error, not_found, conflict, unprocessable
from app.services.audit import log_create, log_status_change

bp = Blueprint("orders", __name__)

_READ_ROLES  = ("vendedor", "faturamento", "operador", "adm")
_WRITE_ROLES = ("vendedor", "adm")


def _next_order_number() -> str:
    """Gera número sequencial de pedido no formato PED-YYYYMMDD-XXXX."""
    today  = datetime.utcnow().strftime("%Y%m%d")
    prefix = f"PED-{today}-"
    last   = (
        Order.query
        .filter(Order.order_number.like(f"{prefix}%"))
        .order_by(Order.order_number.desc())
        .first()
    )
    seq = 1
    if last:
        try:
            seq = int(last.order_number.split("-")[-1]) + 1
        except ValueError:
            seq = 1
    return f"{prefix}{seq:04d}"


# ── GET /dashboard ────────────────────────────────────────────────────────────
@bp.get("/dashboard")
@jwt_required()
@role_required(*_READ_ROLES)
def dashboard():
    from app.models.order import ORDER_STATUS_VALUES
    from sqlalchemy import func

    counts = (
        db.session.query(Order.status, func.count(Order.id))
        .group_by(Order.status)
        .all()
    )
    result = {s: 0 for s in ORDER_STATUS_VALUES}
    for status, count in counts:
        result[status] = count
    return success(result)


# ── GET / ─────────────────────────────────────────────────────────────────────
@bp.get("/")
@jwt_required()
@role_required(*_READ_ROLES)
def list_orders():
    q = Order.query.order_by(Order.created_at.desc())

    status       = request.args.get("status")
    company_name = request.args.get("company_name")
    city         = request.args.get("city")
    date_from    = request.args.get("date_from")
    date_to      = request.args.get("date_to")

    if status:
        q = q.filter_by(status=status)
    if company_name:
        from app.models.master import Client
        q = q.join(Order.client).filter(Client.company_name.ilike(f"%{company_name}%"))
    if city:
        from app.models.master import Client
        q = q.join(Order.client).filter(Client.city.ilike(f"%{city}%"))
    if date_from:
        try:
            q = q.filter(Order.created_at >= datetime.fromisoformat(date_from))
        except ValueError:
            pass
    if date_to:
        try:
            q = q.filter(Order.created_at <= datetime.fromisoformat(date_to))
        except ValueError:
            pass

    return success(paginate(q))


# ── POST / ───────────────────────────────────────────────────────────────────
@bp.post("/")
@jwt_required()
@role_required(*_WRITE_ROLES)
def create_order():
    body      = request.get_json(silent=True) or {}
    client_id = body.get("client_id", "").strip()
    items     = body.get("items", [])

    if not client_id:
        return error("client_id é obrigatório.")
    if not items:
        return error("O pedido deve conter ao menos um item.")

    user_id = get_jwt_identity()
    seller  = User.query.get(user_id)

    order = Order(
        order_number = _next_order_number(),
        client_id    = client_id,
        seller_id    = user_id,
        notes        = body.get("notes"),
        status       = "pedido_gerado",
    )
    db.session.add(order)

    for item in items:
        product_id = item.get("product_id")
        quantity   = item.get("quantity", 0)
        if not product_id or quantity <= 0:
            continue
        db.session.add(OrderItem(
            order      = order,
            product_id = product_id,
            quantity   = quantity,
        ))

    db.session.flush()
    log_create("order", order.id, {"order_number": order.order_number, "client_id": client_id}, user_id)
    db.session.commit()
    return created(order.to_dict(include_items=True))


# ── POST /import ──────────────────────────────────────────────────────────────
@bp.post("/import")
@jwt_required()
@role_required(*_WRITE_ROLES)
def import_order():
    """
    Importa pedido de fonte externa.
    Aceita o mesmo payload de POST /, mas permite fornecer um order_number externo.
    """
    body         = request.get_json(silent=True) or {}
    client_id    = body.get("client_id", "").strip()
    order_number = body.get("order_number", "").strip() or _next_order_number()
    items        = body.get("items", [])

    if not client_id:
        return error("client_id é obrigatório.")
    if not items:
        return error("O pedido deve conter ao menos um item.")

    if Order.query.filter_by(order_number=order_number).first():
        return conflict(f"Pedido '{order_number}' já existe.")

    user_id = get_jwt_identity()
    order = Order(
        order_number = order_number,
        client_id    = client_id,
        seller_id    = user_id,
        notes        = body.get("notes"),
        status       = "pedido_gerado",
    )
    db.session.add(order)

    for item in items:
        product_id = item.get("product_id")
        quantity   = item.get("quantity", 0)
        if not product_id or quantity <= 0:
            continue
        db.session.add(OrderItem(order=order, product_id=product_id, quantity=quantity))

    log_create("order", order.id, {"order_number": order_number, "source": "import"}, user_id)
    db.session.commit()
    return created(order.to_dict(include_items=True))


# ── GET /<id> ─────────────────────────────────────────────────────────────────
@bp.get("/<string:order_id>")
@jwt_required()
@role_required(*_READ_ROLES)
def get_order(order_id):
    order = Order.query.get(order_id)
    if not order:
        return not_found("Pedido")
    return success(order.to_dict(include_items=True))


# ── PATCH /<id> ───────────────────────────────────────────────────────────────
@bp.patch("/<string:order_id>")
@jwt_required()
@role_required(*_WRITE_ROLES)
def update_order(order_id):
    order = Order.query.get(order_id)
    if not order:
        return not_found("Pedido")
    if order.status != "pedido_gerado":
        return unprocessable("Apenas pedidos com status 'pedido_gerado' podem ser editados.")

    body = request.get_json(silent=True) or {}
    if "client_id" in body:
        order.client_id = body["client_id"]
    if "notes" in body:
        order.notes = body["notes"]

    db.session.commit()
    return success(order.to_dict(include_items=True))


# ── PATCH /<id>/status ────────────────────────────────────────────────────────
@bp.patch("/<string:order_id>/status")
@jwt_required()
@role_required("vendedor", "faturamento", "operador", "adm")
def change_status(order_id):
    """
    Máquina de estados central.
    Regras de negócio por transição:
      → separado:  exige separator_id + total_boxes
      → cancelado: qualquer role com permissão
    """
    order = Order.query.get(order_id)
    if not order:
        return not_found("Pedido")

    body       = request.get_json(silent=True) or {}
    new_status = body.get("status", "").strip()

    if not new_status:
        return error("Campo 'status' é obrigatório.")

    allowed = STATUS_TRANSITIONS.get(order.status, [])
    if new_status not in allowed:
        return unprocessable(
            f"Transição '{order.status}' → '{new_status}' não permitida.",
            details={"allowed_transitions": allowed},
        )

    # ── Regra obrigatória: separado exige separator_id + total_boxes ──────────
    if new_status == "separado":
        separator_id = body.get("separator_id") or order.separator_id
        total_boxes  = body.get("total_boxes")  or order.total_boxes

        if not separator_id:
            return unprocessable("'separator_id' é obrigatório para concluir a separação.")
        if not total_boxes or int(total_boxes) < 1:
            return unprocessable("'total_boxes' deve ser >= 1 para concluir a separação.")

        order.separator_id = separator_id
        order.total_boxes  = int(total_boxes)

    old_status   = order.status
    order.status = new_status
    user_id      = get_jwt_identity()

    log_status_change(
        entity_type = "order",
        entity_id   = order.id,
        old_status  = old_status,
        new_status  = new_status,
        user_id     = user_id,
        extra       = {
            "separator_id": order.separator_id,
            "total_boxes":  order.total_boxes,
        },
    )
    db.session.commit()
    return success(order.to_dict())


# ── DELETE /<id> ──────────────────────────────────────────────────────────────
@bp.delete("/<string:order_id>")
@jwt_required()
@role_required("vendedor", "faturamento", "adm")
def cancel_order(order_id):
    order = Order.query.get(order_id)
    if not order:
        return not_found("Pedido")
    if order.status in ("entregue", "cancelado"):
        return unprocessable(f"Pedido com status '{order.status}' não pode ser cancelado.")

    old_status   = order.status
    order.status = "cancelado"
    user_id      = get_jwt_identity()

    log_status_change("order", order.id, old_status, "cancelado", user_id)
    db.session.commit()
    return success(message="Pedido cancelado.")
