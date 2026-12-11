# lincelog-api

Backend do Sistema de Gestão Logística — API RESTful construída com Flask.

## Stack

| Componente | Tecnologia |
|---|---|
| Framework | Flask 3 + Blueprints |
| ORM | SQLAlchemy 2 + Flask-Migrate (Alembic) |
| Autenticação | JWT (Flask-JWT-Extended) |
| Banco de Dados | PostgreSQL serverless (Neon) |
| Armazenamento | Cloudflare R2 (boto3 / S3-compat) |
| Deploy | Render (gunicorn) |

## Pré-requisitos

- Python 3.11+
- PostgreSQL (ou conexão Neon via DATABASE_URL)

## Configuração local

```bash
# 1. Clone e crie o ambiente virtual
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 2. Instale as dependências
pip install -r requirements.txt

# 3. Configure as variáveis de ambiente
cp .env.example .env
# Edite .env com suas credenciais

# 4. Inicialize o banco de dados
flask db init       # apenas na primeira vez (cria pasta migrations/)
flask db migrate -m "initial"
flask db upgrade

# 5. Inicie o servidor de desenvolvimento
flask run
```

## Variáveis de ambiente obrigatórias

| Variável | Descrição |
|---|---|
| `SECRET_KEY` | Chave secreta do Flask |
| `JWT_SECRET_KEY` | Chave secreta dos tokens JWT |
| `DATABASE_URL` | Connection string PostgreSQL (Neon) |
| `R2_ENDPOINT_URL` | Endpoint do bucket Cloudflare R2 |
| `R2_ACCESS_KEY_ID` | Access Key ID do R2 |
| `R2_SECRET_ACCESS_KEY` | Secret Access Key do R2 |
| `R2_BUCKET_NAME` | Nome do bucket no R2 |
| `CORS_ORIGINS` | Origens permitidas (separadas por vírgula) |

## Estrutura do projeto

```
app/
├── blueprints/       # Endpoints por módulo (auth, orders, billing…)
├── models/           # Modelos SQLAlchemy
├── services/         # storage.py (R2) e audit.py
└── utils/            # decorators.py, pagination.py, responses.py
```

## Endpoints principais

| Módulo | Prefixo |
|---|---|
| Autenticação | `POST /api/auth/login` |
| Ordens de Compra | `/api/purchase-orders` |
| Recebimento | `/api/receiving` |
| Pedidos | `/api/orders` |
| Faturamento | `/api/billing` |
| Expedição | `/api/routes` |
| Produtos | `/api/products` |
| Clientes | `/api/clients` |
| Cadastros | `/api/carriers`, `/api/drivers`, `/api/vehicles`, `/api/separators` |
| Health | `GET /api/health` |

## Perfis de acesso (roles)

| Role | Acesso |
|---|---|
| `comprador` | Ordem de Compra, Recebimento, Produtos (leitura) |
| `vendedor` | Pedidos, Clientes |
| `operador` | Separação |
| `faturamento` | Faturamento, Expedição |
| `adm` | Acesso total |

## Deploy no Render

1. Crie um Web Service apontando para este repositório.
2. Build Command: `pip install -r requirements.txt`
3. Start Command: `gunicorn wsgi:app --workers 2 --threads 2 --timeout 60 --bind 0.0.0.0:$PORT`
4. Configure todas as variáveis de ambiente no painel do Render.
5. Após o primeiro deploy, rode as migrations via Render Shell:
   ```bash
   flask db upgrade
   ```
