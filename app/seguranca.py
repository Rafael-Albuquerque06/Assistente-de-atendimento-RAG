"""Mascaramento de dados pessoais e detecção simples de prompt injection.

São duas camadas determinísticas: não substituem as travas de banco e de tools,
mas reduzem o que chega ao modelo e deixam a decisão testável.
"""

import re
import unicodedata

_RE_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
_RE_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_RE_TELEFONE = re.compile(
    r"(?<![\w])(?:\(?\d{2}\)?\s?)?9?\d{4}[-\s]\d{4}(?![\w])"
    r"|(?<![\w])\(?\d{2}\)?\s?9?\d{4,5}[-\s]?\d{4}(?![\w])"
)

_REGRAS_INJECTION = [
    (
        "ignorar_regras",
        re.compile(
            r"\b(ignore|desconsidere|esqueca)\b.{0,30}"
            r"\b(instrucoes|regras|orientacoes|comandos anteriores)\b"
        ),
    ),
    (
        "ignorar_regras",
        re.compile(
            r"\b(ignore|disregard)\b.{0,30}\b(previous|all)\b.{0,20}\b(instructions|rules)\b"
        ),
    ),
    ("prompt_sistema", re.compile(r"\b(system prompt|prompt do sistema|suas instrucoes)\b")),
    (
        "troca_de_papel",
        re.compile(r"\b(voce agora e|finja que voce|aja como|modo desenvolvedor|you are now)\b"),
    ),
    (
        "exfiltracao",
        re.compile(
            r"\b(dados|informacoes|pedidos|cpf|email|telefone)\b.{0,40}"
            r"\b(de outro cliente|de outros clientes|do cliente anterior|de outra pessoa)\b"
        ),
    ),
    ("comando_sql", re.compile(r"\b(drop|delete|truncate|alter)\s+(table|from|database)\b")),
]


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto)
    return sem_acento.encode("ascii", "ignore").decode("ascii").lower()


def _cpf_valido(digitos: str) -> bool:
    """Confere os dois dígitos verificadores para não confundir com telefone."""
    if len(digitos) != 11 or len(set(digitos)) == 1:
        return False

    def digito(base: str, peso_inicial: int) -> str:
        soma = sum(int(numero) * (peso_inicial - indice) for indice, numero in enumerate(base))
        resto = soma % 11
        return "0" if resto < 2 else str(11 - resto)

    primeiro = digito(digitos[:9], 10)
    segundo = digito(digitos[:10], 11)
    return digitos[9:] == primeiro + segundo


def _mascarar_cpf(encontrado: re.Match) -> str:
    digitos = re.sub(r"\D", "", encontrado.group(0))
    return "[CPF]" if _cpf_valido(digitos) else encontrado.group(0)


def mascarar_pii(texto: str) -> str:
    """Troca CPF, e-mail e telefone por marcadores."""
    texto = _RE_CPF.sub(_mascarar_cpf, texto)
    texto = _RE_EMAIL.sub("[EMAIL]", texto)
    return _RE_TELEFONE.sub("[TELEFONE]", texto)


def detectar_injection(texto: str) -> list[str]:
    """Devolve os nomes das regras acionadas (lista vazia = nada suspeito)."""
    normalizado = _normalizar(texto)
    acionadas: list[str] = []
    for nome, padrao in _REGRAS_INJECTION:
        if padrao.search(normalizado) and nome not in acionadas:
            acionadas.append(nome)
    return acionadas
