"""
Blueprint: Faturamento
Prefixo: /api/billing
Roles:    faturamento, adm

Endpoints:
  GET  /                           — Lista pedidos prontos para faturamento (separado)
  POST /<order_id>/start-separation — Muda status para em_separacao + imprime
  POST /<order_id>/complete-separation — Registra separador + caixas → separado
  POST /<order_id>/invoice          — Anexa NF-e (PDF+XML) e boleto ao pedido
  GET  /<order_id>/invoice          — Retorna dados da NF-e do pedido
  POST /presign                     — Gera presigned URL para upload (NF-e PDF/XML ou boleto)
"""

from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.extensions import db
from app.models.order import Order, STATUS_TRANSITIONS
from app.models.invoice import Invoice
from app.utils.decorators import role_required
from app.utils.pagination import paginate
from app.utils.responses import success, created, error, not_found, unprocessable
from app.services.audit import log_status_change, log_upload, log_action
from app.services.storage import generate_presigned_upload, StorageFolder

bp = Blueprint("billing", __name__)


# ── GET / ─────────────────────────────────────────────────────────────────────
@bp.get("/")
@jwt_required()
@role_required("faturamento", "adm")
def list_billing():
    """
    Lista pedidos relevantes para o faturamento.
    Por padrão retorna pedidos com status em_separacao ou separado.
    Filtro opcional: ?status=separado
    """
    status = request.args.get("status")
    if status:
        q = Order.query.filter_by(status=status)
    else:
        q = Order.query.filter(Order.status.in_(["pedido_gerado", "em_separacao", "separado"]))

    q = q.order_by(Order.created_at.desc())
    return success(paginate(q))


# ── POST /<order_id>/start-separation ────────────────────────────────────────
@bp.post("/<string:order_id>/start-separation")
@jwt_required()
@role_required("faturamento", "adm")
def start_separation(order_id):
    """
    Libera o pedido para separação física no armazém.
    Muda status pedido_gerado → em_separacao.
    """
    order = Order.query.get(order_id)
    if not order:
        return not_found("Pedido")
    if order.status != "pedido_gerado":
        return unprocessable(
            f"Apenas pedidos com status 'pedido_gerado' podem ser liberados para separação. "
            f"Status atual: '{order.status}'."
        )

    old_status   = order.status
    order.status = "em_separacao"
    user_id      = get_jwt_identity()

    log_status_change("order", order.id, old_status, "em_separacao", user_id)
    db.session.commit()
    return success(order.to_dict(include_items=True), message="Pedido liberado para separação.")


# ── POST /<order_id>/complete-separation ─────────────────────────────────────
@bp.post("/<string:order_id>/complete-separation")
@jwt_required()
@role_required("faturamento", "operador", "adm")
def complete_separation(order_id):
    """
    Registra a conclusão da separação física.
    Regra obrigatória: separator_id + total_boxes são requeridos.
    Muda status em_separacao → separado.
    """
    order = Order.query.get(order_id)
    if not order:
        return not_found("Pedido")
    if order.status not in ("em_separacao", "pedido_com_falta"):
        return unprocessable(
            f"Pedido precisa estar 'em_separacao' ou 'pedido_com_falta'. "
            f"Status atual: '{order.status}'."
        )

    body         = request.get_json(silent=True) or {}
    separator_id = body.get("separator_id", "").strip()
    total_boxes  = body.get("total_boxes")

    if not separator_id:
        return unprocessable("'separator_id' é obrigatório.")
    if not total_boxes or int(total_boxes) < 1:
        return unprocessable("'total_boxes' deve ser >= 1.")

    # Valida separador
    from app.models.master import Separator
    separator = Separator.query.filter_by(id=separator_id, active=True).first()
    if not separator:
        return not_found("Separador")

    old_status        = order.status
    order.status      = "separado"
    order.separator_id = separator_id
    order.total_boxes  = int(total_boxes)
    user_id            = get_jwt_identity()

    # ── Baixa de estoque ──────────────────────────────────────────────────────
    from app.models.product import Product, StockMovement
    stock_movements = []
    for item in order.items:
        if not item.product_id:
            continue
        product = Product.query.get(item.product_id)
        if not product:
            continue
        qty = float(item.quantity)
        product.stock_qty = float(product.stock_qty) - qty
        movement = StockMovement(
            product_id     = product.id,
            movement_type  = "out",
            quantity       = qty,
            reference_type = "order",
            reference_id   = order.id,
            created_by     = user_id,
        )
        db.session.add(movement)
        stock_movements.append({"product_id": product.id, "qty": qty})

    log_status_change(
        entity_type = "order",
        entity_id   = order.id,
        old_status  = old_status,
        new_status  = "separado",
        user_id     = user_id,
        extra       = {
            "separator_id":   separator_id,
            "total_boxes":    total_boxes,
            "stock_movements": stock_movements,
        },
    )
    db.session.commit()
    return success(order.to_dict(), message="Separação concluída e estoque atualizado.")


