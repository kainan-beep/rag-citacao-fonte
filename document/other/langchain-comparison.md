# Indexação incremental: a nossa × a Indexing API do LangChain

Conferido em 2026-12-03 com `langchain-core 1.9.0`. As linhas de **comportamento** (da 1ª execução até o banco recriado) são verificadas por
testes em [tests/test_langchain_indexing_api.py](../../tests/test_langchain_indexing_api.py),
que rodam o `index()` de verdade nos mesmos cenários da etapa 2. As linhas de hash,
registro e requisitos vêm do aviso emitido pelo LangChain e da inspeção do código instalado.

| Cenário | Nosso (`src/ingest/incremental.py`) | LangChain `index(cleanup="incremental")` |
|---|---|---|
| 1ª execução | 3 inseridos | 3 adicionados |
| Nada mudou | 3 ignorados, 0 embeddings | 3 ignorados, 0 embeddings |
| Editei 1 artigo | **1 atualizado**, 2 ignorados | **1 adicionado + 1 apagado**, 2 ignorados |
| Mudou só a `version_date` | 3 atualizados | 3 adicionados + 3 apagados |
| Arquivo apagado do disco | **removido automaticamente** | **continua no banco**; precisa de `cleanup="full"` |
| Trocou o modelo de embedding | reindexa tudo (modelo fica no registro) | **não percebe**: tudo "ignorado", vetores do modelo antigo continuam no banco |
| Banco vetorial apagado/recriado | percebe e reindexa (confere registro × banco) | não percebe: registro diz "já indexado" |
| Algoritmo de hash | SHA-256 | **SHA-1 por padrão** (o próprio LangChain avisa que não resiste a colisões; dá para trocar com `key_encoder`) |
| Registro persistente | SQLite, sem dependência extra | `InMemoryRecordManager` (perde tudo ao fechar) ou `SQLRecordManager`, que exige SQLAlchemy e mora no `langchain-classic` |
| Exige do banco vetorial | `upsert`, `delete`, `search` | `add_documents` com ids **e** `delete` |

## Por que a integração SQLiteVec do LangChain não serviu

Em `langchain-community 0.4.2`:
- o pacote `langchain-community` está sendo **descontinuado** (aviso emitido pelo próprio pacote);
- `SQLiteVec` **não implementa `delete()`**, então não funciona com a limpeza do `index()`;
- ignora os ids passados (usa o rowid do SQLite) e não filtra por metadados.

Por isso a etapa 3 usa do LangChain o que é mantido e agrega valor (`langchain-core`:
`Document`, `BaseRetriever`, `ChatPromptTemplate`, LCEL; `langchain-google-genai`: chat do
Gemini) e mantém o nosso banco vetorial por baixo, exposto como um `BaseRetriever`.

## Quando eu usaria o `index()` do LangChain

- Protótipo rápido, com um vector store que suporte `delete` e um time que já usa LangChain.
- Quando não importa a diferença entre "atualizado" e "apagado + adicionado".

## Por que mantive o nosso

- **ID estável** (`arquivo::Art. 5º`): o log diz exatamente o que mudou ("1 atualizado").
- **Limpeza de arquivo apagado** sem precisar lembrar do modo `full`.
- **Modelo de embedding e integridade do banco** fazem parte da comparação: falhas que no
  `index()` passariam em silêncio.
- **Sem dependências extras** (SQLAlchemy, pacotes em descontinuação).
