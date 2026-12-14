"""
Blueprint: Cadastros Auxiliares
Prefixo: /api  (rotas individuais por recurso)
Roles:    clientes → vendedor, adm
          transportadoras/motoristas/veículos/separadores → adm only

Endpoints:
  Clientes:
    GET    /clients
    POST   /clients
    GET    /clients/<id>
    PATCH  /clients/<id>
    DELETE /clients/<id>

  Transportadoras:
    GET    /carriers
    POST   /carriers
    PATCH  /carriers/<id>
    DELETE /carriers/<id>

  Motoristas:
    GET    /drivers
    POST   /drivers
    PATCH  /drivers/<id>
    DELETE /drivers/<id>

  Veículos:
    GET    /vehicles
    POST   /vehicles
    PATCH  /vehicles/<id>
    DELETE /vehicles/<id>

  Separadores:
    GET    /separators
    POST   /separators
    PATCH  /separators/<id>
    DELETE /separators/<id>

  Storage:
    POST   /storage/presign          — Presigned URL genérica (qualquer role autenticada)
    GET    /storage/download/<path>  — Gera URL de download
"""

from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.extensions import db
from app.models.master import Client, Carrier, Driver, Vehicle, Separator
from app.utils.decorators import role_required
from app.utils.pagination import paginate, simple_list
from app.utils.responses import success, created, error, not_found, conflict
from app.services.audit import log_create
from app.services.storage import generate_presigned_upload, generate_presigned_download

bp = Blueprint("master_data", __name__)


# ═══════════════════════════════════════════════════════════════════════════════
# CLIENTES
# ═══════════════════════════════════════════════════════════════════════════════

@bp.get("/clients")
@jwt_required()
@role_required("vendedor", "faturamento", "adm")
def list_clients():
    q = Client.query.order_by(Client.company_name)
    search = request.args.get("search")
    if search:
        q = q.filter(
            Client.company_name.ilike(f"%{search}%") |
            Client.cnpj.ilike(f"%{search}%") |
            Client.city.ilike(f"%{search}%")
        )
    return success(paginate(q))


@bp.post("/clients")
@jwt_required()
@role_required("vendedor", "adm")
def create_client():
    body         = request.get_json(silent=True) or {}
    company_name = body.get("company_name", "").strip()
    cnpj         = body.get("cnpj", "").strip()

    if not company_name or not cnpj:
        return error("Campos obrigatórios: company_name, cnpj.")
    if Client.query.filter_by(cnpj=cnpj).first():
        return conflict(f"CNPJ '{cnpj}' já cadastrado.")

    client = Client(
        company_name = company_name,
        trade_name   = body.get("trade_name"),
        cnpj         = cnpj,
        ie           = body.get("ie"),
        address      = body.get("address"),
        city         = body.get("city"),
        state        = body.get("state"),
        zip_code     = body.get("zip_code"),
        phone        = body.get("phone"),
        email        = body.get("email"),
    )
    db.session.add(client)
    db.session.flush()
    log_create("client", client.id, {
        "company_name": client.company_name,
        "cnpj":         client.cnpj,
    }, get_jwt_identity())
    db.session.commit()
    return created(client.to_dict())


@bp.get("/clients/<string:client_id>")
@jwt_required()
@role_required("vendedor", "faturamento", "adm")
def get_client(client_id):
    client = Client.query.get(client_id)
    if not client:
        return not_found("Cliente")
    return success(client.to_dict())


@bp.patch("/clients/<string:client_id>")
@jwt_required()
@role_required("vendedor", "adm")
def update_client(client_id):
    client = Client.query.get(client_id)
    if not client:
        return not_found("Cliente")

    body = request.get_json(silent=True) or {}
    fields = ["company_name", "trade_name", "ie", "address", "city", "state", "zip_code", "phone", "email", "active"]
    for field in fields:
        if field in body:
            setattr(client, field, body[field])

    db.session.commit()
    return success(client.to_dict())


