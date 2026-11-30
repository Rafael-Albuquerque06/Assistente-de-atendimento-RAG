"""Teste de fumaça: chave, modelo e embeddings."""

import sys

from langchain.chat_models import init_chat_model

from app.agente import texto_da_mensagem
from app.config import obter_configuracoes
from app.rag import criar_embeddings


def listar_modelos(api_key: str) -> None:
    try:
        from google import genai

        cliente = genai.Client(api_key=api_key)
        nomes = [
            modelo.name
            for modelo in cliente.models.list()
            if "gemini" in getattr(modelo, "name", "").lower()
        ]
    except Exception as exc:  # a listagem é só uma ajuda; não deve derrubar o script
        print(f"Não consegui listar os modelos: {exc}")
        return

    if not nomes:
        print("Nenhum modelo Gemini apareceu na listagem.")
        return

    print("Modelos Gemini disponíveis para esta chave:")
    for nome in nomes[:30]:
        print(f"  - {nome}")


def main() -> int:
    configuracoes = obter_configuracoes()
    if not configuracoes.google_api_key:
        print("GOOGLE_API_KEY ausente.")
        print("Copie .env.example para .env e cole a chave do Google AI Studio.")
        return 1

    print(f"Modelo configurado: {configuracoes.modelo}")
    try:
        modelo = init_chat_model(
            configuracoes.modelo,
            temperature=0,
            timeout=30,
        )
        resposta = modelo.invoke("Responda apenas: funcionou?")
        print(f"Resposta do modelo: {texto_da_mensagem(resposta)}")
        if getattr(resposta, "usage_metadata", None):
            print(f"Tokens: {resposta.usage_metadata}")
    except Exception as exc:
        print(f"Falha ao chamar o modelo: {exc}")
        listar_modelos(configuracoes.google_api_key)
        return 1

    try:
        vetor = criar_embeddings().embed_query("teste de embeddings")
        print(f"Embeddings ok: {len(vetor)} dimensões ({configuracoes.embedding_model})")
    except Exception as exc:
        print(f"Falha nos embeddings: {exc}")
        return 1

    print("\nTudo pronto. Rode: make seed && make index && make run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
