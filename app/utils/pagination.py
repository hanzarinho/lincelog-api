"""
Utilitário de paginação padronizado.

Uso:
    from app.utils.pagination import paginate

    result = paginate(Order.query.filter_by(status="pedido_gerado"))
    return jsonify(result)

Parâmetros de query string aceitos:
    page     — número da página (padrão: 1)
    per_page — itens por página (padrão: 20, máximo: 100)
"""

from flask import request
from sqlalchemy.orm import Query


def paginate(query: Query, item_serializer=None) -> dict:
    """
    Pagina uma query SQLAlchemy e retorna um envelope JSON padronizado.

    Args:
        query:           Query SQLAlchemy já filtrada/ordenada.
        item_serializer: Callable opcional que converte cada item.
                         Se None, chama item.to_dict().

    Returns:
        {
            "data":        [...],
            "total":       int,
            "page":        int,
            "per_page":    int,
            "total_pages": int,
            "has_next":    bool,
            "has_prev":    bool,
        }
    """
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1

    try:
        per_page = min(100, max(1, int(request.args.get("per_page", 20))))
    except (TypeError, ValueError):
        per_page = 20

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    serialize = item_serializer or (lambda item: item.to_dict())

    return {
        "data":        [serialize(item) for item in pagination.items],
        "total":       pagination.total,
        "page":        pagination.page,
        "per_page":    pagination.per_page,
        "total_pages": pagination.pages,
        "has_next":    pagination.has_next,
        "has_prev":    pagination.has_prev,
    }


def simple_list(items: list, item_serializer=None) -> dict:
    """
    Serializa uma lista simples (sem paginação) no mesmo envelope.
    Útil para listagens de cadastros pequenos (transportadoras, motoristas, etc.).
    """
    serialize = item_serializer or (lambda item: item.to_dict())
    return {
        "data":  [serialize(item) for item in items],
        "total": len(items),
    }
