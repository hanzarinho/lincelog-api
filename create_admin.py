"""Script para criar o usuário administrador inicial."""
from dotenv import load_dotenv
load_dotenv()

from app import create_app
from app.extensions import db
from app.models.user import User

app = create_app()

with app.app_context():
    email = "admin@lincelog.com"

    existing = User.query.filter_by(email=email).first()
    if existing:
        print(f"Usuário já existe: {email}")
    else:
        user = User(name="Administrador", email=email, role="adm")
        user.set_password("Admin@123")
        db.session.add(user)
        db.session.commit()
        print("✅ Usuário admin criado com sucesso!")
        print(f"   E-mail: {email}")
        print(f"   Senha:  Admin@123")
        print("   ⚠️  Troque a senha após o primeiro login.")
