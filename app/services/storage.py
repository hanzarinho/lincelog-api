"""
Serviço de armazenamento de arquivos via Cloudflare R2 (API compatível com S3).

Fluxo:
  1. Frontend solicita presigned URL  → POST /api/storage/presign
  2. Backend gera e retorna a URL     → { "upload_url": "...", "file_key": "..." }
  3. Frontend faz PUT direto no R2    → sem passar pelo servidor Flask
  4. Frontend confirma salvando a file_key no registro correspondente
"""

import uuid
import boto3
from botocore.exceptions import ClientError
from flask import current_app


def _get_client():
    """Cria e retorna um cliente boto3 apontando para o endpoint R2."""
    return boto3.client(
        "s3",
        endpoint_url=current_app.config["R2_ENDPOINT_URL"],
        aws_access_key_id=current_app.config["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=current_app.config["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
    )


def generate_presigned_upload(folder: str, filename: str, content_type: str) -> dict:
    """
    Gera uma presigned URL para upload (PUT) direto no R2.

    Args:
        folder:       Pasta lógica dentro do bucket (ex: "purchase-orders", "invoices").
        filename:     Nome original do arquivo (usado para compor a chave).
        content_type: MIME type do arquivo (ex: "application/pdf").

    Returns:
        { "upload_url": str, "file_key": str, "expires_in": int }
    """
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    file_key = f"{folder}/{uuid.uuid4()}.{ext}"
    bucket = current_app.config["R2_BUCKET_NAME"]
    expiry = current_app.config["R2_PRESIGN_EXPIRY"]

    client = _get_client()

    # Monta os params sem ContentType para evitar mismatch browser↔R2
    # (browsers reportam tipos inconsistentes para XML, especialmente no Windows)
    params = {"Bucket": bucket, "Key": file_key}
    if content_type and not content_type.endswith("xml"):
        params["ContentType"] = content_type

    upload_url = client.generate_presigned_url(
        "put_object",
        Params=params,
        ExpiresIn=expiry,
    )

    return {
        "upload_url": upload_url,
        "file_key": file_key,
        "expires_in": expiry,
    }


def generate_presigned_download(file_key: str) -> str:
    """
    Gera uma presigned URL temporária para leitura (GET) de um arquivo no R2.

    Args:
        file_key: Chave do objeto no bucket (ex: "invoices/abc123.pdf").

    Returns:
        URL de download com expiração.
    """
    bucket = current_app.config["R2_BUCKET_NAME"]
    expiry = current_app.config["R2_PRESIGN_EXPIRY"]
    client = _get_client()

    url = client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": file_key},
        ExpiresIn=expiry,
    )
    return url


def delete_object(file_key: str) -> bool:
    """
    Remove um objeto do bucket R2.

    Returns:
        True se removido com sucesso, False caso contrário.
    """
    if not file_key:
        return False
    try:
        bucket = current_app.config["R2_BUCKET_NAME"]
        client = _get_client()
        client.delete_object(Bucket=bucket, Key=file_key)
        return True
    except ClientError as exc:
        current_app.logger.error("R2 delete_object error: %s", exc)
        return False


# ── Pastas lógicas padronizadas ───────────────────────────────────────────────
class StorageFolder:
    PURCHASE_ORDERS = "purchase-orders"
    INVOICES_PDF    = "invoices/pdf"
    INVOICES_XML    = "invoices/xml"
    BOLETOS         = "boletos"
