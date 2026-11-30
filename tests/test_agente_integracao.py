"""Teste do laço do agente sem chamar a API, usando um modelo falso."""

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

from app.agente import criar_agente, responder
from app.db import conectar


class ModeloFalso(BaseChatModel):
    """Devolve uma chamada de tool na primeira vez e a resposta final depois."""

    respostas: list[AIMessage]
    indice: int = 0

    @property
    def _llm_type(self) -> str:
        return "modelo-falso"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        resposta = self.respostas[min(self.indice, len(self.respostas) - 1)]
        self.indice += 1
        return ChatResult(generations=[ChatGeneration(message=resposta)])


def test_agente_executa_tool_e_usa_contexto(banco):
    modelo = ModeloFalso(
        respostas=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "abrir_chamado",
                        "args": {
                            "motivo": "reembolso",
                            "resumo": "cliente pediu reembolso do pedido 1",
                            "pedido_id": 1,
                        },
                        "id": "call_1",
                        "type": "tool_call",
                    }
                ],
            ),
            AIMessage(content="Chamado aberto. Protocolo: AUR-20261130-ABC123."),
        ]
    )
    agente = criar_agente(checkpointer=InMemorySaver(), modelo=modelo)

    resposta = responder(agente, "sessao-integracao", "quero reembolso")

    assert resposta.resposta == "Chamado aberto. Protocolo: AUR-20261130-ABC123."
    assert resposta.protocolo == "AUR-20261130-ABC123"

    con = conectar(banco)
    try:
        linha = con.execute("select sessao, motivo from chamados where pedido_id = 1").fetchone()
    finally:
        con.close()

    assert linha["sessao"] == "sessao-integracao"
    assert linha["motivo"] == "reembolso"
