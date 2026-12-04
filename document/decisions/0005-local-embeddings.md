# 0005 — Embedding local por padrão

- **Data:** 2026-12-04
- **Status:** aceita

## Contexto
O aluno quer usar material de aula com direito autoral (`assets/data/private/`, fora do Git). Indexar
com o Gemini envia o texto inteiro para a API, e no plano gratuito o provedor pode usar o
conteúdo. Além disso, a cota grátis de embeddings limita reindexações grandes.

## Decisão
- **Modelo:** `intfloat/multilingual-e5-large` via fastembed (ONNX, sem PyTorch), rodando na
  máquina. Entende português e lê até 512 tokens: uma página de PDF inteira. Os modelos
  multilíngues menores do fastembed cortam em 128 tokens e perderiam o fim da página.
- **Prefixos:** `passage: ` nos documentos e `query: ` nas perguntas, como o e5 foi treinado.
- **Padrão:** `EMBED_PROVIDER=local`. O Gemini segue disponível com `EMBED_PROVIDER=gemini`.
- **Bancos separados por provedor** (`vectors.db`, `vectors-local.db`): vetores de modelos
  diferentes não se comparam.
- **Limite do "não sei" por modelo**, medido com `python -m src.cli calibrate`. Modelo sem
  limite medido falha na hora (`UncalibratedModel`).

## Consequências
- O texto do material não sai da máquina na indexação. Na pergunta, os trechos encontrados
  ainda vão para o LLM que escreve a resposta; para nada sair, o LLM também teria que ser local.
- Download único de 2,2 GB e uso de CPU: os 81 PDFs (3.139 páginas) levaram 57 minutos na
  primeira indexação; depois, o hash pula o que não mudou.
- Qualidade medida nas mesmas 30 perguntas: acerto 4,80 → 4,73, citação certa 96% → 96%,
  fora do material → "não sei" 100% → 100%, "não sei" indevido 1 → 2.
- Margem estreita entre perguntas do material e de fora (0,182 contra 0,187): mais perguntas
  de calibração dariam mais segurança.
- Custo da PoC: 1.170 → 911 tokens de entrada por pergunta, US$ 1,20 → US$ 0,96 por 1.000
  perguntas, porque o limite calibrado deixa trechos fracos fora do prompt.
