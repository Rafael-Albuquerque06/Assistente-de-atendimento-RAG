"""API FastAPI da Aurora Atende."""

import logging
import sqlite3
from contextlib import ExitStack, asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.sqlite import SqliteSaver
from pydantic import BaseModel, Field

from app.agente import RespostaAtendimento, criar_agente, responder, texto_da_mensagem
from app.config import (
    CAMINHO_BANCO,
    CAMINHO_CHECKPOINTS,
    DIR_DADOS,
    RAIZ,
    obter_configuracoes,
)
from app.db import criar_banco, metricas, registrar_interacao
from app.deps import AgenteDep, CheckpointerDep
from app.seguranca import mascarar_pii

logger = logging.getLogger(__name__)

DIR_ESTATICOS = RAIZ / "app" / "static"
VERSAO = "1.0.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Abre o checkpointer e monta o agente uma vez por processo."""
    DIR_DADOS.mkdir(parents=True, exist_ok=True)
    if not CAMINHO_BANCO.exists():
        criar_banco()

    with ExitStack() as pilha:
        checkpointer = pilha.enter_context(SqliteSaver.from_conn_string(str(CAMINHO_CHECKPOINTS)))
        app.state.checkpointer = checkpointer
        if app.state.agente is None:
            if obter_configuracoes().google_api_key:
                app.state.agente = criar_agente(checkpointer)
            else:
                logger.warning(
                    "GOOGLE_API_KEY ausente: /chat fica indisponível até configurar o .env"
                )
        yield


class EntradaChat(BaseModel):
    sessao: str = Field(min_length=1, max_length=64)
    texto: str = Field(min_length=1, max_length=2000)


class SaidaChat(BaseModel):
    resposta: str
    protocolo: str | None = None
    fontes: list[str] = Field(default_factory=list)


class ItemHistorico(BaseModel):
    papel: str
    texto: str


def criar_app() -> FastAPI:
    app = FastAPI(
        title="Aurora Atende",
        description="Assistente de atendimento com RAG, SQL e ViaCEP.",
        version=VERSAO,
        lifespan=lifespan,
    )
    app.state.agente = None
    app.state.checkpointer = None
    app.mount("/static", StaticFiles(directory=DIR_ESTATICOS), name="static")

    @app.get("/", include_in_schema=False)
    def inicio():
        return FileResponse(DIR_ESTATICOS / "index.html")

    @app.get("/saude")
    def saude():
        return {"status": "ok", "versao": VERSAO}

    @app.post("/chat", response_model=SaidaChat)
    def chat(entrada: EntradaChat, agente: AgenteDep):
        try:
            resposta: RespostaAtendimento = responder(agente, entrada.sessao, entrada.texto)
        except Exception as exc:
            logger.exception("falha ao responder sessao=%s", entrada.sessao)
            raise HTTPException(
                status_code=503,
                detail="Não foi possível falar com o assistente agora.",
            ) from exc

        try:
            registrar_interacao(entrada.sessao, mascarar_pii(entrada.texto))
        except sqlite3.Error:
            logger.exception("falha ao registrar interacao sessao=%s", entrada.sessao)

        return SaidaChat(
            resposta=resposta.resposta,
            protocolo=resposta.protocolo,
            fontes=resposta.fontes,
        )

    @app.get("/sessoes/{sessao}/historico", response_model=list[ItemHistorico])
    def historico(sessao: str, agente: AgenteDep):
        estado = agente.get_state({"configurable": {"thread_id": sessao}})
        mensagens = estado.values.get("messages", []) if estado and estado.values else []
        itens = []
        for mensagem in mensagens:
            papel = getattr(mensagem, "type", "")
            if papel in {"human", "ai"}:
                itens.append(
                    ItemHistorico(
                        papel="cliente" if papel == "human" else "aurora",
                        texto=mascarar_pii(texto_da_mensagem(mensagem)),
                    )
                )
        return itens

    @app.delete("/sessoes/{sessao}")
    def apagar_sessao(sessao: str, checkpointer: CheckpointerDep):
        checkpointer.delete_thread(sessao)
        return {"ok": True, "sessao": sessao}

    @app.get("/metricas")
    def obter_metricas():
        try:
            return metricas()
        except sqlite3.Error as exc:
            raise HTTPException(status_code=503, detail="Métricas indisponíveis.") from exc

    return app


app = criar_app()