@bp.delete("/clients/<string:client_id>")
@jwt_required()
@role_required("adm")
def delete_client(client_id):
    client = Client.query.get(client_id)
    if not client:
        return not_found("Cliente")
    client.active = False
    db.session.commit()
    return success(message="Cliente desativado.")


# ═══════════════════════════════════════════════════════════════════════════════
# TRANSPORTADORAS
# ═══════════════════════════════════════════════════════════════════════════════

@bp.get("/carriers")
@jwt_required()
@role_required("comprador", "faturamento", "adm")
def list_carriers():
    carriers = Carrier.query.filter_by(active=True).order_by(Carrier.name).all()
    return success(simple_list(carriers))


@bp.post("/carriers")
@jwt_required()
@role_required("adm")
def create_carrier():
    body = request.get_json(silent=True) or {}
    name = body.get("name", "").strip()
    if not name:
        return error("Campo obrigatório: name.")

    carrier = Carrier(
        name  = name,
        cnpj  = body.get("cnpj"),
        phone = body.get("phone"),
        email = body.get("email"),
    )
    db.session.add(carrier)
    db.session.commit()
    return created(carrier.to_dict())


@bp.patch("/carriers/<string:carrier_id>")
@jwt_required()
@role_required("adm")
def update_carrier(carrier_id):
    carrier = Carrier.query.get(carrier_id)
    if not carrier:
        return not_found("Transportadora")

    body = request.get_json(silent=True) or {}
    for field in ["name", "cnpj", "phone", "email", "active"]:
        if field in body:
            setattr(carrier, field, body[field])

    db.session.commit()
    return success(carrier.to_dict())


@bp.delete("/carriers/<string:carrier_id>")
@jwt_required()
@role_required("adm")
def delete_carrier(carrier_id):
    carrier = Carrier.query.get(carrier_id)
    if not carrier:
        return not_found("Transportadora")
    carrier.active = False
    db.session.commit()
    return success(message="Transportadora desativada.")


# ═══════════════════════════════════════════════════════════════════════════════
# MOTORISTAS
# ═══════════════════════════════════════════════════════════════════════════════

@bp.get("/drivers")
@jwt_required()
@role_required("faturamento", "adm")
def list_drivers():
    drivers = Driver.query.filter_by(active=True).order_by(Driver.name).all()
    return success(simple_list(drivers))


@bp.post("/drivers")
@jwt_required()
@role_required("adm")
def create_driver():
    body = request.get_json(silent=True) or {}
    name = body.get("name", "").strip()
    if not name:
        return error("Campo obrigatório: name.")

    driver = Driver(
        name  = name,
        cpf   = body.get("cpf"),
        cnh   = body.get("cnh"),
        phone = body.get("phone"),
    )
    db.session.add(driver)
    db.session.commit()
    return created(driver.to_dict())


@bp.patch("/drivers/<string:driver_id>")
@jwt_required()
@role_required("adm")
def update_driver(driver_id):
    driver = Driver.query.get(driver_id)
    if not driver:
        return not_found("Motorista")

    body = request.get_json(silent=True) or {}
    for field in ["name", "cpf", "cnh", "phone", "active"]:
        if field in body:
            setattr(driver, field, body[field])

    db.session.commit()
    return success(driver.to_dict())


@bp.delete("/drivers/<string:driver_id>")
@jwt_required()
@role_required("adm")
def delete_driver(driver_id):
    driver = Driver.query.get(driver_id)
    if not driver:
        return not_found("Motorista")
    driver.active = False
    db.session.commit()
    return success(message="Motorista desativado.")


# ═══════════════════════════════════════════════════════════════════════════════
# VEÍCULOS
# ═══════════════════════════════════════════════════════════════════════════════

@bp.get("/vehicles")
@jwt_required()
@role_required("faturamento", "adm")
def list_vehicles():
    vehicles = Vehicle.query.filter_by(active=True).order_by(Vehicle.plate).all()
    return success(simple_list(vehicles))


