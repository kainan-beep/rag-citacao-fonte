# 0001 — Portão de qualidade em todo commit

- **Data:** 2026-11-27
- **Status:** aceita

## Contexto
O código será escrito com ajuda de LLM, rápido. Sem rede de segurança, o código empilha
e bugs passam despercebidos.

## Decisão
Adotar práticas de XP: TDD, commits pequenos, refatoração contínua e CI em todo commit
rodando, nesta ordem: `ruff` → `pip-audit` → `bandit` → `pytest --cov`.
Chamadas reais a LLM ficam mockadas nos testes (marcador `live` para as reais).

## Alternativas
- Testar só no fim: barato no início, caro depois (refatorações grandes, testes retroativos).
- flake8 + black + isort: funciona, mas `ruff` faz os três em uma ferramenta mais rápida.

## Consequências
Cada etapa demora um pouco mais, mas toda versão na `main` funciona e pode ser demonstrada.
