# Plano do projeto — Tutor de Concursos com RAG incremental

## Requisitos da vaga × projeto

| Requisito | Como o projeto demonstra |
|---|---|
| RAG com várias fontes | Leis (PDF/HTML) + transcrições próprias (.txt) |
| Indexação que se atualiza sozinha | Indexação incremental com SHA-256 + watchdog (etapa 2) |
| LLM-as-a-Judge | 30 perguntas com gabarito + juiz com nota 1–5 |
| Memória de conversa | Tutor lembra erros e o que já foi estudado |
| Vários agentes + roteador | Explicador, gerador de questões, corretor |
| Banco vetorial | Chroma local |
| APIs e contratos | FastAPI + Pydantic (`/docs`) |
| Prompt engineering | Prompts versionados em `prompts/`, um commit por ajuste |
| Qualidade de engenharia | TDD, CI em todo commit, lint, auditoria de segurança |

## Dados

- Só legislação (Planalto): CF arts. 1º–17, Lei 8.112/90, LGPD (Lei 13.709/18).
- Transcrições: escritas pelo aluno. Nada de apostila, livro ou vídeo de cursinho.
- Metadados por chunk: `source`, `law`, `article`, `version_date`, `content_hash`.

## Etapas

Cada etapa termina com: código funcionando + testes + `scripts/check.ps1` verde + commit + tag + 3 perguntas.

### Etapa 0 — Fundação e qualidade ✅ (estrutura, docs, lint, CI, pre-commit)

### Etapa 1 — RAG simples, sem framework (`v0.1-rag-simples`)
- Ler CF arts. 1º–17, dividir **por artigo**; embeddings → Chroma → top-k=3.
- Prompt: responder só com os trechos; senão "não sei"; citar artigo.
- Pronto: "quais são os fundamentos da República?" cita o art. 1º.
- Testes: chunking separa artigos certos; pergunta fora do tema → "não sei".

### Etapa 2 — Indexação incremental + monitor (`v0.2-incremental`)
- SHA-256 do texto normalizado; registro SQLite `(chunk_id, source, content_hash, version_date, indexed_at)`.
- Novo → insere; mudou → troca; igual → nada; sumiu → apaga.
- watchdog em `data/`. Registro só atualiza **depois** do Chroma confirmar (idempotente).
- Log: inseridos / atualizados / ignorados / removidos.
- Pronto: editar artigo → próxima pergunta usa texto novo; log "1 atualizado, N ignorados".
- Testes: novo, edição, igual (0 embeddings), remoção, falha no meio.

### Etapa 3 — LangChain + várias fontes (`v0.3-langchain`)
- Refazer etapa 1 com loaders/splitter/vector store/retriever.
- Comparar com Indexing API (`index()` + `RecordManager`, `cleanup="incremental"`) no README.
- Transcrições como 2ª fonte; resposta com lista de citações.

### Etapa 4 — LLM-as-a-Judge (`v0.4-eval`)
- `eval/questions.jsonl`: 30 × `{question, expected_answer, expected_article}`.
- Notas 1–5: fidelidade, acerto, citação (JSON). Relatório com médias + 5 piores.
- Conferir 5 notas à mão e registrar concordância.

### Etapa 5 — Memória (`v0.5-memoria`)
- Histórico recente + resumo de estudados/errados por usuário (fictício).

### Etapa 6 — Roteador + agentes (`v0.6-agentes`)
- Roteador JSON → explicador / gerador de questões / corretor. 10/10 testes.

### Etapa 7 — API + README (`v1.0`)
- `POST /ask`, `POST /quiz`, `POST /grade`, `GET /health`; Pydantic; erros claros.
- README PT-BR + EN em formato storytelling.

## README final (ordem)

1. Título + frase · 2. GIF · 3. Problema · 4. Solução em 3 linhas · 5. Resultados com números
· 6. Arquitetura (Mermaid) · 7. Jornada por etapa · 8. Decisões técnicas · 9. Como rodar
· 10. Aprendizados · 11. Transparência (feito com auxílio de LLM, outputs testados)

## Entrevista — saber explicar

- Embedding e busca por significado · por que chunk por artigo · economia da indexação
  incremental · como sei que o RAG está bom (juiz + concordância) · quando **não** usar RAG.

## Progresso

| Data | Etapa | O que fiz | Dúvidas |
|------|-------|-----------|---------|
| 2026-11-27 | 0 | Estrutura de pastas, CLAUDE.md, docs, portão de qualidade (ruff, bandit, pip-audit, pytest, CI) | |
