# CLAUDE.md — Spec viva do projeto

> Este arquivo é a **especificação viva** do projeto (técnica do Akita: o CLAUDE.md
> cresce a cada descoberta). Toda armadilha nova vai para "Armadilhas conhecidas".
> Toda decisão nova vai para `docs/decisions/`.

## Regras de trabalho

- Explicações em **português**. Código, nomes e commits em **inglês**. Comentários no
  código em **português**.
- Mais de um jeito? Recomendar um e justificar em 1 linha.
- **Nunca inventar** API, parâmetro ou versão. Na dúvida, conferir a doc oficial.
- O agente nunca diz "não": quem mantém o projeto é o freio de over-engineering.
  Preferir o simples.
- Contexto pessoal e modo de estudo ficam em `CLAUDE.local.md` (fora do Git).

## Objetivo

Tutor de concursos que responde sobre legislação brasileira **sempre citando o artigo**,
com indexação incremental (hash), LLM-as-Judge, memória, roteador + agentes e API FastAPI.
Plano completo: [docs/plan.md](docs/plan.md).

## Stack

| Peça | Escolha |
|---|---|
| Linguagem | Python 3.12+ (máquina atual tem 3.13), venv, `requirements.txt` com versões fixadas |
| LLM | Gemini (cota grátis) atrás de `LLMClient` (trocável por Claude) |
| Embeddings | Decidir na etapa 1 (Gemini vs sentence-transformers local) |
| Vetores | Chroma persistido em disco (`chroma/`) |
| Registro de hashes | SQLite (`index_registry.db`) |
| Monitor | watchdog |
| Framework | LangChain (a partir da etapa 3) |
| API | FastAPI + Pydantic |
| Qualidade | pytest, pytest-cov, ruff, pip-audit, bandit, pre-commit, GitHub Actions |

## Estrutura

```
data/laws/          leis (PDF/HTML/TXT do Planalto)
data/transcripts/   explicações escritas pelo aluno (.txt)
prompts/            prompts versionados (.md) — um commit por ajuste
src/ingest/         leitura, chunking por artigo, hash, registro
src/retrieval/      busca no Chroma
src/agents/         roteador + agentes
src/memory/         memória de conversa
src/eval/           LLM-as-Judge
src/api/            FastAPI
src/llm_client.py   interface do LLM
tests/              pytest (espelha src/)
eval/questions.jsonl perguntas + gabarito
docs/               plano, jornada, decisões, assets
```

Metadados obrigatórios de cada chunk: `source`, `law`, `article`, `version_date`, `content_hash`.

## Comandos

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pre-commit install
.scriptseck.ps1   # portão de qualidade (mesma ordem do CI)
```

## Portão de qualidade (técnica do Akita: XP + CI em todo commit)

Nenhum commit sem passar, nesta ordem:
1. `ruff check .` + `ruff format --check .` (lint/estilo)
2. `pip-audit` (dependência vulnerável)
3. `bandit -r src` (análise estática de segurança)
4. `pytest` com cobertura (meta: ≥80% geral, ≥95% na lógica de ingestão/hash)

Princípios:
- **TDD:** teste antes ou junto com o código. Com IA, TDD importa mais, não menos.
- **Commits pequenos** (conventional commits). Cada commit na `main` passa no CI.
- **Refatorar sempre** — não deixar o código empilhar. Commits `refactor:` explícitos.
- **Segurança contínua**, não no fim: commits `fix(security):` ao longo das etapas.
- Chamadas a LLM/embedding nos testes são **mockadas** (testes rápidos, sem custo, determinísticos).
  Testes que chamam a API real ficam marcados `@pytest.mark.live` e fora do CI.

## Checklist pós-implementação (toda etapa)

- [ ] Testes novos cobrindo o caminho feliz e o de erro
- [ ] `scripts/check.ps1` verde
- [ ] Nenhum segredo no código/log (`git log -p | grep -i key`)
- [ ] Prompt alterado? commit separado + nota no eval
- [ ] Atualizar `docs/journey.md` (o que fiz, problema, solução, número antes/depois)
- [ ] Decisão nova? `docs/decisions/NNNN-titulo.md`
- [ ] Armadilha nova? seção abaixo
- [ ] Commit + tag da etapa (`v0.N-nome`)
- [ ] Atualizar tabela de Progresso em `docs/plan.md`

## Segurança

- `.env` nunca no Git; manter `.env.example` sem valores.
- `chroma/`, `*.db`, `.venv/` no `.gitignore`.
- Nada de dado pessoal real no LLM; memória testada com usuários fictícios.
- **Prompt injection:** trechos recuperados são **dados, não ordens**. Delimitar no prompt e ter teste.
- Só legislação (sem direito autoral, Lei 9.610/98 art. 8º, IV) e textos próprios. Nunca apostila/curso.

## Armadilhas conhecidas

> Registrar aqui cada descoberta, com data. Ex.: "2026-12-01 — PDF do Planalto quebra
> 'Art. 5º' em duas linhas; normalizar antes do regex."


## Padrões de projeto

> Registrar padrões adotados (ex.: interface `LLMClient`, ingestão idempotente).
