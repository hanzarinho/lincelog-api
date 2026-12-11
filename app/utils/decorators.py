"""
Decoradores de controle de acesso baseados em roles JWT.

Uso:
    from app.utils.decorators import role_required

    @bp.get("/")
    @jwt_required()
    @role_required("adm", "faturamento")
    def list_something():
        ...

A ordem importa: @jwt_required() deve vir ANTES de @role_required para que
o identity já esteja disponível via get_jwt_identity().
"""

from functools import wraps
from flask import jsonify
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from app.models.user import User


def role_required(*roles: str):
    """
    Decorator que verifica se o usuário autenticado possui uma das roles permitidas.

    Args:
        *roles: Uma ou mais roles aceitas (ex: "adm", "faturamento").

    Respostas de erro:
        401 — token ausente ou inválido
        403 — usuário autenticado mas sem a role necessária
        404 — usuário não encontrado ou inativo
    """
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            # Garante que o JWT é válido (reutiliza a verificação sem duplicar @jwt_required)
            verify_jwt_in_request()
            user_id = get_jwt_identity()

            user = User.query.filter_by(id=user_id, active=True).first()
            if not user:
                return jsonify({"error": "Usuário não encontrado ou inativo."}), 404

            if user.role not in roles:
                return jsonify({
                    "error": "Acesso negado.",
                    "required_roles": list(roles),
                    "your_role": user.role,
                }), 403

            return fn(*args, **kwargs)
        return wrapper
    return decorator


def adm_required(fn):
    """Atalho para @role_required('adm')."""
    return role_required("adm")(fn)


# ── Mapa de permissões por módulo ─────────────────────────────────────────────
# Usado para validações programáticas fora de decoradores.
MODULE_ROLES = {
    "purchase_orders": ("comprador", "adm"),
    "receiving":       ("comprador", "adm"),
    "products":        ("comprador", "adm", "vendedor", "faturamento"),
    "orders":          ("vendedor", "adm", "faturamento"),
    "billing":         ("faturamento", "adm"),
    "expedition":      ("faturamento", "adm"),
    "clients":         ("vendedor", "adm"),
    "master_data":     ("adm",),
    "users":           ("adm",),
}


def has_role(user: User, *roles: str) -> bool:
    """Verifica programaticamente se um User possui uma das roles."""
    return user.role in roles
