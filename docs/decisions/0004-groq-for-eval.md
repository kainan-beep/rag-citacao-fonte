# 0004 — Avaliação com tutor e juiz na Groq (Gemini continua o padrão)

- **Data:** 2026-12-03
- **Status:** aceita

## Contexto
A avaliação tem 30 perguntas e cada uma faz 2 chamadas de geração (tutor + juiz): 60 no total.
O plano gratuito do Gemini permite 5 requisições/min e **20 por dia por modelo**. A cota do
`gemini-3.5-flash` acabou no meio dos testes, e uma rodada completa levaria 3 dias.

## Decisão
- **Juiz:** `openai/gpt-oss-120b` na Groq.
- **Tutor durante o eval:** `qwen/qwen3.8-27b` na Groq, ligado com `TUTOR_PROVIDER=groq`.
- **Embeddings:** continuam no `gemini-embedding-001` (cota separada, não estourou), então o
  banco vetorial e a busca são exatamente os mesmos.
- **Padrão do projeto:** continua `TUTOR_PROVIDER=gemini` (`gemini-3.5-flash`), o tutor dos
  exemplos do README.

Limites conferidos nesta conta (cabeçalhos da API, 2026-12): 1.000 requisições/dia e
8.000 tokens/min por modelo.

## Por que modelos de famílias diferentes
Tutor (Qwen) e juiz (gpt-oss) são de famílias diferentes. Um modelo dando nota às próprias
respostas tende a ser generoso; separar os dois reduz esse viés.

## Consequências
- **O eval mede o tutor com Qwen, não com Gemini.** Recuperação, chunking, prompt e citações
  são os mesmos; muda só o modelo que escreve a resposta. O relatório registra qual tutor e
  qual juiz foram usados.
- Quando houver cota, vale rodar o eval de novo com `TUTOR_PROVIDER=gemini` e comparar os dois
  tutores: o checkpoint permite fazer isso ao longo de alguns dias.
- Groq ≠ Grok: a Groq é uma empresa independente que roda modelos abertos; o Grok é o modelo
  da xAI. Não há relação.
