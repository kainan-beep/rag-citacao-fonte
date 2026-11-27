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
