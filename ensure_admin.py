# ensure_admin.py
from werkzeug.security import generate_password_hash
from app import app               # usa o app do seu app.py
from models import db, Usuario

with app.app_context():
    db.create_all()
    u = Usuario.query.filter_by(username="admin").first()
    if not u:
        u = Usuario(username="admin", nome="Administrador", perfil="ADMIN")
        u.senha_hash = generate_password_hash("admin123")
        db.session.add(u)
        db.session.commit()
        print(">> Usuário admin criado com senha admin123.")
    else:
        u.senha_hash = generate_password_hash("admin123")
        db.session.commit()
        print(">> Senha do admin redefinida para admin123.")

    # Ajuda de diagnóstico:
    print("DB em uso:", app.config.get("SQLALCHEMY_DATABASE_URI"))
    print("Total de usuários:", Usuario.query.count())
