"""Configura CORS no bucket R2 para permitir uploads diretos do browser."""
from dotenv import load_dotenv
load_dotenv()

import boto3
import os
import json

client = boto3.client(
    "s3",
    endpoint_url=os.environ["R2_ENDPOINT_URL"],
    aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
    region_name="auto",
)

bucket = os.environ["R2_BUCKET_NAME"]

cors_config = {
    "CORSRules": [
        {
            "AllowedOrigins": [
                "https://lincelog-web-1gpy.vercel.app",
                "http://localhost:5173",
            ],
            "AllowedMethods": ["GET", "PUT", "POST", "DELETE", "HEAD"],
            "AllowedHeaders": ["*"],
            "ExposeHeaders": ["ETag"],
            "MaxAgeSeconds": 3600,
        }
    ]
}

try:
    client.put_bucket_cors(
        Bucket=bucket,
        CORSConfiguration=cors_config,
    )
    print(f"✅ CORS configurado no bucket '{bucket}'!")
    print(f"   Origens permitidas:")
    for rule in cors_config["CORSRules"]:
        for origin in rule["AllowedOrigins"]:
            print(f"   - {origin}")
except Exception as e:
    print(f"❌ Erro: {e}")
