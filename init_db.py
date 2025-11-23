# init_db.py
from app import create_app
from models import db, Usuario

app = create_app()

with app.app_context():
    db.create_all()  # cria TODAS as tabelas mapeadas
    if not Usuario.query.filter_by(username="admin").first():
        u = Usuario(username="admin", nome="Administrador", perfil="admin")
        u.set_senha("admin123")  # TROQUE depois
        db.session.add(u)
        db.session.commit()
        print("OK: tabelas criadas e usuário admin/admin123 inserido.")
    else:
        print("OK: tabelas já existem e admin já cadastrado.")
