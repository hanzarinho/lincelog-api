"""
Blueprint: Recebimento
Prefixo: /api/receiving
Roles:    comprador, adm

Endpoints:
  GET  /           — Lista OCs pendentes de recebimento
  GET  /<id>       — Detalhe da OC para conferência
  POST /<id>/confirm — Confirma recebimento e aloca produtos no estoque
"""

from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.extensions import db
from app.models.purchase_order import PurchaseOrder
from app.models.product import Product, StockMovement
from app.utils.decorators import role_required
from app.utils.pagination import paginate
from app.utils.responses import success, error, not_found
from app.services.audit import log_status_change, log_action

bp = Blueprint("receiving", __name__)


# ── GET / ─────────────────────────────────────────────────────────────────────
@bp.get("/")
@jwt_required()
@role_required("comprador", "adm")
def list_pending():
    """Lista OCs ainda não recebidas, com filtro por número ou fornecedor."""
    q = (
        PurchaseOrder.query
        .filter_by(received=False)
        .order_by(PurchaseOrder.created_at.desc())
    )

    search = request.args.get("search")
    if search:
        q = q.filter(
            PurchaseOrder.order_number.ilike(f"%{search}%") |
            PurchaseOrder.supplier_name.ilike(f"%{search}%")
        )

    return success(paginate(q))


# ── GET /<id> ─────────────────────────────────────────────────────────────────
@bp.get("/<string:po_id>")
@jwt_required()
@role_required("comprador", "adm")
def get_for_receiving(po_id):
    po = PurchaseOrder.query.get(po_id)
    if not po:
        return not_found("Ordem de compra")
    return success(po.to_dict(include_items=True))


# ── POST /<id>/confirm ────────────────────────────────────────────────────────
@bp.post("/<string:po_id>/confirm")
@jwt_required()
@role_required("comprador", "adm")
def confirm_receiving(po_id):
    """
    Confirma o recebimento físico da OC.
    - Marca a OC como recebida.
    - Para cada item que tenha product_id, incrementa o saldo em estoque.
    - Registra movimentação de estoque e log de auditoria.

    Body opcional:
    {
      "items": [
        { "purchase_order_item_id": "...", "received_qty": 10.0 }
      ]
    }
    Se `items` não for enviado, usa as quantidades originais da OC.
    """
    po = PurchaseOrder.query.get(po_id)
    if not po:
        return not_found("Ordem de compra")
    if po.received:
        return error("Esta OC já foi recebida.", 422)

    body    = request.get_json(silent=True) or {}
    user_id = get_jwt_identity()

    # Monta dicionário de quantidades recebidas (item_id → qty)
    received_map = {}
    for entry in body.get("items", []):
        item_id = entry.get("purchase_order_item_id")
        qty     = entry.get("received_qty")
        if item_id and qty is not None:
            received_map[item_id] = float(qty)

    movements_created = []
    for item in po.items:
        if not item.product_id:
            continue  # Produto não vinculado ao catálogo — ignora saldo

        qty = received_map.get(item.id, float(item.quantity))
        if qty <= 0:
            continue

        product = Product.query.get(item.product_id)
        if not product:
            continue

        # Incrementa saldo
        product.stock_qty = float(product.stock_qty) + qty

        # Registra movimentação
        movement = StockMovement(
            product_id     = product.id,
            movement_type  = "in",
            quantity       = qty,
            reference_type = "purchase_order",
            reference_id   = po.id,
            created_by     = user_id,
        )
        db.session.add(movement)
        movements_created.append({"product_id": product.id, "qty": qty})

    # Marca OC como recebida
    po.received = True

    log_action(
        entity_type = "purchase_order",
        entity_id   = po.id,
        action      = "received",
        user_id     = user_id,
        old_value   = {"received": False},
        new_value   = {"received": True, "movements": movements_created},
    )

    db.session.commit()
    return success({
        "purchase_order": po.to_dict(),
        "stock_movements": movements_created,
    }, message="Recebimento confirmado e estoque atualizado.")
