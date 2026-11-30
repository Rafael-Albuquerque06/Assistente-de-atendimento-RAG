"""Indexação e busca dos documentos de políticas (RAG)."""

import logging
from functools import lru_cache

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from app.config import DIR_CHROMA, DIR_POLITICAS, obter_configuracoes

logger = logging.getLogger(__name__)

COLECAO = "politicas"
TAMANHO_CHUNK = 800
SOBREPOSICAO = 120
LIMITE_CONTEXTO = 4000


def dividir_documentos(
    texto: str,
    fonte: str,
    *,
    tamanho: int = TAMANHO_CHUNK,
    sobreposicao: int = SOBREPOSICAO,
) -> list[Document]:
    """Divide um markdown em chunks, guardando fonte e seção na metadata."""
    divisor_cabecalho = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("#", "titulo"), ("##", "secao")],
        strip_headers=False,
    )
    secoes = divisor_cabecalho.split_text(texto)

    divisor = RecursiveCharacterTextSplitter(
        chunk_size=tamanho,
        chunk_overlap=sobreposicao,
    )
    chunks = divisor.split_documents(secoes)
    for chunk in chunks:
        chunk.metadata["fonte"] = fonte
    return chunks


def carregar_politicas() -> list[Document]:
    """Lê todos os markdown de data/politicas."""
    documentos: list[Document] = []
    for arquivo in sorted(DIR_POLITICAS.glob("*.md")):
        texto = arquivo.read_text(encoding="utf-8")
        documentos.extend(dividir_documentos(texto, arquivo.stem))
    return documentos


def criar_embeddings() -> GoogleGenerativeAIEmbeddings:
    config = obter_configuracoes()
    if not config.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY não configurada. Copie .env.example para .env.")
    return GoogleGenerativeAIEmbeddings(
        model=config.embedding_model,
        api_key=config.google_api_key,
    )


def _banco() -> Chroma:
    return Chroma(
        collection_name=COLECAO,
        embedding_function=criar_embeddings(),
        persist_directory=str(DIR_CHROMA),
    )


@lru_cache
def _banco_cache() -> Chroma:
    """Uma instância por processo: abrir o Chroma a cada pergunta é caro."""
    return _banco()


def indice_existe() -> bool:
    if not DIR_CHROMA.exists():
        return False
    banco = _banco_cache()
    return bool(banco.get(limit=1)["ids"])


def indexar_politicas(*, forcar: bool = False) -> int:
    """Cria o índice no Chroma e devolve quantos chunks foram gravados."""
    banco = _banco_cache()
    if not forcar and banco.get(limit=1)["ids"]:
        logger.info("índice já existe; nada a fazer")
        return 0

    if banco.get(limit=1)["ids"]:
        banco.delete_collection()

    documentos = carregar_politicas()
    if not documentos:
        raise RuntimeError(f"Nenhum documento .md encontrado em {DIR_POLITICAS}")

    Chroma.from_documents(
        documents=documentos,
        embedding=criar_embeddings(),
        collection_name=COLECAO,
        persist_directory=str(DIR_CHROMA),
    )
    _banco_cache.cache_clear()
    return len(documentos)


def buscar(consulta: str, k: int = 4) -> list[Document]:
    return _banco_cache().similarity_search(consulta, k=k)


def formatar_documentos(documentos: list[Document], limite: int = LIMITE_CONTEXTO) -> str:
    """Formata os chunks com a fonte para o modelo poder citar."""
    blocos = []
    for doc in documentos:
        fonte = doc.metadata.get("fonte", "desconhecida")
        secao = doc.metadata.get("secao", "")
        cabecalho = f"[{fonte} §{secao}]" if secao else f"[{fonte}]"
        blocos.append(f"{cabecalho}\n{doc.page_content.strip()}")
    return "\n\n".join(blocos)[:limite]
