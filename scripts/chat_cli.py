"""Conversa com o agente pelo terminal, mantendo memória por sessão."""

from langgraph.checkpoint.sqlite import SqliteSaver

from app.agente import criar_agente, responder
from app.config import CAMINHO_BANCO, CAMINHO_CHECKPOINTS, obter_configuracoes
from app.db import criar_banco


def main() -> int:
    if not obter_configuracoes().google_api_key:
        print("GOOGLE_API_KEY ausente. Copie .env.example para .env e preencha a chave.")
        return 1

    if not CAMINHO_BANCO.exists():
        criar_banco()

    with SqliteSaver.from_conn_string(str(CAMINHO_CHECKPOINTS)) as checkpointer:
        agente = criar_agente(checkpointer)
        print("Aurora Atende — digite 'sair' para encerrar.")
        print("Sessão: cli\n")

        while True:
            texto = input("Você: ").strip()
            if texto.lower() in {"sair", "exit"}:
                break
            if not texto:
                continue

            resposta = responder(agente, "cli", texto)
            print(f"Aurora: {resposta.resposta}")
            if resposta.protocolo:
                print(f"Protocolo: {resposta.protocolo}")
            print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
