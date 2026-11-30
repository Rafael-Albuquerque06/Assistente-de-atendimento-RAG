"""Conexão e operações de banco da loja.

As tools nunca montam SQL com f-string: valores entram como parâmetros (?).
"""

import sqlite3
from pathlib import Path
from urllib.parse import quote

from app.config import CAMINHO_BANCO

SCHEMA = """
CREATE TABLE IF NOT EXISTS clientes (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL,
    cpf TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL,
    telefone TEXT NOT NULL,
    cep TEXT NOT NULL,
    cidade TEXT NOT NULL,
    uf TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pedidos (
    id INTEGER PRIMARY KEY,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id),
    produto TEXT NOT NULL,
    valor_centavos INTEGER NOT NULL CHECK (valor_centavos > 0),
    status TEXT NOT NULL CHECK (
        status IN ('pago', 'em_separacao', 'enviado', 'entregue', 'atrasado', 'cancelado')
    ),
    data_pedido TEXT NOT NULL,
    entrega_prevista TEXT NOT NULL,
    codigo_rastreio TEXT NOT NULL,
    cep_entrega TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_pedidos_cliente ON pedidos(cliente_id);
CREATE INDEX IF NOT EXISTS idx_pedidos_status ON pedidos(status);

CREATE TABLE IF NOT EXISTS chamados (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    protocolo TEXT NOT NULL UNIQUE,
    sessao TEXT NOT NULL,
    cliente_id INTEGER,
    pedido_id INTEGER,
    motivo TEXT NOT NULL,
    resumo TEXT NOT NULL,
    urgencia TEXT NOT NULL DEFAULT 'media',
    status TEXT NOT NULL DEFAULT 'aberto',
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interacoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sessao TEXT NOT NULL,
    mensagem TEXT NOT NULL,
    intencao TEXT,
    urgencia TEXT,
    sentimento TEXT,
    resumo TEXT,
    pedido_id TEXT,
    criado_em TEXT NOT NULL
);
"""


def conectar(caminho: Path | None = None, *, somente_leitura: bool = False) -> sqlite3.Connection:
    """Abre uma conexão SQLite, opcionalmente em modo somente leitura."""
    destino = caminho or CAMINHO_BANCO
    if somente_leitura:
        uri = f"file:{quote(str(destino))}?mode=ro"
        con = sqlite3.connect(uri, uri=True, timeout=5)
        con.execute("PRAGMA query_only = ON")
    else:
        con = sqlite3.connect(destino, timeout=5)
    con.row_factory = sqlite3.Row
    return con


def criar_banco(caminho: Path | None = None, *, sobrescrever: bool = False) -> Path:
    """Cria o schema e devolve o caminho do banco."""
    destino = caminho or CAMINHO_BANCO
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists() and sobrescrever:
        destino.unlink()
    con = conectar(destino)
    try:
        con.executescript(SCHEMA)
        con.commit()
    finally:
        con.close()
    return destino


def registrar_interacao(
    sessao: str,
    mensagem: str,
    caminho: Path | None = None,
) -> int:
    """Grava a mensagem já mascarada, sem classificação (feita depois em lote)."""
    con = conectar(caminho)
    try:
        cur = con.execute(
            "INSERT INTO interacoes (sessao, mensagem, criado_em) VALUES (?, ?, datetime('now'))",
            (sessao, mensagem),
        )
        con.commit()
        return int(cur.lastrowid)
    finally:
        con.close()


def inserir_chamado(
    protocolo: str,
    sessao: str,
    motivo: str,
    resumo: str,
    pedido_id: int | None = None,
    caminho: Path | None = None,
) -> int:
    """Insere um chamado e devolve o id."""
    con = conectar(caminho)
    try:
        cliente_id = None
        if pedido_id is not None:
            linha = con.execute(
                "SELECT cliente_id FROM pedidos WHERE id = ?", (pedido_id,)
            ).fetchone()
            cliente_id = linha["cliente_id"] if linha else None
        cur = con.execute(
            """
            INSERT INTO chamados
                (protocolo, sessao, cliente_id, pedido_id, motivo, resumo, criado_em)
            VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            """,
            (protocolo, sessao, cliente_id, pedido_id, motivo, resumo),
        )
        con.commit()
        return int(cur.lastrowid)
    finally:
        con.close()


def pedido_existe(pedido_id: int, caminho: Path | None = None) -> bool:
    con = conectar(caminho, somente_leitura=True)
    try:
        linha = con.execute("SELECT 1 FROM pedidos WHERE id = ?", (pedido_id,)).fetchone()
        return linha is not None
    finally:
        con.close()


def metricas(caminho: Path | None = None) -> dict:
    """Agrega intenções, urgências e chamados para o endpoint /metricas."""
    con = conectar(caminho, somente_leitura=True)
    try:
        intencoes = con.execute(
            """
            SELECT intencao, COUNT(*) AS total
            FROM interacoes
            WHERE intencao IS NOT NULL
            GROUP BY intencao
            ORDER BY total DESC
            """
        ).fetchall()
        urgencias = con.execute(
            """
            SELECT urgencia, COUNT(*) AS total
            FROM interacoes
            WHERE urgencia IS NOT NULL
            GROUP BY urgencia
            ORDER BY total DESC
            """
        ).fetchall()
        chamados = con.execute("SELECT COUNT(*) AS total FROM chamados").fetchone()
        return {
            "intencoes": {linha["intencao"]: linha["total"] for linha in intencoes},
            "urgencias": {linha["urgencia"]: linha["total"] for linha in urgencias},
            "chamados": chamados["total"] if chamados else 0,
        }
    finally:
        con.close()
