"""
Blueprint: Ordens de Compra
Prefixo: /api/purchase-orders
Roles:    comprador, adm

Endpoints:
  GET    /                     — Lista todas as OCs (filtros: order_number, carrier_id)
  POST   /                     — Cria OC manual
  GET    /<id>                 — Detalhe com itens
  PATCH  /<id>                 — Atualiza OC (antes do recebimento)
  DELETE /<id>                 — Remove OC (apenas não recebidas)
  POST   /presign              — Gera presigned URL para upload de PDF no R2
  PATCH  /<id>/attach-file     — Vincula file_key ao registro após upload
"""

from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.extensions import db
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.master import Carrier
from app.utils.decorators import role_required
from app.utils.pagination import paginate
from app.utils.responses import success, created, error, not_found, conflict
from app.services.audit import log_create, log_action, log_upload
from app.services.storage import generate_presigned_upload, StorageFolder

bp = Blueprint("purchase_orders", __name__)


# ── GET / ─────────────────────────────────────────────────────────────────────
@bp.get("/")
@jwt_required()
@role_required("comprador", "adm")
def list_purchase_orders():
    q = PurchaseOrder.query.order_by(PurchaseOrder.created_at.desc())

    order_number = request.args.get("order_number")
    carrier_id   = request.args.get("carrier_id")
    received     = request.args.get("received")

    if order_number:
        q = q.filter(PurchaseOrder.order_number.ilike(f"%{order_number}%"))
    if carrier_id:
        q = q.filter_by(carrier_id=carrier_id)
    if received is not None:
        q = q.filter_by(received=received.lower() == "true")

    return success(paginate(q))


# ── POST / ───────────────────────────────────────────────────────────────────
@bp.post("/")
@jwt_required()
@role_required("comprador", "adm")
def create_purchase_order():
    body         = request.get_json(silent=True) or {}
    order_number = body.get("order_number", "").strip()
    supplier     = body.get("supplier_name", "").strip()

    if not order_number or not supplier:
        return error("Campos obrigatórios: order_number, supplier_name.")

    if PurchaseOrder.query.filter_by(order_number=order_number).first():
        return conflict(f"Ordem de compra '{order_number}' já cadastrada.")

    user_id = get_jwt_identity()
    po = PurchaseOrder(
        order_number  = order_number,
        supplier_name = supplier,
        carrier_id    = body.get("carrier_id") or None,
        notes         = body.get("notes") or None,
        created_by    = user_id,
    )
    db.session.add(po)

    for item in body.get("items", []):
        db.session.add(PurchaseOrderItem(
            purchase_order = po,
            product_id     = item.get("product_id"),
            product_name   = item.get("product_name", "").strip(),
            quantity       = item.get("quantity", 0),
            unit           = item.get("unit", "UN"),
        ))

    db.session.flush()
    log_create("purchase_order", po.id, {
        "order_number":  po.order_number,
        "supplier_name": po.supplier_name,
        "carrier_id":    po.carrier_id,
        "notes":         po.notes,
    }, user_id)
    db.session.commit()
    return created(po.to_dict(include_items=True))


# ── GET /<id> ─────────────────────────────────────────────────────────────────
@bp.get("/<string:po_id>")
@jwt_required()
@role_required("comprador", "adm")
def get_purchase_order(po_id):
    po = PurchaseOrder.query.get(po_id)
    if not po:
        return not_found("Ordem de compra")
    return success(po.to_dict(include_items=True))


# ── PATCH /<id> ───────────────────────────────────────────────────────────────
@bp.patch("/<string:po_id>")
@jwt_required()
@role_required("comprador", "adm")
def update_purchase_order(po_id):
    po = PurchaseOrder.query.get(po_id)
    if not po:
        return not_found("Ordem de compra")
    if po.received:
        return error("Não é possível editar uma OC já recebida.", 422)

    body = request.get_json(silent=True) or {}
    if "supplier_name" in body:
        po.supplier_name = body["supplier_name"].strip()
    if "carrier_id" in body:
        po.carrier_id = body["carrier_id"]
    if "notes" in body:
        po.notes = body["notes"]

    db.session.commit()
    return success(po.to_dict(include_items=True))


# ── DELETE /<id> ──────────────────────────────────────────────────────────────
@bp.delete("/<string:po_id>")
@jwt_required()
@role_required("comprador", "adm")
def delete_purchase_order(po_id):
    po = PurchaseOrder.query.get(po_id)
    if not po:
        return not_found("Ordem de compra")
    if po.received:
        return error("Não é possível excluir uma OC já recebida.", 422)

    db.session.delete(po)
    db.session.commit()
    return success(message="Ordem de compra removida.")


# ── POST /presign ─────────────────────────────────────────────────────────────
@bp.post("/presign")
@jwt_required()
@role_required("comprador", "adm")
def presign_upload():
    body         = request.get_json(silent=True) or {}
    filename     = body.get("filename", "ordem.pdf")
    content_type = body.get("content_type", "application/pdf")

    result = generate_presigned_upload(StorageFolder.PURCHASE_ORDERS, filename, content_type)
    return success(result)


# ── PATCH /<id>/attach-file ───────────────────────────────────────────────────
@bp.patch("/<string:po_id>/attach-file")
@jwt_required()
@role_required("comprador", "adm")
def attach_file(po_id):
    po = PurchaseOrder.query.get(po_id)
    if not po:
        return not_found("Ordem de compra")

    body     = request.get_json(silent=True) or {}
    file_key = body.get("file_key", "").strip()
    if not file_key:
        return error("file_key é obrigatório.")

    po.file_url = file_key
    log_upload("purchase_order", po.id, file_key, "pdf", get_jwt_identity())
    db.session.commit()
    return success(po.to_dict())
