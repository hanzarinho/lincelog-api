"""
Serviço de auditoria.

Registra automaticamente toda mudança de status e ações relevantes
(uploads, criações, cancelamentos) na tabela audit_logs.

Uso:
    from app.services.audit import log_action, log_status_change

    # Mudança de status de pedido
    log_status_change(
        entity_type="order",
        entity_id=order.id,
        old_status=old_status,
        new_status=new_status,
        user_id=current_user_id,
    )

    # Ação genérica
    log_action(
        entity_type="purchase_order",
        entity_id=po.id,
        action="upload",
        new_value={"file_key": file_key},
        user_id=current_user_id,
    )
"""

from datetime import datetime, timezone
from typing import Optional
from app.extensions import db
from app.models.audit_log import AuditLog


def log_action(
    entity_type: str,
    entity_id: str,
    action: str,
    user_id: Optional[str] = None,
    old_value: Optional[dict] = None,
    new_value: Optional[dict] = None,
) -> AuditLog:
    """
    Cria um registro de auditoria e adiciona à sessão atual do SQLAlchemy.
    O commit deve ser feito pelo chamador junto com as demais alterações
    da mesma transação.
    """
    entry = AuditLog(
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        old_value=old_value,
        new_value=new_value,
        user_id=user_id,
        timestamp=datetime.now(timezone.utc),
    )
    db.session.add(entry)
    return entry


def log_status_change(
    entity_type: str,
    entity_id: str,
    old_status: str,
    new_status: str,
    user_id: Optional[str] = None,
    extra: Optional[dict] = None,
) -> AuditLog:
    """
    Atalho para registrar mudanças de status.
    Inclui campos extras opcionais (ex: separator_id, total_boxes).
    """
    new_value = {"status": new_status}
    if extra:
        new_value.update(extra)

    return log_action(
        entity_type=entity_type,
        entity_id=entity_id,
        action="status_change",
        user_id=user_id,
        old_value={"status": old_status},
        new_value=new_value,
    )


def log_create(
    entity_type: str,
    entity_id: str,
    snapshot: dict,
    user_id: Optional[str] = None,
) -> AuditLog:
    """Registra a criação de um novo registro."""
    return log_action(
        entity_type=entity_type,
        entity_id=entity_id,
        action="create",
        user_id=user_id,
        old_value=None,
        new_value=snapshot,
    )


def log_upload(
    entity_type: str,
    entity_id: str,
    file_key: str,
    file_type: str,
    user_id: Optional[str] = None,
) -> AuditLog:
    """Registra upload de arquivo vinculado a um registro."""
    return log_action(
        entity_type=entity_type,
        entity_id=entity_id,
        action="upload",
        user_id=user_id,
        new_value={"file_key": file_key, "file_type": file_type},
    )
