# Conjunto de avaliação

`questions.jsonl`: 30 perguntas com gabarito, uma por linha.

| Campo | O que é |
|---|---|
| `subject` | matéria (pasta em `assets/data/`) ou `fora-do-material` |
| `expected_answer` | resposta correta, conferida no material |
| `expected_reference` | onde está a resposta (`Art. 5º`, `## Crase`, `parágrafo 6`, `p. 2`); `null` = o RAG deve dizer "não sei" |

Distribuição: 11 direito constitucional, 7 português, 6 informática, 3 raciocínio lógico e
3 fora do material. A pergunta 30 (prescrição do furto) é uma pegadinha: o tema é jurídico,
mas a resposta não está no material, então o certo é "não sei".

> **Status:** rascunho escrito com auxílio de LLM a partir do material de `assets/data/`.
> Pendente: revisão humana de cada pergunta e gabarito, conferindo na fonte.
