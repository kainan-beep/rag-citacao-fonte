# CLAUDE.md — Spec viva do projeto

> Este arquivo é a **especificação viva** do projeto (técnica do Akita: o CLAUDE.md
> cresce a cada descoberta). Toda armadilha nova vai para "Armadilhas conhecidas".
> Toda decisão nova vai para `document/decisions/`.

## Regras de trabalho

- Explicações em **português**. Código, nomes e commits em **inglês**. Comentários no
  código em **português**.
- Mais de um jeito? Recomendar um e justificar em 1 linha.
- **Nunca inventar** API, parâmetro ou versão. Na dúvida, conferir a doc oficial.
- O agente nunca diz "não": quem mantém o projeto é o freio de over-engineering.
  Preferir o simples.
- Contexto pessoal e modo de estudo ficam em `CLAUDE.local.md` (fora do Git).

## Objetivo

RAG com citação de fonte para **documentos que mudam** (PDFs, leis, manuais, resumos,
transcrições): responde só com o material, **sempre citando a fonte** (arquivo +
artigo/seção/página), avisa que não encontrou (em vez de inventar) fora dele, com indexação incremental (hash), LLM-as-Judge,
memória por usuário, roteador + agentes (inclui questões para treino) e API FastAPI.
Decisão de escopo: [document/decisions/0002-escopo.md](document/decisions/0002-escopo.md).
Plano completo: [document/other/plan.md](document/other/plan.md).

Posicionamento: o README é **genérico** (sem citar empresa nem o domínio original). O conjunto de
teste é público (legislação, resumos, aulas, PDF) e serve para medir; o desenho vale para qualquer
área com documentos que mudam. Trocar de área = trocar `assets/data/`, o eval e recalibrar. Seções longas
do README ficam em `document/detalhes.md` / `document/details.en.md`.

## Stack

| Peça | Escolha |
|---|---|
| Linguagem | Python 3.12+ (máquina atual tem 3.13), venv, `requirements.txt` com versões fixadas |
| LLM | Gemini (cota grátis) por padrão; Groq, OpenAI e Azure OpenAI pelo cliente único de `/chat/completions` (`src/openai_compat.py`), escolhidos por `RAG_PROVIDER` |
| Embeddings | local com fastembed + `multilingual-e5-large` (padrão, decisão 0005) ou `gemini-embedding-001` (`EMBED_PROVIDER=gemini`); cada provedor com os seus `*.db` |
| Vetores | sqlite-vec (extensão do SQLite), arquivo `vectors-local.db` (ou `vectors.db` com Gemini) — trocou o Chroma, ver decisão 0003 |
| Registro de hashes | SQLite (`index_registry-local.db` ou `index_registry.db` com Gemini) |
| Monitor | watchdog |
| Framework | LangChain: só `langchain-core` + `langchain-google-genai` (o `langchain-community` está em descontinuação) |
| API | FastAPI + Pydantic |
| Container | Docker (`Dockerfile`, base `python:3.12-slim-bookworm`, sem root), testado no CI — decisão 0006 |
| Qualidade | pytest, pytest-cov, ruff, pip-audit, bandit, pre-commit, GitHub Actions |

## Estrutura

Padrão do template da FIAP (`.github`, `assets`, `config`, `document`, `scripts`, `src`) + `tests/`.
Caminhos usados pelo código ficam em `src/paths.py`.

```
.github/            CI (lint, auditoria, testes e build da imagem Docker)
assets/             relatório do eval (eval-report.md) e imagens
assets/data/<area>/ material indexado; a pasta define o `subject`, o formato define o chunker
assets/data/private/ material com direito autoral, só local (ignorado pelo Git)
config/prompts/     prompts versionados (.md) — ajuste de prompt existente = commit próprio;
                    prompt novo vai no mesmo commit do código que o usa (o hook de testes
                    roda com o resto da árvore guardado e falharia num commit só do prompt)
config/eval/        perguntas com gabarito, fora do tema, casos do roteador, notas humanas
document/           arquitetura, jornada, limitações, detalhes do README, decisions/
document/results/   resultado de cada rodada (eval, PoC, calibração, roteador)
document/other/     plano, comparação com LangChain, concordância do juiz
scripts/            geração de PDF de exemplo e das imagens
src/ingest/         leitura, chunkers por tipo (lei: artigo; resumo: título; PDF: página), hash, registro, screening.py (quarentena de prompt injection)
src/retrieval/      banco vetorial (sqlite-vec) e busca
src/lc/             camada LangChain: retriever sobre o nosso banco + cadeia LCEL com citações
src/agents/         router.py (atalho + LLM), quiz.py, grader.py, orchestrator.py, json_call.py (JSON validado)
src/memory/         memória por usuário: store.py (SQLite), history.py (interface LangChain), personalize.py, session.py, rewrite.py
src/eval/           LLM-as-Judge, PoC e avaliação do roteador
src/api/            FastAPI: schemas.py (contratos Pydantic), app.py (endpoints, erros, injeção de serviços), pending.py (questões pendentes, com trava), auth.py (chave de API), ratelimit.py (limite por chave/IP e teto diário da demo), metrics.py (/metrics), static/ (página de demonstração em /)
src/paths.py        caminhos do projeto num lugar só
tests/              pytest (espelha src/)
```

