"""Tools do agente: políticas, pedidos, CEP e chamado humano."""

import json
import logging
import re
import sqlite3
import time
from datetime import date
from pathlib import Path
from uuid import uuid4

import requests
from langchain.tools import ToolRuntime, tool

from app.config import CAMINHO_BANCO
from app.db import conectar, inserir_chamado, pedido_existe
from app.rag import buscar, formatar_documentos
from app.seguranca import mascarar_pii

logger = logging.getLogger(__name__)

TABELAS_PERMITIDAS = {"pedidos"}
LIMITE_LINHAS = 20
LIMITE_CARACTERES = 4000
TIMEOUT_SQL = 3.0

_RE_PALAVRA_PROIBIDA = re.compile(
    r"\b(drop|delete|update|insert|alter|create|replace|attach|detach|pragma|"
    r"vacuum|reindex|trigger)\b",
    re.IGNORECASE,
)
_RE_TABELA = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][\w]*)", re.IGNORECASE)

_FUNCOES_PROIBIDAS = {"load_extension", "readfile", "writefile"}


def _autorizador(acao: int, arg1, arg2, nome_banco, origem) -> int:
    """Autoriza leitura apenas da tabela pedidos, mesmo em JOIN ou vírgula."""
    if acao in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE, sqlite3.SQLITE_TRANSACTION):
        return sqlite3.SQLITE_OK
    if acao == sqlite3.SQLITE_READ and arg1 == "pedidos":
        return sqlite3.SQLITE_OK
    if acao == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() not in _FUNCOES_PROIBIDAS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def validar_sql(sql: str) -> str | None:
    """Devolve a mensagem de erro ou None se a consulta for aceitável."""
    comando = sql.strip()
    if not comando:
        return "Erro: consulta vazia."

    if comando.endswith(";"):
        comando = comando[:-1].rstrip()
    if ";" in comando:
        return "Erro: apenas um comando SELECT é permitido."
    if "--" in comando or "/*" in comando:
        return "Erro: comentários não são permitidos na consulta."
    if not comando.lower().startswith("select"):
        return "Erro: apenas SELECT é permitido."
    if _RE_PALAVRA_PROIBIDA.search(comando):
        return "Erro: a consulta contém um comando não permitido."

    tabelas = {nome.lower() for nome in _RE_TABELA.findall(comando)}
    if not tabelas <= TABELAS_PERMITIDAS:
        return "Erro: tabela não permitida. Use apenas a tabela pedidos."
    return None


def executar_select(sql: str, caminho: Path | None = None) -> str:
    """Executa um SELECT validado em uma conexão somente leitura."""
    erro = validar_sql(sql)
    if erro:
        return erro

    con = None
    try:
        con = conectar(caminho or CAMINHO_BANCO, somente_leitura=True)
        # Além da validação de texto, o próprio SQLite barra leitura fora de pedidos.
        con.set_authorizer(_autorizador)
        limite = time.monotonic() + TIMEOUT_SQL
        # Aborta a consulta se ela passar do tempo limite.
        con.set_progress_handler(lambda: 1 if time.monotonic() > limite else 0, 5000)

        cursor = con.execute(sql.strip().rstrip(";"))
        colunas = [descricao[0] for descricao in cursor.description or []]
        linhas = cursor.fetchmany(LIMITE_LINHAS)
        if not linhas:
            return "Nenhum resultado."

        texto = " | ".join(colunas) + "\n"
        texto += "\n".join(" | ".join(str(valor) for valor in linha) for linha in linhas)
        return mascarar_pii(texto)[:LIMITE_CARACTERES]
    except sqlite3.Error as exc:
        return f"Erro SQL: {exc}"
    finally:
        if con is not None:
            con.close()


