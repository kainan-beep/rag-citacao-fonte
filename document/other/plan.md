# Plano do projeto — RAG de Estudos para Concursos, com indexação incremental

RAG para quem estuda para concurso: responde sobre o **material de estudo do aluno**
(leis, resumos, transcrições de aula e PDFs, de qualquer matéria), **sempre citando a fonte**.
Escopo decidido em [decisions/0002-escopo.md](../decisions/0002-escopo.md).

## Requisitos da vaga × projeto

| Requisito | Como o projeto demonstra |
|---|---|
| RAG com várias fontes (PDFs + transcrições) | Leis, resumos (.md), transcrições (.txt) e PDFs, em várias matérias |
| Indexação que se atualiza sozinha | Indexação incremental com SHA-256 + watchdog (etapa 2) |
| LLM-as-a-Judge | 30 perguntas com gabarito, de várias matérias, + juiz com nota 1–5 |
| Memória de conversa | RAG lembra erros e o que já foi estudado, por matéria |
| Vários agentes + roteador | Explicador, gerador de questões, corretor |
| Banco vetorial | sqlite-vec local (embutido, sem servidor) |
| APIs e contratos | FastAPI + Pydantic (`/docs`) |
| Prompt engineering | Prompts versionados em `config/prompts/`, um commit por ajuste |
| Qualidade de engenharia | TDD, CI em todo commit, lint, auditoria de segurança |

## Dados

Material de demonstração (no repositório, só fontes livres):

| Matéria | Tipo | Fonte | Chunker |
|---|---|---|---|
| Direito Constitucional | `law` | CF arts. 1º–6º (Planalto) | por artigo |
| Português | `notes` | resumo sintético escrito para o projeto (.md) | por título (`##`) |
| Informática | `transcript` | "aula" sintética escrita para o projeto (.txt) | por parágrafo |
| (etapa 3) qualquer | `pdf` | PDF livre (lei, material CC) | por página |

- O nome da pasta em `assets/data/` é a matéria (`subject`).
- Material com direito autoral só em `assets/data/private/` (ignorado pelo Git).
- Metadados por chunk: `source`, `subject`, `doc_type`, `reference`, `version_date`, `content_hash`.

## Etapas

Cada etapa termina com: código funcionando + testes + `scripts/check.ps1` verde + commit + tag + 3 perguntas.

### Etapa 0 — Fundação e qualidade ✅ (`v0.0-fundacao`)

### Etapa 1 — RAG simples, sem framework ✅ (`v0.1-rag-simples`)
- Duas fontes de tipos diferentes: CF arts. 1º–6º (**por artigo**) e um resumo de português (**por título**).
- Um chunker por tipo, todos devolvendo o mesmo formato `Chunk(text, metadata)`.
- Embeddings → banco vetorial → top-k=3.
- Prompt: responder só com os trechos; senão "não sei"; citar a fonte (`reference` + `source`).
- Pronto quando:
  - "quais são os fundamentos da República?" cita o art. 1º;
  - uma pergunta de português cita a seção certa do resumo.
- Testes: cada chunker separa as partes certas; pergunta fora do material → "não sei".

### Etapa 2 — Indexação incremental + monitor ✅ (`v0.2-incremental`)
- SHA-256 do texto normalizado; registro SQLite `(chunk_id, source, content_hash, version_date, indexed_at)`.
- Novo → insere; mudou → troca; igual → nada; sumiu → apaga.
- watchdog em `assets/data/`. Registro só atualiza **depois** do banco vetorial confirmar (idempotente).
- Log: inseridos / atualizados / ignorados / removidos.
- Pronto: editar uma seção do resumo → próxima pergunta usa texto novo; log "1 atualizado, N ignorados".
- Testes: novo, edição, igual (0 embeddings), remoção, falha no meio.

### Etapa 3 — LangChain + PDFs + transcrições ✅ (`v0.3-langchain`)
- Refazer etapa 1 com loaders/splitter/vector store/retriever.
- Adicionar PDF (chunk por página) e transcrição de informática.
- Comparar com Indexing API (`index()` + `RecordManager`, `cleanup="incremental"`) no README.
- Filtro opcional por matéria na busca (metadado `subject`).
- Resposta com lista de citações (`subject`, `reference`, `source`).
- Pronto: uma pergunta usa trechos de duas fontes e mostra as duas citações.