# ── POST /<order_id>/flag-shortage ───────────────────────────────────────────
@bp.post("/<string:order_id>/flag-shortage")
@jwt_required()
@role_required("faturamento", "operador", "adm")
def flag_shortage(order_id):
    """Sinaliza pedido com falta de estoque durante a separação."""
    order = Order.query.get(order_id)
    if not order:
        return not_found("Pedido")
    if order.status != "em_separacao":
        return unprocessable("O pedido precisa estar 'em_separacao' para sinalizar falta.")

    body    = request.get_json(silent=True) or {}
    notes   = body.get("notes", "")
    user_id = get_jwt_identity()

    old_status   = order.status
    order.status = "pedido_com_falta"
    if notes:
        order.notes = notes

    log_status_change("order", order.id, old_status, "pedido_com_falta", user_id,
                      extra={"notes": notes})
    db.session.commit()
    return success(order.to_dict(), message="Pedido sinalizado com falta.")


# ── POST /<order_id>/invoice ──────────────────────────────────────────────────
@bp.post("/<string:order_id>/invoice")
@jwt_required()
@role_required("faturamento", "adm")
def attach_invoice(order_id):
    """
    Vincula a Nota Fiscal ao pedido separado.
    Body:
    {
      "nfe_number":  "123456",
      "nfe_pdf_key": "invoices/pdf/uuid.pdf",
      "nfe_xml_key": "invoices/xml/uuid.xml",
      "boleto_key":  "boletos/uuid.pdf"   ← opcional
    }
    """
    order = Order.query.get(order_id)
    if not order:
        return not_found("Pedido")
    if order.status != "separado":
        return unprocessable("A NF-e só pode ser emitida após o pedido estar 'separado'.")

    body        = request.get_json(silent=True) or {}
    nfe_number  = body.get("nfe_number", "").strip()
    nfe_pdf_key = body.get("nfe_pdf_key", "").strip()
    nfe_xml_key = body.get("nfe_xml_key", "").strip()
    boleto_key  = body.get("boleto_key", "").strip()

    if not nfe_pdf_key or not nfe_xml_key:
        return error("Campos obrigatórios: nfe_pdf_key, nfe_xml_key.")

    user_id = get_jwt_identity()

    if order.invoice:
        # Atualiza NF-e existente
        inv = order.invoice
        inv.nfe_number  = nfe_number or inv.nfe_number
        inv.nfe_pdf_url = nfe_pdf_key
        inv.nfe_xml_url = nfe_xml_key
        if boleto_key:
            inv.boleto_url = boleto_key
    else:
        inv = Invoice(
            order_id    = order.id,
            nfe_number  = nfe_number,
            nfe_pdf_url = nfe_pdf_key,
            nfe_xml_url = nfe_xml_key,
            boleto_url  = boleto_key or None,
            issued_by   = user_id,
        )
        db.session.add(inv)

    log_action(
        entity_type = "order",
        entity_id   = order.id,
        action      = "invoice_attached",
        user_id     = user_id,
        new_value   = {"nfe_number": nfe_number, "nfe_pdf_key": nfe_pdf_key},
    )
    db.session.commit()
    return created(inv.to_dict(), message="Nota Fiscal vinculada ao pedido.")


# ── GET /<order_id>/invoice ───────────────────────────────────────────────────
@bp.get("/<string:order_id>/invoice")
@jwt_required()
@role_required("faturamento", "adm", "vendedor", "comprador", "operador")
def get_invoice(order_id):
    order = Order.query.get(order_id)
    if not order:
        return not_found("Pedido")

    # Busca invoice diretamente para evitar lazy loading
    from app.models.invoice import Invoice
    inv = Invoice.query.filter_by(order_id=order_id).first()
    if not inv:
        return not_found("Nota Fiscal")

    # Gera presigned URLs para download
    from app.services.storage import generate_presigned_download
    data = inv.to_dict()
    if inv.nfe_pdf_url:
        data["nfe_pdf_download"] = generate_presigned_download(inv.nfe_pdf_url)
    if inv.nfe_xml_url:
        data["nfe_xml_download"] = generate_presigned_download(inv.nfe_xml_url)
    if inv.boleto_url:
        data["boleto_download"] = generate_presigned_download(inv.boleto_url)

    return success(data)


# ── POST /presign ─────────────────────────────────────────────────────────────
@bp.post("/presign")
@jwt_required()
@role_required("faturamento", "adm")
def presign_upload():
    """
    Gera presigned URL para upload de NF-e (PDF/XML) ou boleto.
    Body: { "file_type": "nfe_pdf" | "nfe_xml" | "boleto", "filename": "nfe.pdf" }
    """
    body      = request.get_json(silent=True) or {}
    file_type = body.get("file_type", "nfe_pdf")
    filename  = body.get("filename", "file")

    folder_map = {
        "nfe_pdf": (StorageFolder.INVOICES_PDF, "application/pdf"),
        "nfe_xml": (StorageFolder.INVOICES_XML, "application/xml"),
        "boleto":  (StorageFolder.BOLETOS,       "application/pdf"),
    }
    folder, content_type = folder_map.get(file_type, (StorageFolder.INVOICES_PDF, "application/pdf"))
    result = generate_presigned_upload(folder, filename, content_type)
    return success(result)
