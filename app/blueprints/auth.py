"""
Blueprint: Autenticação
Prefixo: /api/auth

Endpoints:
  POST /api/auth/login    — Gera access + refresh token
  POST /api/auth/refresh  — Renova access token
  GET  /api/auth/me       — Dados do usuário logado
  POST /api/auth/users    — Cria usuário (adm only)
  GET  /api/auth/users    — Lista usuários (adm only)
  PATCH /api/auth/users/<id> — Atualiza usuário (adm only)
"""

from flask import Blueprint, request
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    get_jwt_identity,
    jwt_required,
)

from app.extensions import db
from app.models.user import User, ROLE_VALUES
from app.utils.decorators import role_required
from app.utils.responses import success, created, error, not_found
from app.services.audit import log_create

bp = Blueprint("auth", __name__)


# ── POST /api/auth/login ──────────────────────────────────────────────────────
@bp.post("/login")
def login():
    body = request.get_json(silent=True) or {}
    email    = body.get("email", "").strip().lower()
    password = body.get("password", "")

    if not email or not password:
        return error("E-mail e senha são obrigatórios.", 400)

    user = User.query.filter_by(email=email, active=True).first()
    if not user or not user.check_password(password):
        return error("Credenciais inválidas.", 401)

    access_token  = create_access_token(identity=user.id)
    refresh_token = create_refresh_token(identity=user.id)

    return success({
        "access_token":  access_token,
        "refresh_token": refresh_token,
        "user":          user.to_dict(),
    })


# ── POST /api/auth/refresh ────────────────────────────────────────────────────
@bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    user_id      = get_jwt_identity()
    access_token = create_access_token(identity=user_id)
    return success({"access_token": access_token})


# ── GET /api/auth/me ──────────────────────────────────────────────────────────
@bp.get("/me")
@jwt_required()
def me():
    user_id = get_jwt_identity()
    user    = User.query.filter_by(id=user_id, active=True).first()
    if not user:
        return not_found("Usuário")
    return success(user.to_dict())


# ── GET /api/auth/users ───────────────────────────────────────────────────────
@bp.get("/users")
@jwt_required()
@role_required("adm")
def list_users():
    users = User.query.order_by(User.name).all()
    return success([u.to_dict() for u in users])


# ── POST /api/auth/users ──────────────────────────────────────────────────────
@bp.post("/users")
@jwt_required()
@role_required("adm")
def create_user():
    body  = request.get_json(silent=True) or {}
    name  = body.get("name", "").strip()
    email = body.get("email", "").strip().lower()
    password = body.get("password", "")
    role  = body.get("role", "")

    if not all([name, email, password, role]):
        return error("Campos obrigatórios: name, email, password, role.")

    if role not in ROLE_VALUES:
        return error(f"Role inválida. Valores aceitos: {ROLE_VALUES}")

    if User.query.filter_by(email=email).first():
        return error("E-mail já cadastrado.", 409)

    user = User(name=name, email=email, role=role)
    user.set_password(password)
    db.session.add(user)

    current_user_id = get_jwt_identity()
    db.session.flush()
    log_create("user", user.id, {"name": name, "email": email, "role": role}, current_user_id)

    db.session.commit()
    return created(user.to_dict())


# ── PATCH /api/auth/users/<id> ────────────────────────────────────────────────
@bp.patch("/users/<string:user_id>")
@jwt_required()
@role_required("adm")
def update_user(user_id):
    user = User.query.get(user_id)
    if not user:
        return not_found("Usuário")

    body = request.get_json(silent=True) or {}

    if "name" in body:
        user.name = body["name"].strip()
    if "role" in body:
        if body["role"] not in ROLE_VALUES:
            return error(f"Role inválida. Valores aceitos: {ROLE_VALUES}")
        user.role = body["role"]
    if "active" in body:
        user.active = bool(body["active"])
    if "password" in body and body["password"]:
        user.set_password(body["password"])

    db.session.commit()
    return success(user.to_dict())
