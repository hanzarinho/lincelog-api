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
from app.models.product import Product, StockMovement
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
    )
    db.session.add(product)
    db.session.flush()  # gera o ID sem commitar
    log_create("product", product.id, product.to_dict(), user_id)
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
