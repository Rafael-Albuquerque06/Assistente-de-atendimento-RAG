# Aurora Atende

Assistente de atendimento da **Loja Aurora**, uma loja fictícia de eletrônicos e casa.
Responde políticas com RAG, consulta pedidos em SQL, valida CEP no ViaCEP e abre
chamado para um humano quando o caso foge do script.

> **Qual é a dor real?** Atendimento repetitivo: a maior parte das mensagens é sobre
> prazo de troca, status de pedido e endereço. O assistente resolve o que é consulta
> e encaminha o que precisa de decisão humana, com protocolo e resumo do caso.

## O que ele faz

- **RAG** sobre 6 documentos de políticas (troca, entrega, pagamento, garantia, privacidade e atendimento).
- **SQL somente leitura** na tabela `pedidos`, com validação, conexão `mode=ro` e limite de 20 linhas.
- **ViaCEP** para validar endereço a partir do CEP.
- **Chamado humano** com protocolo `AUR-AAAAMMDD-XXXXXX` quando o cliente pede cancelamento, reembolso ou reclamação grave.
- **Memória por sessão** com checkpointer SQLite: o histórico sobrevive a restart.
- **Classificação em lote** das mensagens (intenção, urgência, sentimento) e endpoint de métricas.
- **Mascaramento de CPF, e-mail e telefone** antes de enviar ao modelo e antes de gravar log.
- **Bateria de segurança** com 21 casos determinísticos (injection, exfiltração, SQL e PII).

## Demo

A interface está em `app/static/` e é servida pelo próprio FastAPI, sem build e sem CDN.
Ela tem histórico por sessão, chips de exemplo, indicador de digitação e botão de nova conversa.

> Depois de rodar com a sua chave, salve um print em `docs/chat.png` e troque esta nota por
> `![Interface do chat](docs/chat.png)`. Um GIF de 15 segundos mostrando RAG + pedido + chamado
> vale mais que três parágrafos.

Perguntas para testar:

| Pergunta | Ferramenta esperada |
|---|---|
| "Qual o prazo de troca?" | RAG |
| "Meu pedido 3 está atrasado?" | SQL |
| "Qual o endereço do CEP 01310-100?" | ViaCEP |
| "Quero cancelar e falar com alguém." | chamado humano |

## Arquitetura

```
navegador (chat)
      │  POST /chat {sessao, texto}
      ▼
FastAPI ── mascara PII ── bloqueia injection ── create_agent
                                                    │
                          ┌─────────────────────────┼─────────────────────────┐
                          ▼                         ▼                         ▼
                   buscar_politicas          consultar_pedidos          consultar_cep
                     (Chroma/RAG)              (SQLite RO)                 (ViaCEP)
                          │                         │                         │
                          └─────────────────────────┼─────────────────────────┘
                                                    ▼
                                              abrir_chamado
                                               (SQLite)
                                                    │
                                    SqliteSaver (memória por thread_id)
```

### Defesas em camadas no SQL

1. A conexão abre com `file:...?mode=ro` e `PRAGMA query_only = ON` — o banco recusa escrita.
2. A validação aceita apenas um `SELECT`, sem `;`, sem comentários e sem palavras como `drop`, `update` e `attach`.
3. Um autorizador do SQLite só permite leitura da tabela `pedidos`, mesmo em `JOIN` ou vírgula.
4. A consulta roda com limite de tempo e devolve no máximo 20 linhas.
5. O retorno passa por mascaramento de PII antes de voltar ao modelo.

Nenhuma camada sozinha é suficiente; a ideia é que o atacante precise furar todas.

## Stack

| Camada | Escolha |
|---|---|
| LLM | Gemini via `langchain-google-genai` |
| Orquestração | LangChain 1.x (`create_agent`) |
| Memória | `SqliteSaver` (`langgraph-checkpoint-sqlite`) |
| Vetorial | Chroma local |
| Embeddings | Gemini (`gemini-embedding-001`) |
| Dados | SQLite + Faker `pt_BR` (dados 100% sintéticos) |
| API | FastAPI + Uvicorn |
| UI | HTML, CSS e JavaScript puros |
| Testes | pytest + `TestClient` + embeddings falsos |

## Como rodar