### Etapa 4 — LLM-as-a-Judge ✅ (`v0.4-eval`)
- `config/eval/questions.jsonl`: 30 × `{question, subject, expected_answer, expected_reference}`, das 3 matérias.
- Notas 1–5: fidelidade, acerto, citação (JSON). Relatório com médias **por matéria** + 5 piores.
- Conferir 5 notas à mão e registrar concordância.

### Etapa 5 — Memória ✅ (`v0.5-memoria`)
- Histórico recente + resumo de estudados/errados por usuário (fictício) e por matéria.
- Ex.: "você errou crase ontem, quer revisar?"

### Etapa 6 — Roteador + agentes ✅ (`v0.6-agentes`)
- Roteador JSON → explicador / gerador de questões / corretor. 10/10 testes.
- Gerador de questões escolhe matéria e trecho; questão de múltipla escolha + gabarito com citação.

### Etapa 7 — API + README ✅ (`v1.0`)
- `POST /ask`, `POST /quiz`, `POST /grade`, `GET /health`; Pydantic; erros claros.
- README PT-BR + EN em formato storytelling.

## README final (ordem)

1. Título + frase · 2. GIF · 3. Problema · 4. Solução em 3 linhas · 5. Resultados com números
· 6. Arquitetura (Mermaid) · 7. Jornada por etapa · 8. Decisões técnicas · 9. Como rodar
· 10. Aprendizados · 11. Transparência (feito com auxílio de LLM, outputs testados)

## Entrevista — saber explicar

- Embedding e busca por significado
- Por que cada tipo de documento pede um chunker diferente (lei por artigo, resumo por título)
- Economia da indexação incremental
- Como sei que o RAG está bom (juiz + concordância, por matéria)
- Quando **não** usar RAG

## Progresso

