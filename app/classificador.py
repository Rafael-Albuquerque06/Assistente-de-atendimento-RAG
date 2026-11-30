"""Classificação estruturada de uma mensagem de cliente."""

from functools import lru_cache
from typing import Literal

from langchain.chat_models import init_chat_model
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.config import obter_configuracoes
from app.seguranca import mascarar_pii

Intencao = Literal[
    "status_pedido",
    "troca_devolucao",
    "pagamento",
    "entrega",
    "duvida",
    "reclamacao",
    "cancelamento",
    "outro",
]
Urgencia = Literal["baixa", "media", "alta"]
Sentimento = Literal["positivo", "neutro", "negativo"]

PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Classifique a mensagem de um cliente de uma loja. "
            "Não invente dados ausentes; use null quando o pedido não for citado.",
        ),
        ("human", "{mensagem}"),
    ]
)


class Ticket(BaseModel):
    """Classificação de uma mensagem enviada por um cliente."""

    intencao: Intencao
    urgencia: Urgencia
    sentimento: Sentimento
    resumo: str = Field(description="Resumo da mensagem em até 15 palavras")
    pedido_id: str | None = Field(
        default=None,
        description="Número do pedido citado na mensagem, se houver",
    )


@lru_cache
def criar_classificador():
    configuracoes = obter_configuracoes()
    modelo = init_chat_model(
        configuracoes.modelo,
        temperature=0,
        timeout=30,
        max_retries=2,
    )
    return PROMPT | modelo.with_structured_output(Ticket)


def classificar(mensagem: str) -> Ticket:
    return criar_classificador().invoke({"mensagem": mascarar_pii(mensagem)})
