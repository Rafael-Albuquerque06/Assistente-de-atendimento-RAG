"""Gera dados sintéticos da Loja Aurora.

Nada aqui é dado real de cliente. A semente fixa mantém os testes reproduzíveis.
"""

import argparse
import random
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

from app.config import CAMINHO_BANCO
from app.db import conectar, criar_banco

CIDADES = [
    ("São Paulo", "SP", "01310-100", "11"),
    ("Rio de Janeiro", "RJ", "22041-001", "21"),
    ("Belo Horizonte", "MG", "30130-009", "31"),
    ("Curitiba", "PR", "80020-310", "41"),
    ("Porto Alegre", "RS", "90010-150", "51"),
    ("Recife", "PE", "50030-230", "81"),
    ("Salvador", "BA", "40015-970", "71"),
    ("Fortaleza", "CE", "60165-081", "85"),
    ("Brasília", "DF", "70040-010", "61"),
    ("Campinas", "SP", "13010-111", "19"),
]

PRODUTOS = [
    ("Fone Bluetooth", 19990),
    ("Carregador USB-C", 8990),
    ("Teclado mecânico", 34990),
    ("Mouse sem fio", 12990),
    ("Caixa de som", 24990),
    ("Suporte para notebook", 7990),
    ("Webcam Full HD", 27990),
    ("Hub USB 4 portas", 10990),
]

STATUS = ["pago", "em_separacao", "enviado", "entregue", "atrasado", "cancelado"]
HOJE = date(2026, 11, 30)


def _telefone(ddd: str, rng: random.Random) -> str:
    return f"({ddd}) 9{rng.randint(1000, 9999)}-{rng.randint(1000, 9999)}"


def popular(
    caminho: Path | None = None,
    *,
    n_clientes: int = 10,
    n_pedidos: int = 30,
    semente: int = 42,
    sobrescrever: bool = True,
) -> Path:
    """Cria o banco e insere clientes e pedidos sintéticos."""
    destino = criar_banco(caminho, sobrescrever=sobrescrever)
    rng = random.Random(semente)
    fake = Faker("pt_BR")
    Faker.seed(semente)

    clientes = []
    for indice in range(1, n_clientes + 1):
        cidade, uf, cep, ddd = CIDADES[(indice - 1) % len(CIDADES)]
        email = fake.email().split("@")[0]
        clientes.append(
            (
                indice,
                fake.name(),
                fake.cpf(),
                f"{email}@example.com",
                _telefone(ddd, rng),
                cep,
                cidade,
                uf,
            )
        )

    pedidos = []
    for indice in range(1, n_pedidos + 1):
        cliente = clientes[rng.randrange(len(clientes))]
        produto, preco = PRODUTOS[rng.randrange(len(PRODUTOS))]
        status = rng.choices(STATUS, weights=[2, 2, 2, 5, 2, 1], k=1)[0]

        if status == "entregue":
            data_pedido = HOJE - timedelta(days=rng.randint(15, 60))
            entrega = data_pedido + timedelta(days=rng.randint(5, 10))
        elif status == "atrasado":
            data_pedido = HOJE - timedelta(days=rng.randint(20, 60))
            entrega = data_pedido + timedelta(days=rng.randint(5, 10))
        elif status == "enviado":
            data_pedido = HOJE - timedelta(days=rng.randint(3, 8))
            entrega = HOJE + timedelta(days=rng.randint(1, 5))
        elif status in {"pago", "em_separacao"}:
            data_pedido = HOJE - timedelta(days=rng.randint(0, 3))
            entrega = HOJE + timedelta(days=rng.randint(3, 10))
        else:
            data_pedido = HOJE - timedelta(days=rng.randint(1, 30))
            entrega = data_pedido + timedelta(days=rng.randint(5, 10))

        valor = int(preco * rng.uniform(0.9, 1.1))
        rastreio = f"BR{rng.randint(10**8, 10**9 - 1)}BR"
        pedidos.append(
            (
                indice,
                cliente[0],
                produto,
                valor,
                status,
                data_pedido.isoformat(),
                entrega.isoformat(),
                rastreio,
                cliente[5],
            )
        )

    con = conectar(destino)
    try:
        con.executemany(
            """
            INSERT INTO clientes (id, nome, cpf, email, telefone, cep, cidade, uf)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            clientes,
        )
        con.executemany(
            """
            INSERT INTO pedidos
                (id, cliente_id, produto, valor_centavos, status, data_pedido,
                 entrega_prevista, codigo_rastreio, cep_entrega)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            pedidos,
        )
        con.commit()
    finally:
        con.close()

    print(f"Banco criado em {destino}")
    print(f"  {len(clientes)} clientes, {len(pedidos)} pedidos")
    return destino


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera dados sintéticos da loja.")
    parser.add_argument("--if-missing", action="store_true", help="não faz nada se o banco existir")
    parser.add_argument("--forcar", action="store_true", help="recria o banco do zero")
    args = parser.parse_args()

    if args.if_missing and CAMINHO_BANCO.exists():
        print(f"Banco já existe: {CAMINHO_BANCO}")
        return

    if CAMINHO_BANCO.exists() and not args.forcar:
        print(f"Banco já existe: {CAMINHO_BANCO}. Use --forcar para recriar.")
        return

    popular(CAMINHO_BANCO, sobrescrever=True)


if __name__ == "__main__":
    main()
