"""
Blueprint: Expedição e Roteirização
Prefixo: /api/routes
Roles:    faturamento, adm

Endpoints:
  GET    /           — Lista roteiros (filtros: status, carrier_id)
  POST   /           — Cria novo roteiro de entrega
  GET    /<id>       — Detalhe do roteiro com pedidos
  PATCH  /<id>/cancel — Cancela roteiro
  GET    /<id>/export — Exporta dados do roteiro (JSON para integração)
  GET    /<id>/manifest — Dados para impressão do romaneio (@media print)
"""

from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.extensions import db
from app.models.route import DeliveryRoute, RouteOrder
from app.models.order import Order
from app.utils.decorators import role_required
from app.utils.pagination import paginate
from app.utils.responses import success, created, error, not_found, unprocessable, conflict
from app.services.audit import log_create, log_status_change
from datetime import datetime

bp = Blueprint("expedition", __name__)


def _next_route_number() -> str:
    today  = datetime.utcnow().strftime("%Y%m%d")
    prefix = f"ROT-{today}-"
    last   = (
        DeliveryRoute.query
        .filter(DeliveryRoute.route_number.like(f"{prefix}%"))
        .order_by(DeliveryRoute.route_number.desc())
        .first()
    )
    seq = 1
    if last:
        try:
            seq = int(last.route_number.split("-")[-1]) + 1
        except ValueError:
            seq = 1
    return f"{prefix}{seq:04d}"


# ── GET / ─────────────────────────────────────────────────────────────────────
@bp.get("/")
@jwt_required()
@role_required("faturamento", "adm")
def list_routes():
    q = DeliveryRoute.query.order_by(DeliveryRoute.created_at.desc())

    status     = request.args.get("status")
    carrier_id = request.args.get("carrier_id")

    if status:
        q = q.filter_by(status=status)
    if carrier_id:
        q = q.filter_by(carrier_id=carrier_id)

    return success(paginate(q))


# ── POST / ───────────────────────────────────────────────────────────────────
@bp.post("/")
@jwt_required()
@role_required("faturamento", "adm")
def create_route():
    """
    Cria um roteiro agrupando um ou mais pedidos faturados (status=separado com invoice).
    Body:
    {
      "carrier_id":  "...",
      "driver_id":   "...",
      "vehicle_id":  "...",
      "order_ids":   ["...", "..."],
      "notes":       "..."
    }
    """
    body       = request.get_json(silent=True) or {}
    carrier_id = body.get("carrier_id", "").strip()
    driver_id  = body.get("driver_id",  "").strip()
    vehicle_id = body.get("vehicle_id", "").strip()
    order_ids  = body.get("order_ids",  [])

    if not all([carrier_id, driver_id, vehicle_id]):
        return error("Campos obrigatórios: carrier_id, driver_id, vehicle_id.")
    if not order_ids:
        return error("Inclua ao menos um pedido (order_ids).")

    # Valida pedidos
    orders = Order.query.filter(Order.id.in_(order_ids)).all()
    if len(orders) != len(order_ids):
        return not_found("Um ou mais pedidos")

    invalid = [o.order_number for o in orders if o.status != "separado"]
    if invalid:
        return unprocessable(
            "Todos os pedidos devem estar com status 'separado'.",
            details={"invalid_orders": invalid},
        )

    no_invoice = [o.order_number for o in orders if not o.invoice]
    if no_invoice:
        return unprocessable(
            "Todos os pedidos devem ter Nota Fiscal vinculada.",
            details={"missing_invoice": no_invoice},
        )

    # Verifica se algum pedido já está em outro roteiro ativo
    already_routed = (
        db.session.query(RouteOrder)
        .join(DeliveryRoute)
        .filter(
            RouteOrder.order_id.in_(order_ids),
            DeliveryRoute.status == "ativo",
        )
        .all()
    )
    if already_routed:
        ids = [ro.order_id for ro in already_routed]
        return conflict(f"Pedido(s) já vinculado(s) a roteiro ativo: {ids}")

    user_id = get_jwt_identity()
    route = DeliveryRoute(
        route_number = _next_route_number(),
        carrier_id   = carrier_id,
        driver_id    = driver_id,
        vehicle_id   = vehicle_id,
        notes        = body.get("notes"),
        created_by   = user_id,
    )
    db.session.add(route)

    for order in orders:
        db.session.add(RouteOrder(route=route, order=order))
        old_status   = order.status
        order.status = "em_rota"
        log_status_change("order", order.id, old_status, "em_rota", user_id,
                          extra={"route_id": route.id})

    db.session.flush()
    log_create("route", route.id, {"route_number": route.route_number, "order_ids": order_ids}, user_id)
    db.session.commit()
    return created(route.to_dict(include_orders=True), message="Roteiro criado.")


