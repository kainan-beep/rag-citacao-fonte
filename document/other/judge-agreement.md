# O juiz concorda com uma pessoa?

Um LLM-as-a-Judge também erra. Para medir, avaliei à mão 8 das 30 respostas da última rodada
(`document/results/eval-2026-12-03-1546.json`), sem ver as notas do juiz antes. As notas humanas
estão em [`config/eval/human_scores.jsonl`](../../config/eval/human_scores.jsonl).

## Resultado (8 respostas, 24 notas)

| | |
|---|---|
| Notas exatamente iguais | **18 de 24 (75%)** |
| Diferença de até 1 ponto | **19 de 24 (79%)** |
| Por critério | fidelidade 6/8 · acerto 6/8 · citação 6/8 |

| # | Pergunta | Pessoa (F A C) | Juiz (F A C) |
|---|---|---|---|
| 2 | Poderes da União | 5 5 5 | 5 3 5 |
| 5 | Casa à noite com ordem judicial | 1 1 1 | 5 1 1 |
| 9 | Mandado de segurança coletivo | 5 5 5 | 5 5 5 |
| 13 | Crase antes de verbo | 3 5 2 | 5 5 5 |
| 21 | Vírus × worm | 5 5 5 | 5 5 5 |
| 24 | Backup incremental × diferencial | 5 4 5 | 5 5 5 |
| 25 | Quando a condicional é falsa | 5 5 1 | 5 5 3 |
| 30 | Prescrição do furto (fora do material) | 5 5 5 | 5 5 5 |

## O que as discordâncias mostram

Quase todas vêm de **ambiguidade da régua**, não de uma resposta boa julgada como ruim:

1. **Fidelidade de um "não sei" (#5).** A régua diz que "não sei" vale 5 em fidelidade, porque não
   afirma nada. Intuitivamente, uma resposta que falhou merece nota baixa em tudo.
2. **Onde entra a falta de conteúdo (#13, #24).** Faltar um exemplo ou uma explicação é problema
   de **acerto**, não de fidelidade. Na primeira leitura, a falta pesou na fidelidade.
3. **Peso de uma citação com rótulo inventado (#25).** O RAG citou "Conectivos lógicos" em vez
   de "p. 1". A pessoa deu 1, o juiz deu 3 ("fonte relacionada").

Também apareceu um caso de **informação a mais** (#21): parecia vir de fora do material, mas estava
no trecho, só não estava no gabarito. Conferir a fonte resolveu.

## Limites desta medição

- **Amostra pequena:** com 8 respostas, uma única discordância muda 4 pontos percentuais.
  O ideal seria de 30 a 100 respostas, avaliadas por mais de uma pessoa.
- **Uma pessoa só:** não dá para medir a concordância entre pessoas, que é o teto realista
  para qualquer juiz.

## Próximo passo

Deixar a régua explícita nos três pontos acima e mostrar exemplos rotulados dentro do prompt do
juiz (*few-shot*). Para medir sem trapaça, separar as notas humanas: algumas viram exemplos no
prompt e outras, que o juiz nunca viu, servem para medir a concordância de novo.
