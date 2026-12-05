# Arquitetura

O RAG tem **três caminhos de dados**: indexar o material, responder perguntas e avaliar
as respostas. Todos passam por interfaces pequenas, para que cada peça possa ser trocada
sem quebrar as outras.

## Visão geral

```mermaid
flowchart LR
    subgraph Entrada
        D["assets/data/#lt;matéria#gt;/<br/>lei .txt · resumo .md<br/>aula .txt · apostila .pdf"]
    end
    subgraph Indexação
        L["loader + chunkers<br/>corte por estrutura"]
        I["incremental<br/>hash SHA-256"]
    end
    subgraph Armazenamento
        V[("vectors-local.db<br/>sqlite-vec")]
        R[("index_registry-local.db<br/>SQLite")]
    end
    subgraph Resposta
        RT["retriever<br/>top-3 + filtro"]
        C["cadeia LangChain<br/>prompt → LLM (Groq ou Gemini)"]
    end
    G(("embedding local<br/>multilingual-e5-large"))
    U(["Aluno"])

    D --> L --> I
    I -- "só o que mudou" --> G
    I --> V
    I --> R
    U -- pergunta --> RT
    RT --> V
    RT --> C
    C --> G
    C -- "resposta + citações" --> U
```

## Caminho 1 — Indexar (`python -m src.cli index` ou `watch`)

```mermaid
flowchart TD
    A["arquivo em assets/data/"] --> B{"tipo?"}
    B -- ".txt com 'Art.'" --> B1["chunk_law<br/>1 chunk por artigo"]
    B -- ".md" --> B2["chunk_notes<br/>1 chunk por ## seção"]
    B -- ".txt" --> B3["chunk_transcript<br/>1 chunk por parágrafo"]
    B -- ".pdf" --> B4["chunk_pdf<br/>1 chunk por página"]
    B1 & B2 & B3 & B4 --> C["Chunk: texto + metadados<br/>id = arquivo::referência"]
    C --> D{"compara com o registro:<br/>hash + data + modelo"}
    D -- "igual" --> E["ignora<br/>0 chamadas de API"]
    D -- "novo ou mudou" --> F["modelo local gera o embedding"]
    D -- "sumiu do arquivo" --> G["apaga do banco e do registro"]
    F --> H["1º grava em vectors-local.db"]
    H --> I["2º anota em index_registry-local.db"]
```

Por que gravar o registro **depois**? Se cair no meio, o registro fica com o estado antigo
e a próxima execução refaz o trabalho. Na ordem inversa, o registro diria "já indexado"
para algo que não está no banco, e o RAG responderia com texto velho sem ninguém saber.

## Caminho 2 — Perguntar (`python -m src.cli ask "..."`)

```mermaid
sequenceDiagram
    actor Aluno
    participant R as StudyRetriever
    participant V as vectors-local.db
    participant P as Prompt (answer.md)
    participant G as Embedding local

    Aluno->>R: "Quando usar crase?"
    R->>G: embedding da pergunta
    G-->>R: vetor
    R->>V: 3 vetores mais próximos (filtro por matéria opcional)
    V-->>R: trechos + distância
    alt nenhum trecho com distância ≤ limite do modelo (0,184)
        R-->>Aluno: "Não sei com base no material." (LLM nem é chamado)
    else há trechos relevantes
        R->>P: trechos entre #lt;trecho#gt; (dados, não ordens)
        P->>G: regras + trechos + pergunta
        G-->>Aluno: resposta + [## Crase — portugues/resumo.md]
    end
```

## Caminho 3 — Avaliar (`python -m src.cli eval`)

```mermaid
flowchart LR
    Q["config/eval/questions.jsonl<br/>30 perguntas + gabarito"] --> T["Caminho 2<br/>o RAG responde"]
    T --> J["Juiz (LLM)<br/>notas 1–5 em JSON:<br/>fidelidade · acerto · citação"]
    T --> O["Métrica objetiva<br/>a referência esperada<br/>está nas citações?"]
    J & O --> RP["assets/eval-report.md<br/>médias por matéria + 5 piores"]
    T -. "checkpoint a cada pergunta" .-> CK[("partial.jsonl")]
```

Duas réguas de propósito: se a nota do juiz e a métrica objetiva discordarem, desconfie do
juiz.

## As interfaces que seguram tudo

| Interface | Contrato | O que já trocamos por trás dela |
|---|---|---|
| `LLMClient` | `embed_documents`, `embed_query`, `generate` | Gemini ↔ embedding local (`LocalEmbedder`) ↔ `FakeLLM` nos testes |
| `VectorStore` | `upsert`, `search`, `delete`, `count` | Chroma → sqlite-vec (um arquivo de código alterado) |
| `BaseRetriever` | `invoke(pergunta) → documentos` | o nosso banco virou peça do LangChain |
| `Chunk` | `text`, `metadata`, `id` | lei, resumo, aula e PDF no mesmo formato |

## Sequência de uma pergunta

```text
SEQUÊNCIA: uma pergunta do começo ao fim (POST /ask)

 Navegador        API (FastAPI)        Retriever + sqlite-vec      LLM (Gemini/Groq)
     │                 │                         │                        │
     │ POST /ask ─────►│                         │                        │
     │                 │ chave? limite? teto?    │                        │
     │◄── 401/429/503 ─┤ (se barrar, para aqui)  │                        │
     │                 │ pergunta ──────────────►│                        │
     │                 │                         │ embedding local        │
     │                 │                         │ (texto não sai daqui)  │
     │                 │◄──── 3 trechos + dist. ─┤                        │
     │                 │ nenhum perto o bastante?│                        │
     │◄─ "não sei" ────┤ (sem chamar o LLM)      │                        │
     │                 │ prompt: regras + trechos (como dados) + pergunta►│
     │                 │◄──────────────────────── resposta com [Art. 5º] ─┤
     │                 │ citações montadas da busca, não do modelo        │
     │◄── 200 ─────────┤ resposta + citações + trecho original            │
```

## Onde está cada coisa

| Pasta/arquivo | Papel |
|---|---|
| `src/ingest/` | ler, cortar, calcular hash, sincronizar (`incremental.py`), monitorar pasta |
| `src/retrieval/store.py` | banco vetorial (sqlite-vec) |
| `src/llm_client.py` | ponte com o Gemini, com retentativa para 429/503 |
| `src/embeddings.py` | embedding local (padrão) e o limite do "não sei" calibrado por modelo |
| `src/lc/` | RAG com LangChain: retriever + cadeia LCEL + citações |
| `src/agents/` | roteador + agentes: explicador, gerador de questões e corretor |
| `src/memory/` | memória por usuário (SQLite) e reescrita de perguntas de continuação |
| `src/api/` | FastAPI: endpoints, chave de API, limite por chave/IP, demo pública e a página em `/` |
| `src/eval/` | LLM-as-a-Judge e relatório |
| `config/prompts/` | prompts versionados: um commit por ajuste |
| `tests/` | testes com LLM falso: rápidos, grátis e determinísticos |