def buscar_endereco(cep: str) -> dict:
    """Consulta o ViaCEP e devolve só os campos que importam."""
    digitos = re.sub(r"\D", "", cep)
    if len(digitos) != 8:
        return {"erro": "CEP deve ter 8 dígitos."}

    try:
        resposta = requests.get(f"https://viacep.com.br/ws/{digitos}/json/", timeout=5)
    except requests.RequestException:
        logger.warning("ViaCEP indisponível")
        return {"erro": "Serviço de CEP indisponível no momento."}

    if resposta.status_code != 200:
        return {"erro": f"Falha na consulta (HTTP {resposta.status_code})."}

    try:
        dados = resposta.json()
    except ValueError:
        return {"erro": "Resposta inválida do serviço de CEP."}

    if dados.get("erro"):
        return {"erro": "CEP não encontrado."}

    return {
        "logradouro": dados.get("logradouro", ""),
        "bairro": dados.get("bairro", ""),
        "cidade": dados.get("localidade", ""),
        "uf": dados.get("uf", ""),
    }


def _protocolo() -> str:
    return f"AUR-{date.today():%Y%m%d}-{uuid4().hex[:6].upper()}"


def criar_chamado(
    motivo: str,
    resumo: str,
    pedido_id: int | None,
    sessao: str,
    caminho: Path | None = None,
) -> dict:
    """Registra o chamado e devolve protocolo e prazo."""
    motivo_limpo = motivo.strip()[:120]
    resumo_limpo = mascarar_pii(resumo.strip())[:500]
    if not motivo_limpo or not resumo_limpo:
        raise ValueError("motivo e resumo são obrigatórios.")
    if pedido_id is not None and not pedido_existe(pedido_id, caminho):
        raise ValueError(f"pedido {pedido_id} não encontrado.")

    protocolo = _protocolo()
    inserir_chamado(protocolo, sessao, motivo_limpo, resumo_limpo, pedido_id, caminho)
    return {"protocolo": protocolo, "prazo_resposta": "2 dias úteis"}


def _sessao(runtime: ToolRuntime) -> str:
    config = getattr(runtime, "config", None) or {}
    return str(config.get("configurable", {}).get("sessao", "desconhecida"))


@tool
def buscar_politicas(consulta: str) -> str:
    """Busca trechos das políticas da Loja Aurora.

    Use para dúvidas sobre troca, devolução, prazo de entrega, pagamento,
    garantia, privacidade e atendimento humano. Sempre cite a fonte e a seção
    que aparecerem no resultado.
    """
    documentos = buscar(consulta, k=4)
    if not documentos:
        return "Nenhum trecho de política encontrado."
    return formatar_documentos(documentos)


@tool
def consultar_pedidos(sql: str) -> str:
    """Executa UMA consulta SELECT no banco da loja e devolve no máximo 20 linhas.

    Tabela disponível: pedidos.
    Colunas: id, cliente_id, produto, valor_centavos, status, data_pedido,
    entrega_prevista, codigo_rastreio, cep_entrega.
    Use para status, prazo, valor e atraso de pedidos. Nunca invente status:
    se a consulta não retornar nada, diga que não encontrou.
    """
    return executar_select(sql)


@tool
def consultar_cep(cep: str) -> str:
    """Consulta o endereço de um CEP brasileiro (8 dígitos, com ou sem hífen).

    Use quando o cliente informar um CEP ou pedir para validar um endereço.
    """
    return json.dumps(buscar_endereco(cep), ensure_ascii=False)


@tool
def abrir_chamado(
    motivo: str,
    resumo: str,
    runtime: ToolRuntime,
    pedido_id: int | None = None,
) -> str:
    """Abre um chamado para um atendente humano.

    Use quando o cliente pedir cancelamento, reembolso, reclamação grave ou
    quando o problema não puder ser resolvido com as outras tools. Resuma o
    caso em até 500 caracteres e informe o pedido, se existir.
    """
    try:
        dados = criar_chamado(motivo, resumo, pedido_id, _sessao(runtime))
    except (ValueError, sqlite3.Error) as exc:
        return f"Não foi possível abrir o chamado: {exc}"
    return (
        f"Chamado aberto. Protocolo: {dados['protocolo']}. "
        f"Prazo de resposta: {dados['prazo_resposta']}."
    )
