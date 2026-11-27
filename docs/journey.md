# Jornada

> Fonte do README. Uma entrada por etapa: o que fiz, o problema, como resolvi, número antes → depois.

## Etapa 0 — Fundação (2026-11-27)

- **O que fiz:** estrutura de pastas, CLAUDE.md como spec viva, portão de qualidade
  (ruff, bandit, pip-audit, pytest + cobertura) rodando no pre-commit e no GitHub Actions.
- **Por quê:** inspirado no relato do Fabio Akita sobre levar um projeto feito com IA à
  produção: TDD, CI em todo commit e segurança contínua seguram a qualidade quando o
  código é gerado rápido.
- **Problema:** —
- **Número:** 0 testes → 1 teste de fumaça; CI verde.

## Mudança de escopo (2026-11-27)

- **O que mudou:** de "tutor que responde só sobre lei" para "tutor sobre o material de estudo
  do aluno, multi-matéria, citando a fonte".
- **Por quê:** só lei era nichado; o problema real de um cursinho é um acervo grande de PDFs e
  aulas de todas as matérias. Ver [decisions/0002-escopo.md](decisions/0002-escopo.md).
- **Impacto:** um chunker por tipo de documento e metadados genéricos (`subject`, `doc_type`, `reference`).

## Etapa 1 — RAG simples (2026-11-27)

- **O que fiz:** chunkers por estrutura (lei: por artigo; resumo: por `##`; aula: por parágrafo),
  embeddings Gemini, Chroma com distância de cosseno, top-k=3 e prompt com citação obrigatória.
- **Problema 1:** o Planalto recusou o download pelo terminal (conexão resetada). Peguei o texto
  pelo navegador e conferi com SHA-256 que o arquivo local é idêntico à página.
- **Problema 2:** nos testes, o embedding falso (bag of words) dá distâncias maiores que um real.
  O limite de "não sei" virou parâmetro; o valor para o Gemini será calibrado com perguntas reais.
- **Número:** 12 testes, 100% de cobertura em chunkers, loader e rag.
- **Problema 3:** o modelo padrão (`gemini-2.5-flash`) já não aceitava usuários novos (404), e os
  mais novos (3.7/3.8) estavam sobrecarregados (503). Listei os modelos pela API e fixei
  `gemini-3.5-flash` no `.env`. Lição: nome de modelo é configuração, não código.
- **Calibração do "não sei":** com embeddings Gemini, o melhor trecho relevante ficou em 0,20–0,28
  de distância e perguntas fora do tema em 0,39–0,43. Limite fixado em **0,35**.
- **Resultado:** 3/3 perguntas (direito, português, informática) com citação correta;
  3/3 perguntas fora do tema → "não sei" sem chamar o LLM.

## Etapa 2 — Indexação incremental + monitor (2026-11-27)

- **O que fiz:** SHA-256 do texto normalizado por chunk, registro em SQLite
  (`chunk_id, source, content_hash, version_date, indexed_at`) e sincronização que compara
  disco × registro: insere, atualiza, ignora ou remove. Monitor com watchdog e debounce de 1 s.
- **Decisão de segurança:** grava primeiro no Chroma e só depois no registro. Se cair no meio,
  o registro fica no estado antigo e a próxima execução refaz o trabalho; o upsert por ID
  garante que refazer não duplica (teste `test_failure_in_the_middle_is_safe_to_rerun`).
- **Problema:** um "salvar" no editor gera vários eventos de arquivo. Sem debounce, seriam
  várias sincronizações por edição. Com debounce: uma só (teste com relógio falso, sem sleep).
- **Números (dados reais, Gemini):**
  - 1ª indexação: 18 inseridos → 18 embeddings.
  - Reindexação sem mudança: **18 ignorados → 0 embeddings** (100% de economia).
  - Edição de uma seção com o monitor ligado: **1 atualizado, 17 ignorados**, e a pergunta
    seguinte já respondeu com o texto novo, sem reiniciar nada.
- **Testes:** 21 (arquivo novo, edição, arquivo igual com 0 embeddings, remoção de trecho e de
  arquivo, falha no meio, idempotência, debounce).

### Troca de banco vetorial: Chroma → sqlite-vec

- **Problema:** o `pip-audit` encontrou 4 vulnerabilidades no `chromadb 1.5.9`, sem versão
  corrigida, e o CI estava vermelho desde a etapa 1. O pre-commit não rodava o `pip-audit`,
  então o problema só aparecia no CI. Corrigido: agora o pre-commit também audita.
- **Primeira ideia (descartada):** documentar que o risco não se aplicava ao modo embutido e
  ignorar os IDs. Resolver é eliminar a vulnerabilidade, não conviver com ela.
- **Solução:** auditei três alternativas embutidas (sqlite-vec, LanceDB, FAISS: as três sem
  vulnerabilidades) e escolhi o sqlite-vec: menor, menos dependências e usa o SQLite que o
  projeto já usa. Ver [decisions/0003](decisions/0003-chromadb-server-vulns.md).
- **Custo da troca:** um arquivo (`src/retrieval/store.py`), porque o resto do código só
  conhecia a interface `VectorStore`. Os 21 testes passaram sem mudar a lógica.
- **Bônus:** o `bandit` apontou SQL montado com f-string. O nome da tabela era constante (sem
  risco real), mas reescrevi as consultas sem f-string em vez de silenciar o alerta.
- **Números:** 4 → **0 vulnerabilidades**, 0 ignores; mesmas respostas e o mesmo limite de 0,35.
