"""Configuração central do projeto.

Tudo que muda entre ambientes (modelo, chave, caminhos) fica aqui.
"""

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ = Path(__file__).resolve().parent.parent
DIR_DADOS = RAIZ / "data"
DIR_POLITICAS = DIR_DADOS / "politicas"
DIR_CHROMA = RAIZ / "chroma_db"
CAMINHO_BANCO = DIR_DADOS / "loja.db"
CAMINHO_CHECKPOINTS = DIR_DADOS / "checkpoints.db"

# Carrega o .env cedo para que as bibliotecas (Google, LangSmith) vejam as variáveis.
load_dotenv(RAIZ / ".env")


class Configuracoes(BaseSettings):
    """Variáveis de ambiente com valores padrão seguros para estudo."""

    model_config = SettingsConfigDict(
        env_file=RAIZ / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    modelo: str = "google_genai:gemini-2.5-flash"
    embedding_model: str = "gemini-embedding-001"
    temperatura: float = 0.0
    google_api_key: str | None = None
    limite_recursao: int = 12


@lru_cache
def obter_configuracoes() -> Configuracoes:
    """Devolve a configuração uma vez por processo."""
    return Configuracoes()
