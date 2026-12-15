"""
Blueprint: Produtos e Estoque
Prefixo: /api/products
Roles:    comprador, vendedor, faturamento, adm (leitura)
          comprador, adm (escrita)

Endpoints:
  GET    /               — Lista produtos com filtros
  POST   /               — Cria produto
  GET    /<id>           — Detalhe do produto
  PATCH  /<id>           — Atualiza produto
  DELETE /<id>           — Desativa produto (soft delete)
  GET    /<id>/movements — Histórico de movimentações de estoque
"""

from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.extensions import db
from app.models.product import Product, StockMovement, StockMovement
from app.utils.decorators import role_required
from app.utils.pagination import paginate
from app.utils.responses import success, created, error, not_found, conflict
from app.services.audit import log_create

bp = Blueprint("products", __name__)

_READ_ROLES  = ("comprador", "vendedor", "faturamento", "adm")
_WRITE_ROLES = ("comprador", "adm")


# ── GET / ─────────────────────────────────────────────────────────────────────
@bp.get("/")
@jwt_required()
@role_required(*_READ_ROLES)
def list_products():
    q = Product.query.order_by(Product.name)

    search = request.args.get("search")
    active = request.args.get("active")

    if search:
        q = q.filter(
            Product.name.ilike(f"%{search}%") |
            Product.code.ilike(f"%{search}%")
        )
    if active is not None:
        q = q.filter_by(active=active.lower() == "true")

    return success(paginate(q))


# ── POST / ───────────────────────────────────────────────────────────────────
@bp.post("/")
@jwt_required()
@role_required(*_WRITE_ROLES)
def create_product():
    body = request.get_json(silent=True) or {}
    code = body.get("code", "").strip()
    name = body.get("name", "").strip()

    if not code or not name:
        return error("Campos obrigatórios: code, name.")

    if Product.query.filter_by(code=code).first():
        return conflict(f"Produto com código '{code}' já cadastrado.")

    user_id = get_jwt_identity()
    product = Product(
        code        = code,
        name        = name,
        description = body.get("description"),
        unit        = body.get("unit", "UN"),
        stock_qty   = body.get("stock_qty", 0),
        min_stock   = body.get("min_stock", 0),
        price       = body.get("price", 0),
        ipi         = body.get("ipi", 0),
        discount    = body.get("discount", 0),
        barcode     = body.get("barcode") or None,
        category    = body.get("category") or None,
    )
    db.session.add(product)
    db.session.flush()  # gera o ID sem commitar
    log_create("product", product.id, {
        "code": product.code,
        "name": product.name,
        "unit": product.unit,
        "stock_qty": float(product.stock_qty),
    }, user_id)
    db.session.commit()
    return created(product.to_dict())


# ── GET /<id> ─────────────────────────────────────────────────────────────────
@bp.get("/<string:product_id>")
@jwt_required()
@role_required(*_READ_ROLES)
def get_product(product_id):
    product = Product.query.get(product_id)
    if not product:
        return not_found("Produto")
    return success(product.to_dict())


# ── PATCH /<id> ───────────────────────────────────────────────────────────────
@bp.patch("/<string:product_id>")
@jwt_required()
@role_required(*_WRITE_ROLES)
def update_product(product_id):
    product = Product.query.get(product_id)
    if not product:
        return not_found("Produto")

    body = request.get_json(silent=True) or {}
    if "name" in body:
        product.name = body["name"].strip()
    if "description" in body:
        product.description = body["description"]
    if "unit" in body:
        product.unit = body["unit"]
    if "active" in body:
        product.active = bool(body["active"])
    if "min_stock" in body:
        product.min_stock = body["min_stock"]
    if "price" in body:
        product.price = body["price"]
    if "ipi" in body:
        product.ipi = body["ipi"]
    if "discount" in body:
        product.discount = body["discount"]
    if "barcode" in body:
        product.barcode = body["barcode"] or None
    if "category" in body:
        product.category = body["category"] or None

    db.session.commit()
    return success(product.to_dict())


# ── DELETE /<id> ──────────────────────────────────────────────────────────────
@bp.delete("/<string:product_id>")
@jwt_required()
@role_required(*_WRITE_ROLES)
def deactivate_product(product_id):
    product = Product.query.get(product_id)
    if not product:
        return not_found("Produto")

    product.active = False
    db.session.commit()
    return success(message="Produto desativado.")


# ── GET /<id>/movements ───────────────────────────────────────────────────────
@bp.get("/<string:product_id>/movements")
@jwt_required()
@role_required(*_READ_ROLES)
def list_movements(product_id):
    product = Product.query.get(product_id)
    if not product:
        return not_found("Produto")

    q = (
        StockMovement.query
        .filter_by(product_id=product_id)
        .order_by(StockMovement.created_at.desc())
    )
    return success(paginate(q))


# ── POST /<id>/adjust-stock ───────────────────────────────────────────────────
@bp.post("/<string:product_id>/adjust-stock")
@jwt_required()
@role_required("adm")
def adjust_stock(product_id):
    """
    Ajuste manual de estoque — exclusivo ADM.
    Registra movimentação e log de auditoria com motivo obrigatório.

    Body:
    {
      "new_qty":  150.0,       — Novo saldo absoluto (opcional se usar adjustment)
      "adjustment": -10.0,     — Valor incremental (opcional se usar new_qty)
      "reason": "Inventário"   — Motivo obrigatório
    }

    Regra: forneça new_qty OU adjustment, não ambos.
    """
    product = Product.query.get(product_id)
    if not product:
        return not_found("Produto")

    body   = request.get_json(silent=True) or {}
    reason = body.get("reason", "").strip()

    if not reason:
        return error("'reason' (motivo) é obrigatório para ajuste de estoque.")

    new_qty    = body.get("new_qty")
    adjustment = body.get("adjustment")

    if new_qty is None and adjustment is None:
        return error("Informe 'new_qty' (saldo absoluto) ou 'adjustment' (valor incremental).")

    if new_qty is not None and adjustment is not None:
        return error("Informe apenas 'new_qty' OU 'adjustment', não ambos.")

    old_qty = float(product.stock_qty)

    if new_qty is not None:
        final_qty = float(new_qty)
    else:
        final_qty = old_qty + float(adjustment)

    if final_qty < 0:
        return error(f"Saldo resultante não pode ser negativo. Atual: {old_qty}, Ajuste: {adjustment}")

    diff = final_qty - old_qty
    movement_type = "in" if diff >= 0 else "out"

    product.stock_qty = final_qty
    user_id = get_jwt_identity()

    # Movimentação de estoque
    movement = StockMovement(
        product_id     = product.id,
        movement_type  = f"adjustment_{movement_type}",
        quantity       = abs(diff),
        reference_type = "manual_adjustment",
        reference_id   = product.id,
        created_by     = user_id,
    )
    db.session.add(movement)

    # Log de auditoria com motivo
    from app.services.audit import log_action
    log_action(
        entity_type = "product",
        entity_id   = product.id,
        action      = "stock_adjustment",
        user_id     = user_id,
        old_value   = {"stock_qty": old_qty, "reason": reason},
        new_value   = {
            "stock_qty":  final_qty,
            "diff":       diff,
            "reason":     reason,
            "adjustment": adjustment,
            "new_qty":    new_qty,
        },
    )

    db.session.commit()

    return success({
        "product":   product.to_dict(),
        "old_qty":   old_qty,
        "new_qty":   final_qty,
        "diff":      diff,
        "reason":    reason,
    }, message=f"Estoque ajustado de {old_qty} para {final_qty}.")
