# Relatório de avaliação

- Data: 2026-12-04 15:47 · modelo: `groq:qwen/qwen3.8-27b` · juiz: `groq:openai/gpt-oss-120b` · embedding: `intfloat/multilingual-e5-large`
- Versão dos prompts (hash): `d9b138b1` · perguntas: 30

## Notas do juiz (1 a 5)

| Matéria | Fidelidade | Acerto | Citação |
|---|---|---|---|
| **Geral** | **4.93** | **4.67** | **4.67** |
| direito-constitucional | 4.82 | 4.09 | 4.27 |
| fora-do-material | 5.0 | 5.0 | 5.0 |
| informatica | 5.0 | 5.0 | 5.0 |
| portugues | 5.0 | 5.0 | 5.0 |
| raciocinio-logico | 5.0 | 5.0 | 4.33 |

## Métricas objetivas (sem LLM)

- Referência esperada entre as citações: **96%**
- Perguntas fora do material respondidas com "não sei": **100%**
- "Não sei" indevido (a resposta estava no material): **2**

## 5 piores respostas

### #5 — A polícia pode entrar numa casa à noite com ordem judicial?
- Notas: fidelidade 5, acerto 1, citação 1
- Esperado: `Art. 5º` · citado: ['Art. 5º']
- Juiz: A resposta apenas afirma não saber, o que está de acordo com os trechos, mas não corresponde ao gabarito nem cita o Art. 5º esperado.
- Resposta: Não sei com base no material.

### #10 — A proteção de dados pessoais é um direito fundamental na Constituição?
- Notas: fidelidade 5, acerto 1, citação 1
- Esperado: `Art. 5º` · citado: ['parágrafo 2', 'Art. 6º', 'Art. 1º']
- Juiz: A resposta não afirma nada, mas falha em responder corretamente e não cita o Art. 5º esperado.
- Resposta: Não sei com base no material.

### #7 — Existe prisão civil por dívida no Brasil?
- Notas: fidelidade 3, acerto 3, citação 5
- Esperado: `Art. 5º` · citado: ['Art. 5º']
- Juiz: A resposta contém o conteúdo correto dos trechos, mas inicia com “Sim” contradizendo o gabarito e reduzindo a precisão.
- Resposta: Sim, a regra geral é que não haverá prisão civil por dívida, mas existem duas exceções previstas na Constituição: a prisão do responsável pelo inadimplemento voluntário e inescusável de obrigação alimentícia e a do depositário infiel [Art. 5º, incisos LXVII a LXXII — direito-constitucional/cf88-arts-1-6.txt].

### #25 — Quando a condicional 'se p, então q' é falsa?
- Notas: fidelidade 5, acerto 5, citação 3
- Esperado: `p. 1` · citado: ['p. 2', 'p. 1', 'p. 3']
- Juiz: Cita o documento, mas não a página p. 1 esperada.
- Resposta: A condicional 'se p, então q' é falsa somente quando p é verdadeira (V) e q é falsa (F) [Conectivos lógicos — raciocinio-logico/apostila-logica.pdf].

### #1 — Quais são os fundamentos da República Federativa do Brasil?
- Notas: fidelidade 5, acerto 5, citação 5
- Esperado: `Art. 1º` · citado: ['Art. 1º', 'Art. 4º', 'Art. 3º']
- Juiz: A resposta reproduz exatamente os fundamentos listados no Art. 1º e cita a referência correta.
- Resposta: Os fundamentos da República Federativa do Brasil são:

*   a soberania;
*   a cidadania;
*   a dignidade da pessoa humana;
*   os valores sociais do trabalho e da livre iniciativa;
*   o pluralismo político.

[Art. 1º — direito-constitucional/cf88-arts-1-6.txt]
