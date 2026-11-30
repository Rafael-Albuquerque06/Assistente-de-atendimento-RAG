"""Dependências do FastAPI.

Ficam em um módulo separado para os testes trocarem o agente sem chave de API.
"""

from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from langgraph.checkpoint.sqlite import SqliteSaver


def obter_agente(request: Request):
    agente = getattr(request.app.state, "agente", None)
    if agente is None:
        raise HTTPException(status_code=503, detail="Assistente indisponível.")
    return agente


def obter_checkpointer(request: Request):
    checkpointer = getattr(request.app.state, "checkpointer", None)
    if checkpointer is None:
        raise HTTPException(status_code=503, detail="Memória de conversa indisponível.")
    return checkpointer


AgenteDep = Annotated[Any, Depends(obter_agente)]
CheckpointerDep = Annotated[SqliteSaver, Depends(obter_checkpointer)]