| Data | Etapa | O que fiz | Dúvidas |
|------|-------|-----------|---------|
| 2026-11-27 | 0 | Estrutura de pastas, CLAUDE.md, docs, portão de qualidade (ruff, bandit, pip-audit, pytest, CI) | |
| 2026-11-27 | 0 | Escopo ampliado: de "só lei" para material de estudo multi-matéria com citação de fonte | |
| 2026-11-27 | 1 | RAG simples: chunkers por estrutura, Gemini, Chroma, citação; limite calibrado em 0,35 | |
| 2026-11-27 | 2 | Indexação incremental (SHA-256 + SQLite) e watchdog; reindex sem mudança = 0 embeddings | |
| 2026-11-27 | 2 | Chroma trocado por sqlite-vec: 0 vulnerabilidades no pip-audit, sem ignores | |
| 2026-12-03 | 3 | LangChain (retriever + LCEL), PDF por página, filtro por matéria, citações de várias fontes; comparação executável com a Indexing API | |
| 2026-12-03 | 4 | Eval de 30 perguntas (juiz na Groq), Art. 5º dividido: citação 89% → 96%; concordância juiz × pessoa 75% em 8 respostas | Régua do juiz ambígua em 3 pontos |
| 2026-12-03 | 4 | Calibrar o juiz fica para depois de juntar mais notas humanas (8 é pouco para separar calibração e teste) | |
| 2026-12-03 | 5 | Memória por aluno (SQLite + interface do LangChain), saudação com erros em aberto, bloco <aluno> no prompt | Follow-up resolvido: pergunta reescrita com o histórico antes da busca (trecho certo do 3º ao 1º lugar) |
| 2026-12-04 | 6 | Roteador (10/10) + explicador, gerador de questões e corretor; memória registra erros sozinha | Roteamento para perguntas "de contagem" (SQL) ainda não existe |
| 2026-12-04 | 7 | API FastAPI (/ask, /quiz, /grade, /health), README final em PT e EN | Revisar o roteador com calma |
| 2026-12-04 | 6 | Revisão do roteador com 10 frases difíceis: 4 bugs de contexto corrigidos, 20/20 ([resultado](../results/router-2026-12-04.json)) | |
| 2026-12-04 | 8 | Embedding local (fastembed + multilingual-e5-large), limite do "não sei" por modelo (`calibrate`), PoC de custo e latência (US$ 0,96 por 1.000 perguntas), "tutor" renomeado para "RAG" | Margem estreita do limite (0,005); busca híbrida |
| 2026-12-04 | 8 | Docker (imagem sem root, testada no CI, [decisão 0006](../decisions/0006-docker.md)); nuvem corporativa (Azure OpenAI / Bedrock) e LGPD arts. 33 e 46 conferidos no texto oficial, como melhoria documentada | |
| 2026-12-04 | 8 | README generalizado ("RAG com citação de fonte para documentos que mudam"), prompts neutros (eval refeito: 4,67 / 4,67 / 5,0), repositório renomeado para rag-citacao-fonte, estrutura de pastas no padrão FIAP | |
| 2026-12-04 | 8 | Escala só local com os PDFs da faculdade (3.167 pedaços, só números agregados): hit@3 igual (96,3%), limite do "não sei" recalibrado para 0,170 no índice grande (`RAG_DISTANCE_LIMIT`); fora do tema 10 → 40 perguntas ([resultado](../results/scale-2026-12-04.json)) | Nenhum limite separa os grupos com 3.167 pedaços |
| 2026-12-04 | 8 | Reranker local (bge-reranker-v2-m3) testado e descartado: sem ganho de hit@3, não separou e +9,7 s por pergunta ([resultado](../results/rerank-2026-12-04.json)) | |
| 2026-12-04 | 8 | Auditorias de casos difíceis: 9 bugs corrigidos com teste (citação de "Art. 1.000", "Art. 10", "Art. 5º-A"; resumo sem título sumia; limite inválido aceito; pergunta em branco; questão de outro aluno; JSON embrulhado; corrida nas questões pendentes). 156 → 201 testes, cobertura 85% | |
| 2026-12-04 | 8 | `## ` dentro de bloco de código corrigido; busca híbrida (FTS5 + RRF) testada: 27/27 no índice público, 26/27 no grande → não adotada ([resultado](../results/hybrid-2026-12-04.json)) | |
| 2026-12-04 | 8 | Autenticação da API por chave (`X-API-Key`), `serve` recusa host exposto sem chave ([decisão 0007](../decisions/0007-api-key-auth.md)) | |
| 2026-12-04 | 8 | HTTPS obrigatório em host exposto (certificado ou `--behind-tls-proxy`) e limite de 30 requisições/min por chave (429 + `Retry-After`) | Limite por processo (vários workers → Redis) |
| 2026-12-04 | 8 | Página de demonstração em `/` (HTML/JS puros, CSP estrito), `/ask` com trecho original e `not_found` | |
| 2026-12-04 | 8 | GIF da página no topo do README (gravado com o índice só público) | |
| 2026-12-05 | 8 | Demo pública: `RAG_PUBLIC_DEMO=1` (5/min por IP, 200/dia, sem memória), card e passo a passo do Hugging Face Spaces ([decisão 0008](../decisions/0008-public-demo.md)) | Publicar o Space (conta e segredos são do dono) |
| 2026-12-05 | 8 | LGPD: `DELETE /memory/{user_id}`, seção de privacidade; diagrama de sequência; mudanças por PR | |
| 2026-12-05 | 8 | `GET /metrics`: status, latência p50/p95 e taxa de "não encontrei"; log por requisição | |
| 2026-12-05 | 8 | `GET /metrics/prometheus`: contadores e histograma cumulativos | Dashboard (Grafana) |
| 2026-12-05 | 8 | Memória criptografada em repouso (`RAG_MEMORY_KEY`), com migração e conferência da chave | Prazo de retenção |
| 2026-12-05 | 8 | Provedores OpenAI e Azure OpenAI pelo cliente único de `/chat/completions` | AWS Bedrock (boto3) |
| 2026-12-05 | 8 | Perguntas sobre o acervo ("quantos artigos?") com SQL nos metadados, sem LLM (limitação 8) | Contar por assunto; listar incisos |
| 2026-12-05 | 8 | k dinâmico (até 5, janela 0,03 por modelo): "casa à noite" resolvida; citação por parte do artigo | Calibrar com mais perguntas |
| 2026-12-05 | 8 | Quarentena de prompt injection na ingestão (0 falsos positivos em 3.167 trechos) | Ataque reescrito passa: 1ª camada continua no prompt |
