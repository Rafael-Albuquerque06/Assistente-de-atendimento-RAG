from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from app.rag import carregar_politicas, dividir_documentos, formatar_documentos

MARKDOWN = """# Política de teste

## 1. Troca

O prazo de troca é de 30 dias.

## 2. Entrega

O prazo de entrega é de 7 dias.
"""


class EmbeddingFixo(Embeddings):
    """Embedding determinístico para testar a busca sem chamar API."""

    def embed_documents(self, textos):
        return [[1.0, 0.0] if "troca" in texto.lower() else [0.0, 1.0] for texto in textos]

    def embed_query(self, texto):
        return [1.0, 0.0] if "troca" in texto.lower() else [0.0, 1.0]


def test_dividir_documentos_guarda_fonte_e_secao():
    chunks = dividir_documentos(MARKDOWN, "politica_teste", tamanho=200, sobreposicao=20)

    assert chunks
    assert all(chunk.metadata["fonte"] == "politica_teste" for chunk in chunks)
    secoes = {chunk.metadata.get("secao") for chunk in chunks}
    assert any("Troca" in (secao or "") for secao in secoes)


def test_formatar_documentos_cita_fonte_e_secao():
    documentos = [
        Document(
            page_content="O prazo é de 30 dias.",
            metadata={"fonte": "trocas_e_devolucoes", "secao": "2. Troca por defeito"},
        )
    ]

    texto = formatar_documentos(documentos)
    assert "[trocas_e_devolucoes §2. Troca por defeito]" in texto
    assert "30 dias" in texto


def test_formatar_documentos_respeita_limite():
    documentos = [Document(page_content="x" * 100, metadata={"fonte": "teste"})]
    assert len(formatar_documentos(documentos, limite=50)) == 50


def test_busca_encontra_secao_certa(tmp_path):
    documentos = dividir_documentos(MARKDOWN, "politica_teste", tamanho=200, sobreposicao=20)
    banco = Chroma.from_documents(
        documents=documentos,
        embedding=EmbeddingFixo(),
        collection_name="teste",
        persist_directory=str(tmp_path / "chroma"),
    )

    resultados = banco.similarity_search("qual o prazo de troca?", k=1)

    assert resultados[0].metadata["secao"] == "1. Troca"
    assert "[politica_teste §1. Troca]" in formatar_documentos(resultados)


def test_carregar_politicas_reais():
    documentos = carregar_politicas()
    fontes = {documento.metadata["fonte"] for documento in documentos}

    assert len(documentos) > 10
    assert "trocas_e_devolucoes" in fontes
    assert "atendimento_humano" in fontes
    assert all(documento.page_content.strip() for documento in documentos)


def test_indexar_politicas_com_embedding_falso(tmp_path, monkeypatch):
    import app.rag as rag

    monkeypatch.setattr(rag, "DIR_CHROMA", tmp_path / "chroma")
    monkeypatch.setattr(rag, "criar_embeddings", lambda: EmbeddingFixo())
    rag._banco_cache.cache_clear()

    try:
        quantidade = rag.indexar_politicas(forcar=True)
        assert quantidade > 0
        assert rag.indice_existe()
        assert rag.buscar("prazo de troca", k=3)
        assert rag.indexar_politicas() == 0
    finally:
        rag._banco_cache.cache_clear()


def test_diretorio_de_politicas_existe():
    assert (Path(__file__).parents[1] / "data" / "politicas").is_dir()
