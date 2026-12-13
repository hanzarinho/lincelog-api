"""Testa upload de XML para o R2 via presigned URL."""
from dotenv import load_dotenv
load_dotenv()

import boto3
import os
import requests

client = boto3.client(
    "s3",
    endpoint_url=os.environ["R2_ENDPOINT_URL"],
    aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
    region_name="auto",
)

bucket = os.environ["R2_BUCKET_NAME"]
file_key = "invoices/xml/test.xml"
xml_content = b'<?xml version="1.0" encoding="UTF-8"?><nfeProc></nfeProc>'

print("Testando com application/xml...")
url1 = client.generate_presigned_url("put_object",
    Params={"Bucket": bucket, "Key": file_key, "ContentType": "application/xml"},
    ExpiresIn=300)
r1 = requests.put(url1, data=xml_content, headers={"Content-Type": "application/xml"})
print(f"  Status: {r1.status_code} — {'OK' if r1.status_code in (200,204) else r1.text[:200]}")

print("Testando com text/xml...")
url2 = client.generate_presigned_url("put_object",
    Params={"Bucket": bucket, "Key": file_key + "2", "ContentType": "text/xml"},
    ExpiresIn=300)
r2 = requests.put(url2, data=xml_content, headers={"Content-Type": "text/xml"})
print(f"  Status: {r2.status_code} — {'OK' if r2.status_code in (200,204) else r2.text[:200]}")

print("Testando sem ContentType na presigned URL...")
url3 = client.generate_presigned_url("put_object",
    Params={"Bucket": bucket, "Key": file_key + "3"},
    ExpiresIn=300)
r3 = requests.put(url3, data=xml_content)
print(f"  Status: {r3.status_code} — {'OK' if r3.status_code in (200,204) else r3.text[:200]}")