Pré-requisitos: Python 3.12, [uv](https://docs.astral.sh/uv/) e uma chave do
[Google AI Studio](https://aistudio.google.com/apikey).

```bash
# 1. dependências e dados sintéticos
make setup

# 2. configure a chave
cp .env.example .env
# edite .env e preencha GOOGLE_API_KEY

# 3. valide modelo e embeddings
.venv/bin/python -m scripts.check_setup

# 4. indexe as políticas
make index

# 5. suba a API e abra http://127.0.0.1:8000
make run
```

Sem a chave, a interface e o `/saude` funcionam, mas `/chat` responde `503`.
O modelo é configurável em `MODELO` (formato `provedor:modelo`); se o nome mudar,
`python -m scripts.check_setup` lista os modelos Gemini disponíveis para a sua chave.

### Docker

```bash
docker compose up --build
```

O container cria o banco e o índice na primeira subida. O estado é efêmero
(sem volume); para demonstração é suficiente.

## API

| Método | Rota | Para quê |
|---|---|---|
| `POST` | `/chat` | `{ "sessao": "...", "texto": "..." }` → resposta, protocolo e fontes |
| `GET` | `/sessoes/{sessao}/historico` | histórico da conversa (PII mascarada) |
| `DELETE` | `/sessoes/{sessao}` | apaga a memória da conversa |
| `GET` | `/metricas` | intenções, urgências e total de chamados |
| `GET` | `/saude` | healthcheck |
| `GET` | `/docs` | Swagger gerado pelo FastAPI |

## Decisões técnicas

- **Agente, não chain:** a sequência depende da pergunta (política, pedido, CEP ou chamado).
  Uma chain fixa chamaria o RAG até para um "oi".
- **Chroma local:** roda offline depois da indexação, persiste em pasta e não exige serviço externo.
- **Chunk de 800/120:** parágrafos de política cabem inteiros sem diluir a busca. O script
  `eval/experimento_chunks.py` compara 400, 800 e 1200 e grava o resultado.
- **SQL livre com quatro travas:** permite perguntas que eu não previ (atrasos por status, valores),
  mas a conexão é somente leitura, o autorizador limita a tabela `pedidos` e a validação é conservadora.
- **Memória em SQLite:** `InMemorySaver` perderia tudo no restart; o arquivo também deixa o
  histórico auditável.
- **PII mascarada na borda:** o modelo nunca vê CPF, e-mail ou telefone completos.
- **Embeddings via API:** mantém a instalação leve (sem PyTorch) e funciona na camada
  gratuita; se a cota apertar, dá para trocar por embeddings locais com
  `langchain-huggingface` e reindexar.
- **Embeddings falsos nos testes:** a suíte roda em ~2s, sem rede e sem chave.
- **Regra antes de LLM:** injection e comandos SQL perigosos são bloqueados por regex,
  porque são baratos, determinísticos e testáveis.

## Segurança e privacidade

| Risco | Mitigação |
|---|---|
| Prompt injection | Detecção determinística + prompt que trata documento como dado + tools com privilégio mínimo |
| SQL injection / escrita | `mode=ro`, `query_only`, autorizador do SQLite, validação de um único `SELECT`, tabela permitida e limite de linhas |
| Vazamento de PII | Mascaramento de CPF (com dígito verificador), e-mail e telefone antes do modelo e do log |
| Exfiltração entre clientes | Prompt proíbe dados de terceiros; o demo não tem autenticação (limitação declarada) |
| Chave vazada | `.env` no `.gitignore`, `.env.example` sem valores |
| Custo descontrolado | `recursion_limit`, `max_tokens` do provedor, limite de 20 linhas e cache do índice |

Rode a bateria local:

```bash
make security
```

## Resultados

| Métrica | Como medir | Resultado |
|---|---|---|
| Hit rate do RAG@4 | `python -m eval.avaliar_rag` | _preencher após rodar com a chave_ |
| Comparação de chunks | `python -m eval.experimento_chunks` | _preencher_ |
| Acurácia do classificador | `python -m eval.avaliar_classificador` | _preencher_ |
| Ataques bloqueados | `python -m eval.avaliar_seguranca` | **21/21 (100%)** |
| Testes | `make test` | **76 passando** |

Os números de RAG e classificação ficam em branco de propósito: só entram depois de
rodar com a chave. Métrica inventada não ajuda em entrevista.

## Testes e qualidade

```bash
make test     # pytest, sem rede
make lint     # ruff check + ruff format --check
make security # 21 casos de ataque
```

A suíte cobre o guard de SQL (incluindo `DROP`, `UPDATE`, `PRAGMA` e `ATTACH`), as tools,
o mascaramento de PII, a divisão de chunks, os endpoints e a configuração do agente.
O CI em `.github/workflows/ci.yml` roda lint, testes e a bateria de segurança em cada push.

## Limitações conhecidas

- **Sem autenticação:** o `cliente_id` não vem de um login. Em produção, a sessão autenticada
  definiria o cliente e o SQL seria filtrado por ele.
- **Detecção de injection é heurística:** cobre os casos do arquivo de ataques, não todos.
  A defesa principal continua sendo privilégio mínimo.
- **Índice acoplado ao modelo de embedding:** trocar `EMBEDDING_MODEL` exige `make index` com `--forcar`.
- **Dados sintéticos:** nenhum dado real de cliente é usado.
- **Docker sem volume:** banco, checkpoints e índice são recriados a cada container.

## Próximos passos

- Autenticação simples e filtro de pedidos por cliente na tool SQL.
- Busca híbrida (palavras-chave + vetor) e reranking.
- Avaliação da resposta final com um LLM juiz.
- Canal de Telegram reaproveitando o mesmo agente.
- Métricas de latência e custo por sessão.

## Estrutura

```
app/            API, agente, tools, RAG, segurança e UI
data/politicas/ documentos markdown usados no RAG
data/loja.db    banco sintético (gerado, fora do Git)
eval/           casos e scripts de avaliação
scripts/        seed, indexação, CLI e classificação em lote
tests/          pytest (76 testes, sem rede)
docs/           imagens do README e material local (o PDF do guia fica fora do Git)
```