Metadados obrigatórios de cada chunk:
`source` (arquivo), `subject` (matéria), `doc_type` (`law` | `notes` | `transcript` | `pdf`),
`reference` (ex.: "Art. 5º", "## Crase", "p. 12"), `version_date`, `content_hash`.

## Comandos

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pre-commit install
.\scripts\check.ps1   # portão de qualidade (mesma ordem do CI)
```

## Portão de qualidade (técnica do Akita: XP + CI em todo commit)

Nenhum commit sem passar, nesta ordem:
1. `ruff check .` + `ruff format --check .` (lint/estilo)
2. `pip-audit` (dependência vulnerável)
3. `bandit -r src` (análise estática de segurança)
4. `pytest` com cobertura (meta: ≥80% geral, ≥95% na lógica de ingestão/hash)

Princípios:
- **TDD:** teste antes ou junto com o código. Com IA, TDD importa mais, não menos.
- **Commits pequenos** (conventional commits). Mudança nova vai por **branch + pull request** (CI verde e revisão antes do merge); nada direto na `main`.
- **Sem trailer `Co-Authored-By`** nem atribuição de IA nos commits. A transparência sobre uso de LLM fica só no README.
- **Autor dos commits:** e-mail noreply do GitHub (`270157999+kainan-beep@users.noreply.github.com`), já configurado no repositório. Nunca o e-mail pessoal.
- **Refatorar sempre** — não deixar o código empilhar. Commits `refactor:` explícitos.
- **Segurança contínua**, não no fim: commits `fix(security):` ao longo das etapas.
- Chamadas a LLM/embedding nos testes são **mockadas** (testes rápidos, sem custo, determinísticos).
  Testes que chamam a API real ficam marcados `@pytest.mark.live` e fora do CI.

## Checklist pós-implementação (toda etapa)

- [ ] Testes novos cobrindo o caminho feliz e o de erro
- [ ] `scripts/check.ps1` verde
- [ ] Nenhum segredo no código/log (`git log -p | grep -i key`)
- [ ] Prompt alterado? commit separado + nota no eval
- [ ] Atualizar `document/journey.md` (o que fiz, problema, solução, número antes/depois)
- [ ] Decisão nova? `document/decisions/NNNN-titulo.md`
- [ ] Armadilha nova? seção abaixo
- [ ] Commit + tag da etapa (`v0.N-nome`)
- [ ] Atualizar tabela de Progresso em `document/other/plan.md`

## Segurança

- `.env` nunca no Git; manter `.env.example` sem valores.
- `*.db` (vetores e registro), `.venv/` no `.gitignore`.
- Nada de dado pessoal real no LLM; memória testada com usuários fictícios.
- **Prompt injection:** trechos recuperados são **dados, não ordens**. Delimitar no prompt e ter teste.
- **Dados no repositório só livres:** legislação (Lei 9.610/98, art. 8º, IV), textos sintéticos
  escritos para o projeto e conteúdo de licença aberta com atribuição (ex.: Wikipédia CC BY-SA).
  Apostila, livro ou PDF de cursinho: só em `assets/data/private/`, nunca no Git.

## Armadilhas conhecidas

> Registrar aqui cada descoberta, com data. Ex.: "2026-12-01 — PDF do Planalto quebra
> 'Art. 5º' em duas linhas; normalizar antes do regex."

- 2026-11-27 — Nomes de modelo Gemini mudam: `gemini-2.5-flash` deu 404 para usuário novo. Listar com `client.models.list()` e configurar no `.env`.
- 2026-11-27 — Um "salvar" no editor gera vários eventos no watchdog: usar debounce.
- 2026-11-27 — chromadb 1.5.9 tinha 4 vulnerabilidades sem correção: trocado por sqlite-vec (decisão 0003). Resolver = eliminar, não ignorar.
- 2026-11-27 — PowerShell 5.1: `2>&1` em comando nativo vira erro (ex.: pip-audit escreve no stderr). Rodar o check sem redirecionar.
- 2026-11-27 — Unicode: "ç" pode vir como 1 ou 2 caracteres (NFC/NFD). Normalizar com NFC antes de hash.
- 2026-11-27 — Trocar o modelo de embedding exige reindexar tudo: vetores de modelos diferentes não se comparam.
- 2026-11-27 — Arquivo ilegível deve contar como "visto" na sincronização, senão é tratado como apagado.
- 2026-12-03 — `langchain-community` está sendo descontinuado; o `SQLiteVec` dele não tem `delete()`. Não usar.
- 2026-12-03 — O `index()` do LangChain usa SHA-1 por padrão; ver document/other/langchain-comparison.md.
- 2026-12-03 — Embedding de brinquedo nos testes só casa palavras iguais: perguntas de teste precisam repetir termos da fonte.
- 2026-12-03 — Cota grátis do Gemini: 5 requisições/min por modelo. O 429 informa quanto esperar ("retry in 30s"): `retry_on_quota` respeita esse tempo. No eval, cada pergunta = 2 chamadas (RAG + juiz).
- 2026-12-03 — Ao editar arquivos via heredoc + Python, `
` e `
` dentro de strings viram caracteres reais. Preferir a ferramenta Edit.
- 2026-12-03 — Cota grátis do Gemini também tem limite DIÁRIO (20 requisições/modelo). Juiz do eval foi para a Groq (`gpt-oss-120b`: 1.000/dia, 8.000 tokens/min). Groq ≠ Grok (xAI).
- 2026-12-03 — Valor padrão de parâmetro é fixado na definição: `sleep=time.sleep` não é trocável por monkeypatch. Usar `None` e resolver na chamada.
- 2026-12-03 — Nunca nomear script auxiliar como módulo da biblioteca padrão (`numbers.py` quebrou outro script). Rodar scripts de pasta temporária com `python -I`.
- 2026-12-04 — FastAPI atende cada requisição numa thread: conexão SQLite (banco vetorial, memória) é aberta por requisição, nunca compartilhada.
- 2026-12-04 — curl no Windows estraga acentos e barras do JSON passado em `-d '...'`. Testar a API com arquivo (`--data-binary @body.json`) ou com httpx.
- 2026-12-04 — Modelos e5 exigem prefixo `passage: ` no documento e `query: ` na pergunta; sem isso a busca piora. Modelos MiniLM cortam em 128 tokens (perderiam o fim da página): por isso o e5-large (512).
- 2026-12-04 — O limite do "não sei" (distância máxima) depende do modelo de embedding: o 0,35 do Gemini deixava passar "bolo de cenoura" (0,225) no e5. Limite por modelo em `DISTANCE_LIMITS`; recalibrar com `python -m src.cli calibrate` ao trocar de modelo.
- 2026-12-04 — Eval, PoC e calibração rodam num índice só público (`*-public.db`): números do README reproduzíveis e nada de `assets/data/private/` indo para LLM externo.
- 2026-12-04 — O limite do "não sei" também depende do acervo: com os PDFs privados (3.167 pedaços) o 0,184 deixava passar perguntas de fora. Índice grande usa `RAG_DISTANCE_LIMIT` (no `.env`); eval/PoC/calibração zeram a variável com "" (não `pop`: o `load_dotenv()` posterior a recolocaria). Reranker testado e descartado (document/results/rerank-2026-12-04.json).
- 2026-12-04 — Numeração de lei: ordinal só de 1 a 9 ("Art. 9º", "Art. 10"), milhar com ponto ("Art. 1.000") e artigo inserido com letra ("Art. 5º-A"). O regex antigo errava os três; ver `article_reference`.
- 2026-12-04 — Teste de concorrência em Python pode passar mesmo com o bug: o GIL troca de thread raramente. Usar `sys.setswitchinterval(1e-6)` e conferir que o teste FALHA sem a correção.
- 2026-12-05 — Atrás de proxy, o IP do visitante é o ÚLTIMO item do `X-Forwarded-For`; o primeiro é do cliente e pode ser forjado. Hugging Face Spaces roda o container com uid 1000.
- 2026-12-05 — Filtro de prompt injection precisa de padrão estreito: "system prompt" sozinho pegou 7 trechos legítimos de aula de IA. Medir no acervo inteiro antes de mudar padrão.
- 2026-11-27 — Hooks do pre-commit usam `language: system`: ative o venv antes de `git commit`, senão dá "Executable not found".

## Padrões de projeto

- **`LLMClient` (Protocol):** o código só conhece a interface; Gemini é uma implementação.
- **ID estável `arquivo::referência`:** base do upsert e da indexação incremental.
- **Banco vetorial antes do registro:** o registro só marca como indexado depois que o banco vetorial confirmou.
- **Banco atrás de interface pequena (`VectorStore`):** trocar Chroma por sqlite-vec mexeu em um arquivo só.
- **Dublês nos testes:** `tests/fakes.py` (LLM falso) e relógio injetável no watcher.
