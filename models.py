from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import UniqueConstraint, Index, CheckConstraint

db = SQLAlchemy()

class Produto(db.Model):
    __tablename__ = "produtos"
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(40), nullable=False, unique=True, index=True)   # ex: "150200035"
    nome = db.Column(db.String(160), nullable=False, index=True)
    categoria = db.Column(db.String(80), index=True)
    dimensoes = db.Column(db.String(80))
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)

class Endereco(db.Model):
    __tablename__ = "enderecos"
    id = db.Column(db.Integer, primary_key=True)
    zona = db.Column(db.String(10), nullable=False)
    corredor = db.Column(db.String(10), nullable=False)
    coluna = db.Column(db.String(10), nullable=False)
    nivel = db.Column(db.String(10), nullable=False)
    codigo = db.Column(db.String(50), unique=True, index=True)  # ex: A-001-03-02
    capacidade = db.Column(db.Integer, default=0)
    ativo = db.Column(db.Boolean, default=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint('zona','corredor','coluna','nivel', name='uq_enderecos_coordenadas'),
        Index('ix_enderecos_zona_corredor', 'zona', 'corredor'),
    )

class Saldo(db.Model):
    __tablename__ = "saldos"
    id = db.Column(db.Integer, primary_key=True)
    produto_id = db.Column(db.Integer, db.ForeignKey("produtos.id", ondelete="CASCADE"), nullable=False)
    endereco_id = db.Column(db.Integer, db.ForeignKey("enderecos.id", ondelete="CASCADE"), nullable=False)
    quantidade = db.Column(db.Integer, nullable=False, default=0)
    atualizado_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    produto = db.relationship("Produto")
    endereco = db.relationship("Endereco")

    __table_args__ = (
        UniqueConstraint("produto_id","endereco_id", name="uq_saldos_produto_endereco"),
        CheckConstraint("quantidade >= 0", name="ck_saldos_quantidade_nao_negativa"),
        Index("ix_saldos_produto", "produto_id"),
        Index("ix_saldos_endereco", "endereco_id"),
    )

class Movimentacao(db.Model):
    __tablename__ = "movimentacoes"
    id = db.Column(db.Integer, primary_key=True)
    produto_id = db.Column(db.Integer, db.ForeignKey("produtos.id", ondelete="SET NULL"))
    de_endereco_id = db.Column(db.Integer, db.ForeignKey("enderecos.id", ondelete="SET NULL"), nullable=True)
    para_endereco_id = db.Column(db.Integer, db.ForeignKey("enderecos.id", ondelete="SET NULL"), nullable=True)
    quantidade = db.Column(db.Integer, nullable=False)
    tipo = db.Column(db.String(20), nullable=False)  # 'ENTRADA','SAIDA','MOVIMENTACAO','AJUSTE'
    motivo = db.Column(db.String(200))
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)

    produto = db.relationship("Produto")
    de_endereco = db.relationship("Endereco", foreign_keys=[de_endereco_id])
    para_endereco = db.relationship("Endereco", foreign_keys=[para_endereco_id])

    __table_args__ = (
        CheckConstraint("quantidade > 0", name="ck_mov_quantidade_positiva"),
        Index("ix_movimentacoes_produto_tempo", "produto_id", "criado_em"),
    )

    from werkzeug.security import generate_password_hash, check_password_hash

class Usuario(db.Model):
    __tablename__ = "usuarios"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    nome = db.Column(db.String(120), nullable=False)
    senha_hash = db.Column(db.String(255), nullable=False)
    perfil = db.Column(db.String(20), default="OPERADOR")

    def define_senha(self, senha: str):
        self.senha_hash = generate_password_hash(senha)

    def verifica_senha(self, senha: str) -> bool:
        return check_password_hash(self.senha_hash, senha)