# ── GET /<id> ─────────────────────────────────────────────────────────────────
@bp.get("/<string:route_id>")
@jwt_required()
@role_required("faturamento", "adm")
def get_route(route_id):
    route = DeliveryRoute.query.get(route_id)
    if not route:
        return not_found("Roteiro")
    return success(route.to_dict(include_orders=True))


# ── PATCH /<id>/cancel ────────────────────────────────────────────────────────
@bp.patch("/<string:route_id>/cancel")
@jwt_required()
@role_required("faturamento", "adm")
def cancel_route(route_id):
    route = DeliveryRoute.query.get(route_id)
    if not route:
        return not_found("Roteiro")
    if route.status == "cancelado":
        return unprocessable("Roteiro já cancelado.")

    user_id      = get_jwt_identity()
    route.status = "cancelado"

    # Reverte pedidos de em_rota → separado
    for ro in route.route_orders:
        order = ro.order
        if order.status == "em_rota":
            old = order.status
            order.status = "separado"
            log_status_change("order", order.id, old, "separado", user_id,
                              extra={"reason": "route_cancelled", "route_id": route.id})

    log_status_change("route", route.id, "ativo", "cancelado", user_id)
    db.session.commit()
    return success(message="Roteiro cancelado e pedidos revertidos para 'separado'.")


# ── GET /<id>/manifest ────────────────────────────────────────────────────────
@bp.get("/<string:route_id>/manifest")
@jwt_required()
@role_required("faturamento", "adm")
def get_manifest(route_id):
    """
    Retorna os dados estruturados para impressão do romaneio (@media print no frontend).
    """
    route = DeliveryRoute.query.get(route_id)
    if not route:
        return not_found("Roteiro")

    orders_data = []
    total_boxes = 0
    for ro in route.route_orders:
        o = ro.order
        orders_data.append({
            "order_number": o.order_number,
            "client":       o.client.company_name if o.client else None,
            "city":         o.client.city if o.client else None,
            "state":        o.client.state if o.client else None,
            "nfe_number":   o.invoice.nfe_number if o.invoice else None,
            "total_boxes":  o.total_boxes or 0,
            "items":        [i.to_dict() for i in o.items],
        })
        total_boxes += o.total_boxes or 0

    return success({
        "route_number": route.route_number,
        "carrier":      route.carrier.name if route.carrier else None,
        "driver":       route.driver.name  if route.driver  else None,
        "plate":        route.vehicle.plate if route.vehicle else None,
        "created_at":   route.created_at.isoformat(),
        "total_orders": len(orders_data),
        "total_boxes":  total_boxes,
        "orders":       orders_data,
    })


# ── GET /<id>/export ──────────────────────────────────────────────────────────
@bp.get("/<string:route_id>/export")
@jwt_required()
@role_required("faturamento", "adm")
def export_route(route_id):
    """
    Exporta dados do roteiro para integração com sistema externo de rastreamento.
    Retorna JSON padronizado com todas as informações do roteiro e pedidos.
    """
    route = DeliveryRoute.query.get(route_id)
    if not route:
        return not_found("Roteiro")

    export_data = {
        "route_number": route.route_number,
        "status":       route.status,
        "carrier": {
            "id":   route.carrier.id   if route.carrier else None,
            "name": route.carrier.name if route.carrier else None,
        },
        "driver": {
            "id":   route.driver.id   if route.driver else None,
            "name": route.driver.name if route.driver else None,
        },
        "vehicle": {
            "id":    route.vehicle.id    if route.vehicle else None,
            "plate": route.vehicle.plate if route.vehicle else None,
        },
        "created_at": route.created_at.isoformat(),
        "orders": [ro.to_dict() for ro in route.route_orders],
    }
    return success(export_data)


# ── PATCH /<id>/deliver ───────────────────────────────────────────────────────
@bp.patch("/<string:route_id>/deliver")
@jwt_required()
@role_required("faturamento", "adm")
def mark_delivered(route_id):
    """Marca todos os pedidos do roteiro como entregues."""
    route = DeliveryRoute.query.get(route_id)
    if not route:
        return not_found("Roteiro")
    if route.status != "ativo":
        return unprocessable("Apenas roteiros ativos podem ser concluídos.")

    user_id = get_jwt_identity()
    for ro in route.route_orders:
        order = ro.order
        if order.status == "em_rota":
            old          = order.status
            order.status = "entregue"
            log_status_change("order", order.id, old, "entregue", user_id,
                              extra={"route_id": route.id})

    db.session.commit()
    return success(message="Todos os pedidos do roteiro marcados como entregues.")
