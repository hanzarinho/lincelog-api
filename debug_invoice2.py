from dotenv import load_dotenv; load_dotenv()
import requests

BASE = "https://lincelog-api.onrender.com"
r = requests.post(f"{BASE}/api/auth/login", json={"email":"admin@lincelog.com","password":"Admin@123"}, headers={"Content-Type":"application/json"})
token = r.json()["data"]["access_token"]
h = {"Authorization": f"Bearer {token}"}

# Busca o PED-0003
orders = requests.get(f"{BASE}/api/orders", headers=h).json()["data"]["data"]
ped = next((o for o in orders if "0003" in o["order_number"]), None)
print(f"Pedido: {ped['order_number']} | has_invoice: {ped['has_invoice']}")

# Testa GET invoice
r2 = requests.get(f"{BASE}/api/billing/{ped['id']}/invoice", headers=h)
print(f"GET /billing/invoice status: {r2.status_code}")
print(f"Resposta: {r2.json()}")
