"""
Helpers para respostas JSON padronizadas em todos os blueprints.
"""

from flask import jsonify


def success(data=None, message: str = "OK", status_code: int = 200):
    body = {"message": message}
    if data is not None:
        body["data"] = data
    return jsonify(body), status_code


def created(data=None, message: str = "Criado com sucesso."):
    return success(data=data, message=message, status_code=201)


def error(message: str, status_code: int = 400, details=None):
    body = {"error": message}
    if details is not None:
        body["details"] = details
    return jsonify(body), status_code


def not_found(entity: str = "Registro"):
    return error(f"{entity} não encontrado.", 404)


def forbidden(message: str = "Acesso negado."):
    return error(message, 403)


def conflict(message: str = "Conflito de dados."):
    return error(message, 409)


def unprocessable(message: str, details=None):
    return error(message, 422, details=details)