@bp.post("/vehicles")
@jwt_required()
@role_required("adm")
def create_vehicle():
    body  = request.get_json(silent=True) or {}
    plate = body.get("plate", "").strip().upper()
    if not plate:
        return error("Campo obrigatório: plate.")
    if Vehicle.query.filter_by(plate=plate).first():
        return conflict(f"Placa '{plate}' já cadastrada.")

    vehicle = Vehicle(
        plate      = plate,
        model      = body.get("model"),
        carrier_id = body.get("carrier_id") or None,
    )
    db.session.add(vehicle)
    db.session.commit()
    return created(vehicle.to_dict())


@bp.patch("/vehicles/<string:vehicle_id>")
@jwt_required()
@role_required("adm")
def update_vehicle(vehicle_id):
    vehicle = Vehicle.query.get(vehicle_id)
    if not vehicle:
        return not_found("Veículo")

    body = request.get_json(silent=True) or {}
    for field in ["plate", "model", "carrier_id", "active"]:
        if field in body:
            setattr(vehicle, field, body[field])

    db.session.commit()
    return success(vehicle.to_dict())


@bp.delete("/vehicles/<string:vehicle_id>")
@jwt_required()
@role_required("adm")
def delete_vehicle(vehicle_id):
    vehicle = Vehicle.query.get(vehicle_id)
    if not vehicle:
        return not_found("Veículo")
    vehicle.active = False
    db.session.commit()
    return success(message="Veículo desativado.")


# ═══════════════════════════════════════════════════════════════════════════════
# SEPARADORES
# ═══════════════════════════════════════════════════════════════════════════════

@bp.get("/separators")
@jwt_required()
@role_required("faturamento", "operador", "adm")
def list_separators():
    separators = Separator.query.filter_by(active=True).order_by(Separator.name).all()
    return success(simple_list(separators))


@bp.post("/separators")
@jwt_required()
@role_required("adm")
def create_separator():
    body = request.get_json(silent=True) or {}
    name = body.get("name", "").strip()
    if not name:
        return error("Campo obrigatório: name.")

    separator = Separator(name=name, badge=body.get("badge"))
    db.session.add(separator)
    db.session.commit()
    return created(separator.to_dict())


@bp.patch("/separators/<string:separator_id>")
@jwt_required()
@role_required("adm")
def update_separator(separator_id):
    separator = Separator.query.get(separator_id)
    if not separator:
        return not_found("Separador")

    body = request.get_json(silent=True) or {}
    for field in ["name", "badge", "active"]:
        if field in body:
            setattr(separator, field, body[field])

    db.session.commit()
    return success(separator.to_dict())


@bp.delete("/separators/<string:separator_id>")
@jwt_required()
@role_required("adm")
def delete_separator(separator_id):
    separator = Separator.query.get(separator_id)
    if not separator:
        return not_found("Separador")
    separator.active = False
    db.session.commit()
    return success(message="Separador desativado.")


# ═══════════════════════════════════════════════════════════════════════════════
# STORAGE — Presigned URL genérica
# ═══════════════════════════════════════════════════════════════════════════════

@bp.post("/storage/presign")
@jwt_required()
def presign_generic():
    """
    Gera presigned URL de upload para qualquer pasta do R2.
    Body: { "folder": "purchase-orders", "filename": "file.pdf", "content_type": "application/pdf" }
    """
    body         = request.get_json(silent=True) or {}
    folder       = body.get("folder", "misc")
    filename     = body.get("filename", "file")
    content_type = body.get("content_type", "application/octet-stream")

    result = generate_presigned_upload(folder, filename, content_type)
    return success(result)


@bp.get("/storage/download/<path:file_key>")
@jwt_required()
def presign_download(file_key):
    """Gera URL temporária de download para uma chave no R2."""
    url = generate_presigned_download(file_key)
    return success({"download_url": url})
