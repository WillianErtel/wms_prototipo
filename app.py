import os
import re
from collections import defaultdict

from flask import (
    Flask, jsonify, request, session, redirect, url_for,
    render_template, flash
)
from dotenv import load_dotenv
import psycopg
from sqlalchemy import func
from werkzeug.security import generate_password_hash

from models import db, Produto, Endereco, Saldo, Movimentacao, Usuario

# -------------------------------------------------
# Config
# -------------------------------------------------
load_dotenv()

PG_USER = os.getenv("POSTGRES_USER", "wms_user")
PG_PW   = os.getenv("POSTGRES_PASSWORD", "changeme")
PG_HOST = os.getenv("POSTGRES_HOST", "localhost")
PG_PORT = os.getenv("POSTGRES_PORT", "5432")
PG_DB   = os.getenv("POSTGRES_DB", "wms_db")

DB_URI = f"postgresql+psycopg://{PG_USER}:{PG_PW}@{PG_HOST}:{PG_PORT}/{PG_DB}"

PADRAO_CODIGO = re.compile(r"^[A-Z]-\d{3}-\d{2}-\d{2}$")


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret")
    app.config["SQLALCHEMY_DATABASE_URI"] = DB_URI
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)

    # --- cria tabelas e semeia admin se necessário ---
    with app.app_context():
        db.create_all()
        # Apenas admin padrão (sem cadastro de usuários)
        if os.getenv("SEED_ADMIN", "1") == "1":
            if not Usuario.query.filter_by(username="admin").first():
                u = Usuario(username="admin", nome="Administrador", perfil="ADMIN")
                u.senha_hash = generate_password_hash("admin123")
                db.session.add(u)
                db.session.commit()

    # ---------- Controle de sessão ----------
    # *** CORREÇÃO: incluir 'login_post' como público para permitir POST /login ***
    ROTAS_PUBLICAS = {"login", "login_post", "static", "health", "db_ping", "favicon"}

    @app.before_request
    def exigir_login():
        # liberar arquivos estáticos e rota do favicon
        if request.endpoint and (request.endpoint.startswith("static") or request.endpoint == "favicon"):
            return
        if request.endpoint in ROTAS_PUBLICAS:
            return
        if not session.get("user_id"):
            return redirect(url_for("login"))

    # ---------- Autenticação ----------
    @app.get("/login")
    def login():
        if session.get("user_id"):
            return redirect(url_for("dashboard"))
        return render_template("login.html")

    @app.post("/login")
    def login_post():
        user = (request.form.get("username") or "").strip()
        pw = request.form.get("password") or ""
        u = Usuario.query.filter_by(username=user).first()
        if not u or not u.verifica_senha(pw):
            flash("Usuário ou senha inválidos.", "danger")
            return redirect(url_for("login"))
        session.clear()
        session["user_id"] = u.id
        session["user_nome"] = u.nome
        session["user_perfil"] = u.perfil
        flash(f"Bem-vindo, {u.nome.split()[0]}!", "success")
        return redirect(url_for("dashboard"))

    @app.get("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # favicon para evitar 302 no console
    @app.get("/favicon.ico")
    def favicon():
        return ("", 204)

    # ---------- Páginas ----------
    @app.get("/")
    def dashboard():
        return render_template("dashboard.html")

    @app.get("/cadastro")
    def pagina_cadastro():
        return render_template("cadastro_produto.html")

    @app.get("/consulta")
    def pagina_consulta():
        return render_template("consulta_produto.html")

    @app.get("/movimentos")
    def pagina_movimentos():
        return render_template("movimentos.html")

    @app.get("/enderecos/novo")
    def pagina_endereco_novo():
        return render_template("endereco_novo.html")

    # ---------- Helpers ----------
    def _obter_ou_criar_saldo(produto_id: int, endereco_id: int) -> Saldo:
        s = Saldo.query.filter_by(produto_id=produto_id, endereco_id=endereco_id).first()
        if not s:
            s = Saldo(produto_id=produto_id, endereco_id=endereco_id, quantidade=0)
            db.session.add(s)
        return s

    # ---------- Produtos ----------
    @app.post("/produtos")
    def criar_produto():
        dados = request.get_json(silent=True) or request.form
        codigo = (dados.get("codigo") or "").strip()
        nome   = (dados.get("nome") or "").strip()
        if not codigo or not nome:
            return {"ok": False, "erro": "informe código e nome"}, 400
        if Produto.query.filter_by(codigo=codigo).first():
            # idempotente: se já existe, ok
            p = Produto.query.filter_by(codigo=codigo).first()
            return {"ok": True, "id": p.id, "codigo": p.codigo}, 200
        p = Produto(codigo=codigo, nome=nome,
                    categoria=dados.get("categoria"), dimensoes=dados.get("dimensoes"))
        db.session.add(p); db.session.commit()
        return {"ok": True, "id": p.id, "codigo": p.codigo}, 201

    @app.get("/produtos")
    def listar_produtos():
        q = (request.args.get("q") or "").strip()
        consulta = Produto.query
        if q:
            like = f"%{q}%"
            consulta = consulta.filter((Produto.codigo.ilike(like)) | (Produto.nome.ilike(like)))
        itens = consulta.order_by(Produto.codigo).limit(200).all()
        return [{"codigo": i.codigo, "nome": i.nome, "categoria": i.categoria} for i in itens]

    # ---------- Endereços ----------
    @app.post("/enderecos")
    def criar_endereco():
        dados = request.get_json(silent=True) or request.form
        zona = (dados.get("zona") or "").strip().upper()
        corredor = f"{int(dados.get('corredor')):03d}"
        coluna   = f"{int(dados.get('coluna')):02d}"
        nivel    = f"{int(dados.get('nivel')):02d}"
        capacidade = int(dados.get("capacidade") or 0)
        codigo = f"{zona}-{corredor}-{coluna}-{nivel}"
        if Endereco.query.filter_by(codigo=codigo).first():
            return {"ok": False, "erro": "endereço já cadastrado"}, 400
        e = Endereco(zona=zona, corredor=corredor, coluna=coluna, nivel=nivel,
                     codigo=codigo, capacidade=capacidade, ativo=True)
        db.session.add(e); db.session.commit()
        return {"ok": True, "id": e.id, "codigo": e.codigo}, 201

    @app.post("/enderecos/novo")
    def criar_endereco_form_post():
        dados = request.form
        zona = (dados.get("zona") or "").strip().upper()
        corredor = f"{int(dados.get('corredor')):03d}"
        coluna   = f"{int(dados.get('coluna')):02d}"
        nivel    = f"{int(dados.get('nivel')):02d}"
        capacidade = int(dados.get("capacidade") or 0)
        codigo = f"{zona}-{corredor}-{coluna}-{nivel}"
        if Endereco.query.filter_by(codigo=codigo).first():
            flash("Endereço já cadastrado.", "danger"); return redirect(url_for("pagina_endereco_novo"))
        e = Endereco(zona=zona, corredor=corredor, coluna=coluna, nivel=nivel,
                     codigo=codigo, capacidade=capacidade, ativo=True)
        db.session.add(e); db.session.commit()
        flash(f"Endereço {codigo} criado.", "success")
        return redirect(url_for("pagina_endereco_novo"))

    # *** VOLTOU: endpoint usado pelas lupas (com filtro e opção de 'apenas_livres') ***
    @app.get("/enderecos")
    def listar_enderecos():
        q = (request.args.get("q") or "").strip()
        apenas_livres = request.args.get("apenas_livres") in ("1", "true", "True")
        consulta = Endereco.query.filter_by(ativo=True)
        if q:
            like = f"%{q}%"
            consulta = consulta.filter(
                (Endereco.codigo.ilike(like)) |
                (Endereco.zona.ilike(like)) |
                (Endereco.corredor.ilike(like))
            )
        enderecos = consulta.order_by(Endereco.zona, Endereco.corredor, Endereco.coluna, Endereco.nivel).limit(500).all()
        saida = []
        for e in enderecos:
            total = db.session.query(func.coalesce(func.sum(Saldo.quantidade), 0)).filter_by(endereco_id=e.id).scalar()
            if apenas_livres and total > 0:
                continue
            saida.append({
                "codigo": e.codigo, "zona": e.zona, "corredor": e.corredor,
                "coluna": e.coluna, "nivel": e.nivel, "quantidade": int(total),
                "capacidade": e.capacidade
            })
        return saida

    @app.get("/enderecos/todos")
    def enderecos_todos():
        q = Endereco.query.filter_by(ativo=True).order_by(
            Endereco.zona, Endereco.corredor, Endereco.coluna, Endereco.nivel
        )
        rows = q.all()
        out = []
        for e in rows:
            total = db.session.query(func.coalesce(func.sum(Saldo.quantidade), 0)).filter_by(endereco_id=e.id).scalar()
            out.append({
                "codigo": e.codigo, "zona": e.zona, "corredor": e.corredor,
                "coluna": e.coluna, "nivel": e.nivel, "quantidade": int(total)
            })
        return out

    @app.get("/enderecos/por-produto")
    def enderecos_por_produto():
        prod_cod = (request.args.get("produto_codigo") or "").strip()
        if not prod_cod:
            return [], 200
        p = Produto.query.filter_by(codigo=prod_cod).first()
        if not p:
            return [], 200
        qs = (
            db.session.query(Endereco, func.coalesce(func.sum(Saldo.quantidade), 0).label("qtd"))
            .join(Saldo, Saldo.endereco_id == Endereco.id)
            .filter(Saldo.produto_id == p.id)
            .group_by(Endereco.id)
            .having(func.coalesce(func.sum(Saldo.quantidade), 0) > 0)
            .order_by(Endereco.zona, Endereco.corredor, Endereco.coluna, Endereco.nivel)
            .all()
        )
        out = []
        for e, qtd in qs:
            out.append({
                "codigo": e.codigo, "zona": e.zona, "corredor": e.corredor,
                "coluna": e.coluna, "nivel": e.nivel, "quantidade": int(qtd)
            })
        return out

    # ---------- Estoque ----------
    @app.post("/estoque/entrada")
    def estoque_entrada():
        dados = request.get_json(force=True)
        produto = Produto.query.filter_by(codigo=dados["produto_codigo"]).first()
        endereco = Endereco.query.filter_by(codigo=dados["endereco_codigo"]).first()
        if not produto or not endereco:
            return {"ok": False, "erro": "produto ou endereço não encontrado"}, 404
        qtd = int(dados.get("quantidade", 0))
        if qtd <= 0:
            return {"ok": False, "erro": "quantidade deve ser > 0"}, 400
        saldo = _obter_ou_criar_saldo(produto.id, endereco.id)
        saldo.quantidade += qtd
        mov = Movimentacao(produto_id=produto.id, de_endereco_id=None, para_endereco_id=endereco.id,
                           quantidade=qtd, tipo="ENTRADA", motivo=dados.get("motivo"))
        db.session.add(mov); db.session.commit()
        return {"ok": True, "novo_saldo": saldo.quantidade}

    @app.post("/estoque/saida")
    def estoque_saida():
        dados = request.get_json(force=True)
        produto = Produto.query.filter_by(codigo=dados["produto_codigo"]).first()
        endereco = Endereco.query.filter_by(codigo=dados["endereco_codigo"]).first()
        if not produto or not endereco:
            return {"ok": False, "erro": "produto ou endereço não encontrado"}, 404
        qtd = int(dados.get("quantidade", 0))
        if qtd <= 0:
            return {"ok": False, "erro": "quantidade deve ser > 0"}, 400
        saldo = Saldo.query.filter_by(produto_id=produto.id, endereco_id=endereco.id).first()
        if not saldo or saldo.quantidade < qtd:
            return {"ok": False, "erro": "saldo insuficiente"}, 400
        saldo.quantidade -= qtd
        mov = Movimentacao(produto_id=produto.id, de_endereco_id=endereco.id, para_endereco_id=None,
                           quantidade=qtd, tipo="SAIDA", motivo=dados.get("motivo"))
        db.session.add(mov); db.session.commit()
        return {"ok": True, "novo_saldo": saldo.quantidade}

    @app.post("/estoque/movimentacao")
    def estoque_movimentacao():
        dados = request.get_json(force=True)
        prod = Produto.query.filter_by(codigo=dados["produto_codigo"]).first()
        de = Endereco.query.filter_by(codigo=dados["de_endereco_codigo"]).first()
        para = Endereco.query.filter_by(codigo=dados["para_endereco_codigo"]).first()
        if not prod or not de or not para:
            return {"ok": False, "erro": "produto ou endereços não encontrados"}, 404
        qtd = int(dados.get("quantidade", 0))
        if qtd <= 0:
            return {"ok": False, "erro": "quantidade deve ser > 0"}, 400
        if de.id == para.id:
            return {"ok": False, "erro": "endereços de origem e destino são iguais"}, 400
        saldo_de = Saldo.query.filter_by(produto_id=prod.id, endereco_id=de.id).first()
        if not saldo_de or saldo_de.quantidade < qtd:
            return {"ok": False, "erro": "saldo insuficiente na origem"}, 400
        total_destino = db.session.query(func.coalesce(func.sum(Saldo.quantidade), 0)).filter_by(endereco_id=para.id).scalar()
        if para.capacidade and para.capacidade > 0 and (total_destino + qtd) > para.capacidade:
            return {"ok": False, "erro": "capacidade do destino excedida"}, 400
        saldo_de.quantidade -= qtd
        saldo_para = Saldo.query.filter_by(produto_id=prod.id, endereco_id=para.id).first()
        if not saldo_para:
            saldo_para = Saldo(produto_id=prod.id, endereco_id=para.id, quantidade=0)
            db.session.add(saldo_para)
        saldo_para.quantidade += qtd
        mov = Movimentacao(produto_id=prod.id, de_endereco_id=de.id, para_endereco_id=para.id,
                           quantidade=qtd, tipo="MOVIMENTACAO", motivo=dados.get("motivo"))
        db.session.add(mov); db.session.commit()
        return {"ok": True,
                "origem": {"endereco": de.codigo, "novo_saldo": saldo_de.quantidade},
                "destino": {"endereco": para.codigo, "novo_saldo": saldo_para.quantidade}}

    @app.post("/estoque/ajuste")
    def estoque_ajuste():
        dados = request.get_json(force=True)
        produto = Produto.query.filter_by(codigo=dados["produto_codigo"]).first()
        endereco = Endereco.query.filter_by(codigo=dados["endereco_codigo"]).first()
        if not produto or not endereco:
            return {"ok": False, "erro": "produto ou endereço não encontrado"}, 404
        novo = int(dados.get("novo_saldo", 0))
        if novo < 0:
            return {"ok": False, "erro": "novo saldo não pode ser negativo"}, 400
        saldo = _obter_ou_criar_saldo(produto.id, endereco.id)
        delta = novo - int(saldo.quantidade or 0)
        saldo.quantidade = novo
        mov = Movimentacao(
            produto_id=produto.id,
            de_endereco_id=None if delta >= 0 else endereco.id,
            para_endereco_id=endereco.id if delta >= 0 else None,
            quantidade=abs(delta),
            tipo="AJUSTE",
            motivo=dados.get("motivo")
        )
        db.session.add(mov); db.session.commit()
        return {"ok": True, "novo_saldo": saldo.quantidade}

    @app.get("/estoque")
    def consultar_estoque():
        produto_codigo = request.args.get("produto_codigo")
        endereco_codigo = request.args.get("endereco_codigo")
        consulta = db.session.query(Saldo, Produto, Endereco)\
                    .join(Produto, Produto.id == Saldo.produto_id)\
                    .join(Endereco, Endereco.id == Saldo.endereco_id)
        if produto_codigo:
            prod = Produto.query.filter_by(codigo=produto_codigo).first()
            if not prod: return []
            consulta = consulta.filter(Saldo.produto_id == prod.id)
        if endereco_codigo:
            end = Endereco.query.filter_by(codigo=endereco_codigo).first()
            if not end: return []
            consulta = consulta.filter(Saldo.endereco_id == end.id)
        linhas = consulta.all()
        out = []
        for s, p, e in linhas:
            out.append({
                "produto": p.codigo,
                "descricao": p.nome,
                "endereco": e.codigo,
                "quantidade": int(s.quantidade or 0)
            })
        return out

    @app.get("/movimentacoes")
    def listar_movimentacoes():
        q = Movimentacao.query.order_by(Movimentacao.criado_em.desc()).limit(300).all()
        def cod(x): return x.codigo if x else None
        return [{"id": m.id, "produto": m.produto.codigo if m.produto else None, "tipo": m.tipo,
                 "de": cod(m.de_endereco), "para": cod(m.para_endereco),
                 "quantidade": m.quantidade, "motivo": m.motivo, "criado_em": m.criado_em.isoformat()} for m in q]

    # ---------- Health ----------
    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.get("/db-ping")
    def db_ping():
        try:
            with psycopg.connect(
                f"host={PG_HOST} port={PG_PORT} dbname={PG_DB} user={PG_USER} password={PG_PW}"
            ) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1;")
                    one = cur.fetchone()[0]
            return jsonify(ok=True, result=int(one))
        except Exception as e:
            return jsonify(ok=False, error=str(e)), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)
