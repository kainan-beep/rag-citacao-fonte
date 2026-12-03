# Relatório de avaliação

- Data: 2026-12-03 15:46 · modelo: `groq:qwen/qwen3.8-27b` · juiz: `groq:openai/gpt-oss-120b`
- Versão dos prompts (hash): `f1258a45` · perguntas: 30

## Notas do juiz (1 a 5)

| Matéria | Fidelidade | Acerto | Citação |
|---|---|---|---|
| **Geral** | **5.0** | **4.8** | **4.8** |
| direito-constitucional | 5.0 | 4.45 | 4.64 |
| fora-do-material | 5.0 | 5.0 | 5.0 |
| informatica | 5.0 | 5.0 | 5.0 |
| portugues | 5.0 | 5.0 | 5.0 |
| raciocinio-logico | 5.0 | 5.0 | 4.33 |

## Métricas objetivas (sem LLM)

- Referência esperada entre as citações: **96%**
- Perguntas fora do material respondidas com "não sei": **100%**
- "Não sei" indevido (a resposta estava no material): **1**

## 5 piores respostas

### #5 — A polícia pode entrar numa casa à noite com ordem judicial?
- Notas: fidelidade 5, acerto 1, citação 1
- Esperado: `Art. 5º` · citado: nada
- Juiz: A resposta apenas afirma não saber, o que garante fidelidade, mas não corresponde ao gabarito nem cita o Art. 5º.
- Resposta: Não sei com base no material.

### #2 — Quais são os Poderes da União?
- Notas: fidelidade 5, acerto 3, citação 5
- Esperado: `Art. 2º` · citado: ['Art. 2º']
- Juiz: A resposta lista corretamente os três poderes, mas omite a menção a serem independentes e harmônicos, embora cite o Art. 2º corretamente.
- Resposta: Os Poderes da União são o Legislativo, o Executivo e o Judiciário [Art. 2º — direito-constitucional/cf88-arts-1-6.txt].

### #25 — Quando a condicional 'se p, então q' é falsa?
- Notas: fidelidade 5, acerto 5, citação 3
- Esperado: `p. 1` · citado: ['p. 2', 'p. 3', 'p. 1']
- Juiz: Resposta está correta e fiel ao trecho, mas a citação não indica a referência p.1 exatamente
- Resposta: A condicional 'se p, então q' é falsa somente quando p é verdadeira (V) e q é falsa (F) [Conectivos lógicos — raciocinio-logico/apostila-logica.pdf].

### #1 — Quais são os fundamentos da República Federativa do Brasil?
- Notas: fidelidade 5, acerto 5, citação 5
- Esperado: `Art. 1º` · citado: ['Art. 1º', 'Art. 4º', 'Art. 3º']
- Juiz: A resposta reproduz exatamente os fundamentos listados no Art. 1º e corresponde ao gabarito, citando a referência correta.
- Resposta: Os fundamentos da República Federativa do Brasil são:
I - a soberania;
II - a cidadania;
III - a dignidade da pessoa humana;
IV - os valores sociais do trabalho e da livre iniciativa;
V - o pluralismo político.
[Art. 1º — direito-constitucional/cf88-arts-1-6.txt]

### #3 — Erradicar a pobreza é um objetivo fundamental da República?
- Notas: fidelidade 5, acerto 5, citação 5
- Esperado: `Art. 3º` · citado: ['Art. 3º', 'Art. 1º', 'Art. 6º']
- Juiz: A resposta está totalmente apoiada nos trechos, coincide com o gabarito e cita a referência correta (Art. 3º).
- Resposta: Sim, erradicar a pobreza é um objetivo fundamental da República Federativa do Brasil, especificamente para "erradicar a pobreza e a marginalização e reduzir as desigualdades sociais e regionais" [Art. 3º — direito-constitucional/cf88-arts-1-6.txt].
