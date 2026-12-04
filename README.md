# RAG de Estudos para Concursos

> RAG para quem estuda para concurso: responde sobre o seu material de estudo, de qualquer matéria, sempre citando a fonte, e se atualiza sozinho quando o material muda.

[![CI](https://github.com/kainan-beep/study-rag-concursos/actions/workflows/ci.yml/badge.svg)](https://github.com/kainan-beep/study-rag-concursos/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Testes](https://img.shields.io/badge/testes-156-brightgreen)
![Cobertura](https://img.shields.io/badge/cobertura-83%25-brightgreen)

**Português** · [English](README.en.md)

✅ As 7 etapas do [plano](docs/plan.md) estão concluídas: RAG com citação, indexação incremental, LangChain, avaliação com LLM-as-a-Judge, memória, agentes e API. O passo a passo, com o que deu errado, está na [jornada](docs/journey.md).

### Em 30 segundos

| | |
|---|---|
| **Qualidade** | citação certa em **96%** das 30 perguntas do eval; fora do material → "não sei" em **100%** |
| **Custo** | **US$ 0,96** por 1.000 perguntas · resposta típica em **0,78 s** |
| **Privacidade** | embedding roda na máquina: o material não sai dela na indexação |
| **Engenharia** | 156 testes sem rede · CI em todo commit · imagem Docker testada no CI · `pip-audit` com 0 vulnerabilidades |

Cada número tem fonte: veja [De onde vem cada número](#de-onde-vem-cada-número).

**Índice:** [Exemplo](#exemplo-real) · [API](#api) · [Arquitetura](#arquitetura) · [Resultados](#resultados) · [PoC: custo e latência](#avaliação-da-poc-custo-latência-e-qualidade) · [Hash](#por-que-indexação-incremental-com-hash) · [Embeddings](#por-que-não-se-troca-o-modelo-de-embedding-à-toa) · [Limitações](#limitações-do-rag-e-como-lidar-com-elas) · [Nuvem corporativa](#melhoria-o-llm-numa-nuvem-corporativa-azure-openai-ou-aws-bedrock) · [Docker](#docker-o-mesmo-ambiente-no-pc-no-ci-e-no-servidor) · [Como rodar](#como-rodar)

## O problema
Quem estuda para concurso acumula PDFs, leis, resumos e aulas de várias matérias, e perde tempo procurando onde está cada coisa. O material muda (leis são alteradas, resumos são reescritos). Um chatbot comum inventa a resposta e não diz de onde tirou.

## A solução
- **RAG com citação obrigatória:** o prompt exige que a resposta cite a fonte (artigo, seção, parágrafo ou página), e toda resposta vem com a lista dos trechos usados. Se nenhum trecho do material é parecido com a pergunta, responde "não sei" sem nem chamar o LLM ([teste](tests/test_lc_chain.py#L63)).
- **Indexação incremental com hash:** só reprocessa o que mudou. Editou uma seção? 1 embedding, não 28 (o material inteiro).
- **Agentes especialistas:** um roteador manda cada mensagem para o **explicador**, o **gerador de questões** (múltipla escolha A–E com gabarito e referência) ou o **corretor**, que registra seus erros na memória sozinho.
- **Memória por aluno:** numa sessão nova, o RAG lembra o que você errou ("Da última vez você errou: Art. 5º. Quer revisar?") e entende perguntas de continuação ("e qual é a pena?" depois de falar de racismo) ([teste 1](tests/test_memory.py#L52), [teste 2](tests/test_rewrite.py#L58)).
- **Avaliação com LLM-as-a-Judge:** 30 perguntas com gabarito, notas por matéria e uma métrica objetiva que não depende de LLM.

```text
AGENTES: quem atende cada mensagem

  Mensagem: "me faz uma questão sobre crase"
      │
      ▼
  ┌─ ROTEADOR (do mais barato para o mais caro) ───────────────────────────┐
  │ 1. Atalho sem LLM: questão pendente + só "B" → corretor                │
  │ 2. LLM com JSON validado, vendo o contexto ("faz outra")               │
  │ 3. LLM falhou? → "explicar": o RAG nunca cai por isso                  │
  └──────────┬─────────────────────────┬─────────────────────────┬─────────┘
             ▼                         ▼                         ▼
  ┌────────────────────┐    ┌────────────────────┐    ┌────────────────────┐
  │ Explicador         │    │ Gerador de         │    │ Corretor           │
  │ RAG com citação    │    │ questões A–E       │    │ compara com o      │
  │ + memória          │    │ com gabarito       │    │ gabarito           │
  └────────────────────┘    └────────────────────┘    └──────────┬─────────┘
                                                                 ▼
                                               ┌──────────────────────────────────┐
                                               │ Memória do aluno: acertos e      │
                                               │ erros ("Da última vez você       │
                                               │ errou: Art. 5º. Quer revisar?")  │
                                               └──────────────────────────────────┘

Resultado: 20 de 20 frases para o agente certo, incluindo gíria, injeção e "faz outra".
```

## Exemplo real

```text
$ python -m src.cli ask "Como a Constituição protege os dados pessoais e qual princípio
  de segurança garante que só quem tem autorização acesse a informação?"

A Constituição protege os dados pessoais ao assegurar, nos termos da lei, o direito à
proteção dos dados pessoais, inclusive nos meios digitais
[Art. 5º — direito-constitucional/cf88-arts-1-6.txt].

O princípio de segurança que garante que só quem tem autorização acessa a informação é
a confidencialidade [parágrafo 2 — informatica/aula-seguranca-informacao.txt].

Citações:
  - [informatica] parágrafo 2 — informatica/aula-seguranca-informacao.txt
  - [direito-constitucional] Art. 5º — direito-constitucional/cf88-arts-1-6.txt
```

Uma pergunta, **duas fontes de tipos diferentes** (lei e transcrição de aula), cada afirmação com a sua citação.

## API

`python -m src.cli serve` sobe a API em `http://127.0.0.1:8000`. A documentação interativa, gerada a partir dos contratos Pydantic, fica em **`/docs`**.

| Endpoint | Entrada | Saída |
|---|---|---|
| `POST /ask` | `question` (3 a 500 caracteres), `subject` e `user_id` opcionais | resposta, citações, agente e como a pergunta foi entendida |
| `POST /quiz` | `topic`, `user_id` opcional | questão de múltipla escolha **sem o gabarito** e um `quiz_id` |
| `POST /grade` | `quiz_id` + `choice`, **ou** `answer` (afirmação livre) | veredito, explicação com referência e a alternativa certa |
| `GET /health` | — | status, trechos indexados e modelo do RAG |

```text
API: o gabarito nunca sai do servidor

   Cliente (app)                         Servidor (FastAPI)
     │                                              │
     │ 1. POST /quiz {"topic": "crase"}             │  sorteia a questão e GUARDA o gabarito
     │ ───────────────────────────────────────────► │
     │ 2. 200: enunciado + A–E + quiz_id            │  o gabarito não vai junto
     │ ◄─────────────────────────────────────────── │
     │ 3. POST /grade {quiz_id, "choice": "C"}      │  corrige uma vez só
     │ ───────────────────────────────────────────► │
     │ 4. 200: veredito + explicação + referência   │  anota o acerto ou erro na memória
     │ ◄─────────────────────────────────────────── │

Quando algo dá errado, a API responde com código estável em vez de cair:
  422 entrada inválida · 404 questão já corrigida · 500 erro inesperado (vai para o log)
  502 saída inválida do LLM · 503 cota do LLM esgotada
```

```python
import httpx

quiz = httpx.post(
    "http://127.0.0.1:8000/quiz", json={"topic": "crase", "user_id": "aluno-demo"}
).json()
httpx.post("http://127.0.0.1:8000/grade", json={"quiz_id": quiz["quiz_id"], "choice": "C"}).json()
# formato da resposta: {"verdict": "correto" | "errado", "explanation": "...", "reference": "## Crase", "correct_choice": "C", ...}
```

- **O gabarito não sai do servidor:** `/quiz` só devolve o enunciado; a resposta certa aparece em `/grade`, e cada questão é corrigida uma vez ([teste](tests/test_api.py#L67)).
- **Entrada inválida → 422** dizendo o campo e o motivo ([teste](tests/test_api.py#L61)).
- **Falha do LLM não derruba a API:** saída inválida → 502 `llm_invalid_output`; cota esgotada → 503 `llm_quota_exceeded`; erro inesperado → 500, com o traceback no log ([teste](tests/test_api.py#L113)).

## Arquitetura

O sistema faz duas coisas, em dois momentos diferentes:

```text
① INDEXAÇÃO: roda ao indexar, ou sozinha quando o monitor vê um arquivo salvo

  data/<matéria>/   lei · resumo · aula · PDF
            │
            ▼
  ┌───────────────────┐
  │ 1. Ingestão       │  lê os arquivos; a pasta define a matéria
  └─────────┬─────────┘
            ▼
  ┌───────────────────┐
  │ 2. Chunking       │  corta por estrutura: lei → artigo, resumo → seção,
  └─────────┬─────────┘  aula → parágrafo, PDF → página
            ▼
  ┌───────────────────┐
  │ 3. Hash           │  SHA-256 + data + modelo: igual à última vez? pula
  └─────────┬─────────┘  (editei 1 seção → 1 atualizado, 17 ignorados)
            ▼
  ┌───────────────────┐
  │ 4. Embedding      │  texto → 1024 números (multilingual-e5-large)
  └─────────┬─────────┘  roda na máquina: o texto não sai dela
            ▼
  ┌───────────────────┐
  │ 5. Banco vetorial │  sqlite-vec: guarda os vetores e acha os mais próximos
  └───────────────────┘
```

```text
② RAG: roda a cada pergunta do aluno

  "Quais são os Poderes da União?"
            │
            ▼
  ┌───────────────────┐
  │ 1. Query          │  a pergunta vira números com o MESMO modelo dos pedaços
  └─────────┬─────────┘  (outro modelo = outra régua: não dá para comparar)
            ▼
  ┌───────────────────┐
  │ 2. Retrieval      │  pega os 3 pedaços mais próximos no banco vetorial
  └─────────┬─────────┘
            │
            ├── nenhum pedaço com distância até 0,184? ──► "Não sei com base no material."
            │                                              (sem chamar o LLM)
            ▼
  ┌───────────────────┐
  │ 3. Prompt         │  regras + pedaços (como dados, não ordens) + pergunta
  └─────────┬─────────┘
            ▼
  ┌───────────────────┐
  │ 4. LLM            │  Qwen3.8-27B na Groq (ou Gemini), temperatura 0
  └─────────┬─────────┘
            ▼
  ┌───────────────────┐
  │ 5. Grounding      │  resposta com [Art. 2º — arquivo]; a lista de citações
  └───────────────────┘  vem da busca, não do modelo
```

O elo entre as duas etapas é o **banco vetorial**: a etapa ① guarda os pedaços nele, e a etapa ② busca neles.

| Etapa | Termo técnico | O que faz, em linguagem simples | Onde está no código |
|---|---|---|---|
| ① | **Ingestão** | Lê os arquivos de cada matéria, seja texto ou PDF | [`ingest/loader.py`](src/ingest/loader.py) |
| ① | **Chunking** | Corta o material em pedaços que fazem sentido sozinhos: um artigo, uma seção, uma página | [`ingest/chunkers.py`](src/ingest/chunkers.py) |
| ① | **Indexação incremental** | Tira uma "impressão digital" (hash SHA-256) de cada pedaço; se for igual à da última vez, pula | [`ingest/incremental.py`](src/ingest/incremental.py) |
| ① | **Embedding** | Transforma o texto numa lista de números; textos com significado parecido viram números parecidos. Roda na própria máquina (`multilingual-e5-large`); o Gemini é opcional | [`embeddings.py`](src/embeddings.py) |
| ① | **Banco vetorial** | Guarda esses números e sabe achar rápido os mais parecidos com outros | [`retrieval/store.py`](src/retrieval/store.py) |
| ② | **Query embedding** | A pergunta passa pelo mesmo processo e vira números também | [`lc/retriever.py`](src/lc/retriever.py) |
| ② | **Retrieval** (busca por similaridade) | Acha os 3 pedaços mais próximos da pergunta; se nenhum estiver abaixo do limite calibrado para o modelo, responde "não sei" | [`lc/retriever.py`](src/lc/retriever.py) |
| ② | **Prompt** | Monta a mensagem para o modelo: as regras, os pedaços (como dados, não como ordens) e a pergunta | [`prompts/answer.md`](prompts/answer.md) |
| ② | **LLM** | O modelo (Gemini por padrão, ou um modelo aberto na Groq) escreve a resposta usando só os pedaços que recebeu | [`lc/chain.py`](src/lc/chain.py) |
| ② | **Grounding** (citação) | A resposta cita a fonte no texto, e a lista de citações é montada a partir dos trechos usados, sem depender do modelo | [`lc/chain.py`](src/lc/chain.py) |

Os três caminhos de dados (indexar, perguntar e avaliar), com um diagrama para cada um, estão em **[docs/architecture.md](docs/architecture.md)**.

### Por que essas escolhas

| Escolha | Por quê | Evidência |
|---|---|---|
| **Cortar por estrutura** (artigo, seção, página), não por tamanho | A citação fica exata e um pedaço nunca mistura dois artigos. Artigo gigante é dividido por incisos, sempre com o caput | Dividir o Art. 5º levou a citação certa de 89% para 96% ([limitações](docs/rag-limitations.md)) |
| **3 trechos por pergunta** (k = 3) | Cabe o artigo certo e vizinhos, e o prompt fica pequeno: a entrada é 76% do custo | k fixo é uma limitação conhecida; o próximo passo é k dinâmico ([limitações](docs/rag-limitations.md)) |
| **Limite do "não sei" de 0,184** | Ponto entre a pior pergunta do material (0,182) e a melhor de fora (0,187), medido com o modelo atual | [`python -m src.cli calibrate`](eval/results/threshold-intfloat_multilingual-e5-large.json) e [teste](tests/test_embeddings.py#L64) |
| **Embedding local** `multilingual-e5-large` | O texto não sai da máquina (material com direito autoral), sem cota de API. Lê até 512 tokens: uma página inteira; modelos menores cortam em 128 | [decisão 0005](docs/decisions/0005-local-embeddings.md) |
| **Temperatura 0** no RAG | A mesma pergunta dá a mesma resposta, o que torna o eval comparável entre rodadas | [`lc/chain.py`](src/lc/chain.py) |

## Resultados

| O quê | Número |
|---|---|
| Reindexar sem mudanças | **0 chamadas de embedding** (28 pedaços ignorados) |
| Editar 1 seção com o monitor ligado | **1 atualizado, 17 ignorados** (medido quando o material tinha 18 trechos, antes do PDF), e a próxima pergunta já usa o texto novo |
| Perguntas fora do material | "não sei" **sem chamar o LLM** |
| Vulnerabilidades em dependências (`pip-audit`) | **0**, sem nenhum ignore (troquei o Chroma pelo sqlite-vec, ver [decisão 0003](docs/decisions/0003-chromadb-server-vulns.md)) |
| Testes | **156**, rodam em ~4 s sem gastar API, cobertura de 83% |
| Avaliação LLM-as-a-Judge (30 perguntas) | acerto **4,67** · citação **4,67** · fidelidade **4,93** (notas de 1 a 5). RAG Qwen e juiz gpt-oss, de outra família, na Groq ([decisão 0004](docs/decisions/0004-groq-for-eval.md), [relatório](docs/assets/eval-report.md), [histórico das rodadas](#de-onde-vem-cada-número)) |
| Citação certa, medida sem LLM | **89% → 96%** depois de dividir o Art. 5º · fora do material → "não sei" em **100%** |
| "Não sei" indevido | **2** de 27 perguntas do material: a busca trouxe trechos do Art. 5º, mas não o inciso certo ([limitações](docs/rag-limitations.md)) |
| Roteador (qual agente atende) | **20 de 20** frases para o agente certo, incluindo 10 difíceis (gíria, injeção, "faz outra", resposta com justificativa) que dependem do contexto da conversa ([casos](eval/router_cases.jsonl), [resultado](eval/results/router-2026-12-04.json)) |
| Concordância juiz × pessoa | **75%** das notas iguais e **79%** com até 1 ponto de diferença, **em 8 respostas** avaliadas à mão ([detalhes](docs/judge-agreement.md)) |

## Avaliação da PoC: custo, latência e qualidade

**Como foi medido:** o comando `python -m src.cli poc --limit 10` fez 10 perguntas reais do eval ao RAG (modelo **Qwen3.8-27B**, rodando na Groq, com o embedding local) e anotou, para cada uma, o tempo e os tokens. A própria API da Groq informa os tokens de cada chamada, e o comando grava tudo em [`eval/results/poc-2026-12-04.json`](eval/results/poc-2026-12-04.json).

| O quê | Número | De onde vem |
|---|---|---|
| Tokens de entrada por pergunta | **911** (média) | Média da coluna `tokens_in` do [arquivo da medição](eval/results/poc-2026-12-04.json) |
| Tokens de saída por pergunta | **57** (média) | Média da coluna `tokens_out` do mesmo arquivo |
| Preço da entrada | **US$ 0,80** por 1 milhão de tokens | [Tabela de modelos da Groq](https://console.groq.com/docs/models), linha `qwen/qwen3.8-27b`, consultada em 2026-12-04 |
| Preço da saída | **US$ 4,00** por 1 milhão de tokens | A mesma tabela |
| **Custo de 1.000 perguntas** | **US$ 0,96** | Conta abaixo |
| **Latência típica (p50)** | **0,78 s** | Campo `p50_total_s` do arquivo da medição |
| Latência das mais lentas (p95) | **3,2 s** | Campo `p95_total_s` |
| Tempo da busca | **55 ms** | Campo `avg_retrieval_s` |
| **Qualidade** | acerto **4,67** e fidelidade **4,93**, numa escala de 1 a 5 | [Relatório do eval](docs/assets/eval-report.md): 30 perguntas avaliadas por outro modelo (gpt-oss-120b) |

```text
CUSTO: US$ 0,96 por 1.000 perguntas (Qwen3.8-27B na Groq)
  entrada  ██████████████████████████████            US$ 0,73 (76%) · 911 tokens × US$ 0,80/milhão
  saída    █████████▌                                US$ 0,23 (24%) ·  57 tokens × US$ 4,00/milhão

LATÊNCIA (barras na mesma escala)
  busca    ▌                                         55 ms   (embedding + banco, na máquina)
  p50      █████████▌                                0,78 s  (metade das perguntas abaixo disso)
  p95      ████████████████████████████████████████  3,2 s   (as mais lentas)

Lição: a entrada é quase toda feita dos trechos enviados; mandar menos trechos
economiza mais que encurtar a resposta. Quase todo o tempo é a chamada ao LLM.
```

**A conta do custo**, passo a passo:

```
entrada: 911 tokens × US$ 0,80 ÷ 1.000.000 = US$ 0,000728 por pergunta
saída:    57 tokens × US$ 4,00 ÷ 1.000.000 = US$ 0,000230 por pergunta
total:                                        US$ 0,000958 por pergunta
× 1.000 perguntas                           ≈ US$ 0,96
```

**Como ler a latência:**
- **p50 = 0,78 s:** metade das perguntas foi respondida em menos de 0,78 s. É a experiência típica.
- **p95 = 3,2 s:** o tempo das perguntas mais lentas. Com 10 medidas, é a pior delas (a pergunta 10, cuja chamada ao LLM levou 3,2 s).
- **A busca quase não pesa:** 55 ms, porque roda no próprio computador. Quase todo o tempo é a chamada ao LLM (1,0 s em média).
- **Atenção à cota grátis:** numa medição anterior, duas perguntas esperaram 12 s e 14 s pelo limite da Groq (HTTP 429) e o p95 foi a 15 s. A espera é da cota, não do modelo: um plano pago acaba com ela.

**O que os números ensinam:**
- **Custo:** a entrada responde por 76% do custo, e ela é quase toda feita dos trechos que vão junto com a pergunta. A prova: quando o limite do "não sei" foi calibrado para o modelo local, trechos fracos deixaram de entrar no prompt, a entrada caiu de 1.170 ([antes](eval/results/poc-2026-12-04-before-threshold-fix.json)) para 911 tokens ([depois](eval/results/poc-2026-12-04.json)) e o custo de **US$ 1,20 para US$ 0,96** por 1.000 perguntas, sem perder citação certa (96%).
- **Latência:** streaming (o texto aparecendo aos poucos) e cache de perguntas repetidas melhoram a sensação de velocidade.
- **Qualidade:** qualquer troca para baratear (um modelo menor, menos trechos) precisa passar de novo pelo eval de 30 perguntas antes de valer.

Os cálculos têm teste: [conta do custo](tests/test_poc.py#L38), [tempo da busca separado do tempo do LLM](tests/test_poc.py#L15), [tokens lidos da resposta da API](tests/test_groq_client.py#L71).

## Por que indexação incremental com hash?

Cada pedaço do material ganha uma **impressão digital**: o SHA-256 do texto, junto com a data da redação e o modelo de embedding. Antes de processar, o sistema compara essa impressão com a da última vez. Se for igual, pula; se mudou, refaz só aquele pedaço; se sumiu, apaga.

```text
Cada pedaço ganha uma impressão digital (SHA-256). Não mudou? Nada é refeito.

  ECONOMIA              QUALIDADE             INTEGRIDADE           MANUTENÇÃO
  ────────              ─────────             ───────────           ──────────
  0 embeddings ao       segundos do salvar    falha no meio nunca   rodar de novo nunca
  reindexar sem         à resposta nova       marca texto velho     custa caro
  mudanças                                    como novo
                        sem trechos                                 monitor indexa
  1 seção editada       apagados na busca     rodar 10 vezes =      ao salvar
  = 1 embedding,                              rodar 1 vez
  não 28                sem vetores de 2                            log claro: "1
                        modelos misturados    reconstrói se o       atualizado, 17
  custo acompanha a                           banco sumir           ignorados"
  mudança, não o        sem duplicatas
  tamanho do acervo

Limite honesto: o hash detecta mudança; não protege contra quem consegue alterar data/.
```

<details>
<summary><b>Detalhes de cada vantagem</b></summary>

### 💰 Economia
O material de exemplo tem **28 pedaços**: 14 da lei (Arts. 1º a 4º e 6º inteiros, mais o Art. 5º dividido em 9 partes), 5 seções do resumo, 6 parágrafos da aula e 3 páginas do PDF.

| Sem hash (reindexa tudo) | Com hash (só o que mudou) |
|---|---|
| Editou 1 seção → 28 embeddings | Editou 1 seção → **1 embedding** |
| Rodar de novo sem mudanças → 28 embeddings (4 requisições) | Rodar de novo sem mudanças → **0 embeddings, 0 requisições** |
| Custo cresce com o **tamanho** do acervo | Custo cresce com o tamanho da **mudança** |

*Embedding* é o vetor de um pedaço; *requisição* é uma ida à API, que leva até 50 pedaços de uma vez. A cota e o custo contam os dois.

O plano gratuito do Gemini tem limites por minuto e por dia, e um acervo grande consumiria esses limites só para reprocessar o que já estava pronto. Quanto maior o acervo e menor a mudança, maior a economia.

### 🎯 Qualidade das respostas
- **Sempre atualizado:** com o monitor ligado, editar um artigo atualiza o banco em segundos, e a próxima pergunta já usa o texto novo. Lei alterada não continua sendo citada na versão antiga ([teste](tests/test_incremental.py#L57)).
- **Sem "fantasmas":** o que foi apagado do material sai do banco. Sem isso, o RAG continuaria citando uma regra que você removeu ([teste](tests/test_incremental.py#L72)).
- **Sem vetores misturados:** trocar o modelo de embedding força a reindexação. Vetores de modelos diferentes não se comparam, e misturá-los pioraria a busca **sem nenhuma mensagem de erro** ([teste](tests/test_incremental.py#L132)).
- **Sem duplicatas:** o ID de cada pedaço é estável (`arquivo::Art. 5º`), então reindexar substitui em vez de copiar. Duplicatas ocupariam as 3 vagas da busca com o mesmo texto ([teste](tests/test_incremental.py#L105)).

### 🛡️ Segurança e integridade dos dados
- **Falha sem dado errado:** o banco vetorial é gravado **antes** do registro. Se cair no meio, o registro continua com o estado antigo e a próxima execução refaz o trabalho. Na ordem inversa, o registro diria "já atualizado" para um texto velho, para sempre ([teste](tests/test_incremental.py#L92)).
- **Idempotente:** rodar uma vez ou dez vezes dá o mesmo resultado ([teste](tests/test_incremental.py#L105)).
- **Autorrecuperação:** se o banco de vetores (`vectors-local.db`) for apagado, o sistema percebe que o registro lembra de vetores que não existem e reconstrói ([teste](tests/test_incremental.py#L180)).
- **Arquivo ilegível não apaga nada:** um arquivo que não dá para ler (PDF corrompido, texto em outra codificação) é reportado e pulado; os pedaços dele que já estavam indexados ficam onde estão ([teste 1](tests/test_incremental.py#L152), [teste 2](tests/test_incremental.py#L206)).
- **Rastreabilidade:** o registro guarda quando cada pedaço foi indexado, de qual versão e com qual modelo.
- **Hash forte:** SHA-256. A chance de dois textos diferentes darem o mesmo hash é desprezível, menor que a de um meteoro cair no seu PC durante a indexação. (A Indexing API do LangChain usa SHA-1 por padrão, que o próprio LangChain avisa não ser resistente a colisões.)

> **Limite honesto:** aqui o hash serve para **detectar mudança**, não para proteger contra ataque. Quem consegue alterar os arquivos de `data/` consegue alterar o que o RAG responde. A proteção contra conteúdo malicioso nos trechos está no prompt (trechos são dados, não ordens).

### 😌 Qualidade de vida de quem mantém
- **Pode rodar sem medo:** "indexar de novo" nunca custa caro nem estraga nada ([teste](tests/test_incremental.py#L48)).
- **Log que explica o que aconteceu:** `1 atualizados, 17 ignorados, 0 removidos` diz exatamente o que mudou.
- **Monitor de pasta:** salvou o arquivo, está indexado. Ninguém precisa lembrar de rodar um comando ([teste](tests/test_watcher.py#L23)).

</details>

## Por que não se troca o modelo de embedding à toa

Cada modelo de embedding cria o seu próprio **espaço vetorial**, uma espécie de mapa de significados. No mapa do Gemini, "crase" cai num lugar; no do `multilingual-e5-large`, cai em outro, e nem o tamanho bate (3072 números contra 1024). Medir a distância entre um vetor de um mapa e um vetor do outro dá um resultado sem sentido.

Por isso **a pergunta precisa ser vetorizada pelo mesmo modelo que indexou os documentos**. Se os dois forem diferentes, o sistema não dá erro: ele devolve trechos errados com toda a confiança. É uma **perda silenciosa**, o pior tipo de falha num RAG.

Como o projeto se protege:
- O modelo faz parte da impressão digital de cada pedaço: trocou o modelo, tudo é reindexado ([teste](tests/test_incremental.py#L132)). A API `index()` do LangChain, no modo padrão, não percebe a troca ([teste](tests/test_langchain_indexing_api.py#L56)).
- **Embedding local por padrão** (fastembed + `multilingual-e5-large`): o texto não sai da máquina na indexação, o que permite usar material com direito autoral em `data/private/`. O Gemini continua disponível com `EMBED_PROVIDER=gemini`. Cada provedor tem o seu banco (`vectors.db` e `vectors-local.db`), então os dois espaços nunca se misturam ([teste](tests/test_embeddings.py#L33)).
- Na pergunta, os trechos encontrados ainda vão no prompt do LLM que escreve a resposta. Para nada sair da máquina, o LLM também teria que ser local.

### Exemplo: o que a troca de modelo causa se nada acompanhar

A pergunta faz o caminho de **ida e volta** pelo mesmo mapa: os documentos são vetorizados na ida (indexação) e a pergunta na volta (busca). Se só um lado muda de modelo, ou se algo calibrado no modelo antigo continua valendo, a comparação perde o sentido. Um exemplo medido neste projeto mostra o tamanho do estrago.

O RAG responde "não sei" quando nenhum trecho fica perto o bastante da pergunta. Esse "perto o bastante" é uma régua (um limite de distância) medida **com um modelo específico**. Com o Gemini, o limite era 0,35. Só que cada modelo espalha os vetores de um jeito:

```text
Cada modelo de embedding mede distância com a sua própria régua

Cada pergunta é comparada com o trecho mais próximo do material. Quanto menor a
distância, mais parecido. O limite (┃) separa "é do material" de "não sei".

  distância →     0,0       0,1       0,2       0,3       0,4
                  ┼─────────┼─────────┼─────────┼─────────┼─────

  Gemini                              ▓▓▓▓▓▓▓▓▓      ┃   ░░░░░
  limite 0,35                         material ≤ 0,28    fora ≥ 0,39

  e5 (local)                  ▓▓▓▓▓▓┃░░░●░░          ┆
  limite 0,184       material ≤ 0,182
                                     fora ≥ 0,187
                                        └ "bolo de cenoura": 0,225
                                                     └ se a régua do Gemini (0,35) fosse mantida

  ▓ perguntas do material   ░ perguntas fora do tema   ┃ limite medido   ┆ régua do outro modelo

Com a régua do Gemini no modelo local, "bolo de cenoura" (0,225) ficaria abaixo de 0,35 e
passaria como "do material". Nenhum erro apareceria: o RAG só começaria a responder o que
não está no material.
```

- **O que a troca causaria:** no modelo local, "receita de bolo de cenoura" fica a 0,225 do trecho mais próximo. Com a régua antiga (0,35), essa pergunta passaria como "do material" e iria para o LLM, em vez de receber "não sei".
- **Por que isso é grave:** nada dá erro. É a mesma **perda silenciosa** de usar modelos diferentes na ida e na volta: tudo parece funcionar, mas as respostas pioram sem aviso.
- **A lição:** trocar o modelo de embedding não é trocar uma peça. **Tudo que depende dele precisa ser refeito junto:** os vetores (reindexar), a pergunta (mesmo modelo) e as réguas (recalibrar).
- **Como o projeto garante isso:** o limite é **por modelo**. O comando `python -m src.cli calibrate` mede a distância das 27 perguntas do material e de 13 perguntas fora do tema e grava o ponto do meio ([resultado](eval/results/threshold-intfloat_multilingual-e5-large.json)). Um modelo sem limite medido **falha na hora**, com uma mensagem dizendo para calibrar ([teste](tests/test_embeddings.py#L56)), e um teste reproduz o caso do bolo de cenoura ([teste](tests/test_embeddings.py#L74)).
- **Limite honesto:** com o modelo local, a margem entre os dois grupos é estreita (0,182 contra 0,187). Mais perguntas de calibração dariam mais segurança; está nas limitações.

## Limitações do RAG (e como lidar com elas)

RAG não é mágica: troca "o modelo inventa" por "o modelo responde com o que a busca trouxer", e a busca também erra. Cada limitação abaixo tem o que **já está feito** (✓) e o **próximo passo** (→).

| Limitação | O que o projeto já faz (✓) | Próximo passo (→) |
|---|---|---|
| A busca pode trazer o trecho errado | chunk por estrutura, filtro por matéria, eval mede a citação | busca híbrida (palavra-chave + vetor) e reranking |
| Limite do "não sei" depende do modelo de embedding | limite calibrado por modelo; sem calibração, erro na hora | margem do e5 é estreita (0,005): mais perguntas de calibração |
| Só 3 trechos podem não bastar para perguntas amplas | k configurável; o juiz aponta respostas incompletas | k dinâmico conforme o tipo de pergunta |
| Pedaços desiguais (Art. 5º: 13.464 caracteres) | artigo longo dividido por incisos, com o caput | medir tokens por pedaço; 2 perguntas do Art. 5º ainda falham |
| O LLM ainda pode inventar | "só com os trechos", "não sei" sem LLM, juiz mede fidelidade | mais notas humanas para calibrar o juiz |
| Documento malicioso ("ignore as regras") | trechos tratados como dados, delimitados, com teste | filtro de conteúdo suspeito na ingestão |
| Material desatualizado | indexação incremental + monitor de pasta | — |
| Depende de serviços externos | embedding local; `LLMClient` trocável; nova tentativa em 429/503 | LLM numa nuvem corporativa (Azure OpenAI / Bedrock) ou local (Ollama) |
| Pergunta que não é de busca ("quantos artigos há?") | — | roteador manda para consulta estruturada (SQL) |

**Prova real, com antes e depois:** na primeira avaliação, as 3 falhas foram perguntas sobre o Art. 5º. A busca achava o artigo certo em 1º lugar, mas, com 13.464 caracteres, o vetor dele ficava "diluído" (distância 0,36 a 0,40, acima do limite de 0,35 que o Gemini usava). Dividi artigos longos em grupos de incisos, cada um com o caput, e juntei o parágrafo de 74 caracteres ao anterior. Resultado: citação certa de **89% para 96%**, falhas de **3 para 1**, sem mexer no limite. A pergunta que ainda falhava ("casa à noite", distância 0,377) ficou registrada como próximo passo; com o embedding local, são 2 falhas, ambas no Art. 5º. Detalhes em [docs/rag-limitations.md](docs/rag-limitations.md).

## De onde vem cada número

Todo número deste README pode ser reproduzido ou conferido:

| Número | O que é | Como conferir |
|---|---|---|
| **28 pedaços** | Todo o material de exemplo: 14 da lei (Arts. 1º–4º e 6º + 9 partes do Art. 5º), 5 seções do resumo, 6 parágrafos da aula, 3 páginas do PDF | `python -m src.cli index` → `sync: ... 28 ignorados` |
| **0 embeddings** ao reindexar | Nada mudou, então nada vai para a API | mesmo log acima; [teste](tests/test_incremental.py#L48) |
| **4 requisições** numa reindexação completa (com o Gemini) | Uma por arquivo; cada requisição leva até 50 pedaços | [`llm_client.py`](src/llm_client.py) (`embed_documents`) |
| **1 atualizado, 17 ignorados** | Edição da seção Crase com o monitor ligado, em 2026-11-27, quando o material tinha 18 pedaços | [jornada, etapa 2](docs/journey.md) |
| **0,35** (limite do "não sei" do Gemini) | Calibrado com o Gemini: trecho relevante a 0,20–0,28; fora do tema a 0,39–0,43 | [jornada, etapa 1](docs/journey.md) |
| **0,184** (limite do "não sei" do modelo local) | Meio do caminho entre 0,182 (pior pergunta do material) e 0,187 (melhor de fora) | `python -m src.cli calibrate` → [resultado](eval/results/threshold-intfloat_multilingual-e5-large.json) |
| **US$ 0,96**, **0,78 s**, **3,2 s** | Custo de 1.000 perguntas, p50 e p95 da PoC | `python -m src.cli poc` → [resultado](eval/results/poc-2026-12-04.json) |
| **13.464 e 74 caracteres** | O maior (Art. 5º inteiro) e o menor pedaço, antes da correção | [limitações, item 3](docs/rag-limitations.md) |
| Acerto **4,53 → 4,80 → 4,73 → 4,67**; citação certa **89% → 96%**; "não sei" indevido **3 → 1 → 2** | Rodadas do eval de 30 perguntas: antes e depois de dividir o Art. 5º (Gemini), depois da troca para o embedding local, e depois de renomear "tutor" para "RAG" no prompt | [`eval/results/`](eval/results/) (JSON de cada rodada) e [relatório](docs/assets/eval-report.md) |
| **0 vulnerabilidades** | `pip-audit` nas dependências, sem nenhum ignore | CI do GitHub em todo commit |
| **4 CVEs** do Chroma | Motivo da troca pelo sqlite-vec | [decisão 0003](docs/decisions/0003-chromadb-server-vulns.md) |
| **1.000 requisições/dia** (Groq) | Limite lido nos cabeçalhos da API nesta conta | [decisão 0004](docs/decisions/0004-groq-for-eval.md) |
| **75% / 79%** de concordância | Notas do juiz comparadas com as de uma pessoa em 8 respostas | [`eval/human_scores.jsonl`](eval/human_scores.jsonl) e [detalhes](docs/judge-agreement.md) |
| **156 testes**, **83%** de cobertura | Rodam com LLM e embedding falsos, sem rede | `pytest` |

## A jornada, etapa por etapa

1. **RAG simples, sem framework.** Cortei a lei por artigo, não por tamanho, para a citação ser exata. O modelo padrão do Gemini já não aceitava usuários novos; virou configuração no `.env`. Calibrei o "não sei" com distâncias reais: relevante a 0,20–0,28, fora do tema a 0,39–0,43, limite em 0,35.
2. **Indexação incremental.** Hash por pedaço e registro em SQLite: reindexar sem mudanças custa 0 embeddings. O `pip-audit` achou 4 vulnerabilidades sem correção no Chroma: troquei pelo sqlite-vec, e só um arquivo de código mudou. Uma revisão de pontos fracos corrigiu 6 falhas silenciosas, entre elas trocar o modelo de embedding sem reindexar.
3. **LangChain + PDFs.** Antes de usar a integração pronta, li o código instalado: o pacote estava em descontinuação e não tinha `delete()`. Usei só o núcleo e comparei a minha indexação com a Indexing API **rodando o `index()` de verdade em testes**.
4. **LLM-as-a-Judge.** A cota grátis do Gemini (20 por dia) não cobria o eval: o juiz foi para a Groq, com um modelo de outra família. O eval achou o problema que eu tinha só suspeitado: o Art. 5º, gigante, ficava "diluído". Dividi por incisos e a citação certa subiu de **89% para 96%**. Conferi o juiz à mão: **75%** de concordância em 8 respostas.
5. **Memória.** O RAG lembra os erros e abre a sessão oferecendo revisão. A pergunta de continuação ("e qual é a pena?") falhava na busca; reescrevê-la com o histórico levou o trecho certo do 3º para o 1º lugar.
6. **Roteador + agentes.** Explicador, gerador de questões e corretor, com toda saída do LLM validada. Responder "B" a uma questão não passa pelo LLM. Uma revisão com frases difíceis achou 4 bugs de contexto ("faz outra" sem assunto, resposta com justificativa não corrigida, entre outros); com o contexto da conversa, o roteador foi a **20 de 20**.
7. **API.** Contratos Pydantic, erros com código estável e o gabarito guardado no servidor. Os testes acharam um bug de desenho: a correção não registrava o erro na memória certa quando o cliente não repetia o `user_id`.
8. **Embedding local.** Para usar material com direito autoral sem enviá-lo a uma API, o embedding passou a rodar na máquina. A troca mostrou na prática que tudo que depende do modelo precisa acompanhá-lo, inclusive o limite do "não sei"; recalibrar virou o comando `calibrate`. O custo da PoC caiu de US$ 1,20 para US$ 0,96 por 1.000 perguntas.

Os detalhes, com números de antes e depois, estão em [docs/journey.md](docs/journey.md).

## Decisões técnicas

Além das escolhas em [Por que essas escolhas](#por-que-essas-escolhas):

- **Banco vetorial atrás de uma interface pequena:** trocar o Chroma pelo sqlite-vec mexeu em um arquivo de código só (`store.py`).
- **Indexação própria em vez da Indexing API do LangChain:** comparei as duas com [testes que rodam o `index()` de verdade](tests/test_langchain_indexing_api.py). Ver [langchain-comparison.md](docs/langchain-comparison.md).
- **Roteador explícito em vez de agente autônomo:** o fluxo é sempre "uma decisão e um especialista"; um roteador é mais barato, previsível e testável do que deixar o LLM escolher ferramentas livremente.
- **Trechos recuperados são dados, não ordens:** proteção contra prompt injection ([teste](tests/test_lc_chain.py#L71)).

## Como rodar

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env        # coloque a chave do LLM (GEMINI_API_KEY; ou GROQ_API_KEY com RAG_PROVIDER=groq)
python -m src.cli index            # indexa data/ (a 1ª vez baixa o modelo de embedding, 2,2 GB)
python -m src.cli ask "Quais são os fundamentos da República?"
python -m src.cli ask "Qual a negação de 'se estudo, sou aprovado'?" --subject raciocinio-logico
python -m src.cli watch            # reindexa sozinho quando um arquivo muda
python -m src.cli chat --user ana  # conversa com memória e agentes (use nomes fictícios)
python -m src.cli router-eval      # confere o roteador nos 20 casos
python -m src.cli eval             # LLM-as-a-Judge nas 30 perguntas (índice só público)
python -m src.cli poc              # custo, tokens e latência de 10 perguntas
python -m src.cli calibrate        # mede o limite do "não sei" do modelo de embedding
python -m src.cli serve            # sobe a API (documentação em http://127.0.0.1:8000/docs)
pytest                             # 156 testes, sem chamar a API
```

## Melhoria: o LLM numa nuvem corporativa (Azure OpenAI ou AWS Bedrock)

**Onde o projeto está hoje:** o embedding roda na máquina, então o material não sai dela na indexação. Mas, a cada pergunta, os 3 trechos encontrados vão no prompt para o LLM, que hoje é o Gemini ou a Groq, em planos gratuitos de API pública. Para um portfólio, serve. Para uma empresa com dados de alunos, não.

**O que muda numa nuvem corporativa:** o mesmo tipo de modelo, mas contratado dentro da conta de nuvem da empresa, com contrato e regras de uso de dados.

```text
  Hoje (portfólio)                          Melhoria (empresa)
  ────────────────                          ──────────────────
  pergunta + 3 trechos                      pergunta + 3 trechos
        │                                         │
        ▼                                         ▼
  API pública (Gemini / Groq)               conta da empresa na nuvem
  plano grátis, termos padrão               (Azure OpenAI ou AWS Bedrock)
                                            · contrato com o provedor da nuvem
                                            · dados não vão para quem fez o modelo
                                            · região escolhida pela empresa
                                            · retenção configurável
```

**O que cada um promete, segundo a documentação oficial (consultada em 2026-12-04):**

| | Azure OpenAI | AWS Bedrock |
|---|---|---|
| Treino com os seus dados | Prompts e respostas não treinam modelos sem a sua permissão ([fonte](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | A página de proteção de dados não fala de treino; confirmar no contrato ([fonte](https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html)) |
| Quem fez o modelo vê os dados? | Não: "NOT available to OpenAI" ([fonte](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | Não: os provedores de modelo não têm acesso a prompts e respostas ([fonte](https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html)) |
| Onde os dados são processados | Implantação padrão: na geografia escolhida; implantação "Global": em qualquer geografia ([fonte](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | Opção de processar só dentro de uma região ([fonte](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)) |
| Retenção | Guarda para monitorar abuso; existe opção modificada, com aprovação ([fonte](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | Configurável, inclusive sem retenção (modo "none") ([fonte](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)) |

**A ligação com a LGPD** (texto conferido na fonte oficial em 2026-12-04): o [art. 46](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709compilado.htm) exige "medidas de segurança, técnicas e administrativas" para proteger dados pessoais, observadas "desde a fase de concepção do produto" (§ 2º). O [art. 33](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709compilado.htm) só permite a transferência internacional em casos listados, por exemplo quando o controlador comprova garantias por "cláusulas contratuais" (inciso II). Contrato com o provedor, região escolhida e dados fora do treino são exatamente as peças que a empresa usa para cumprir isso. É por isso que uma empresa prefere Azure OpenAI ou Bedrock a uma API pública, mesmo pagando mais.

**Cuidados antes de escolher:**
- **Região:** nem todo modelo roda dentro da região de São Paulo; alguns só por roteamento global, que sai do país. Conferir a tabela de regiões ([Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html)).
- **"Global" barateia, mas espalha:** a implantação global do Azure pode processar em qualquer geografia. Para dado pessoal de aluno, preferir a regional.
- **Promessa de marketing não é contrato:** o que vale são os termos assinados. A tabela acima resume a documentação, não substitui o jurídico.

**Como seria no código:** o projeto já tem a interface `LLMClient` ([decisão 0004](docs/decisions/0004-groq-for-eval.md) trocou o juiz de provedor sem mexer no resto). Bastaria uma classe nova (por exemplo `BedrockClient`) e `RAG_PROVIDER=bedrock` no `.env`. Depois, rodar de novo o eval de 30 perguntas e a PoC, porque trocar o modelo pode mudar qualidade, custo e latência.

## Docker: o mesmo ambiente no PC, no CI e no servidor

**O problema que o Docker resolve:** o projeto roda no meu Windows com Python 3.13, mas o servidor costuma ser Linux, com outra versão do Python e outras bibliotecas do sistema. O `sqlite-vec` e o `fastembed` usam código nativo (compilado para cada sistema), então "funciona na minha máquina" não garante que funcione no servidor.

**O que é um container:** uma caixa com tudo que o programa precisa (sistema, Python, bibliotecas e código), descrita num arquivo, o [`Dockerfile`](Dockerfile). Quem tem Docker roda a mesma caixa, em qualquer máquina.

```text
  Sem Docker                               Com Docker
  ──────────                               ──────────
  meu PC: Windows, Python 3.13             meu PC  ─┐
  servidor: Linux, Python 3.11, outras     CI      ─┼─► a MESMA imagem: Linux,
            versões das bibliotecas        servidor ┘   Python 3.12, versões fixas
  → "funciona aqui, quebra lá"             → testada uma vez, roda igual em todo lugar
```

**Por que isso importa:**
- **Compatibilidade:** o servidor não precisa ter Python nem as bibliotecas certas, só o Docker. As versões vêm fixas no `requirements.txt` e na imagem base (`python:3.12-slim-bookworm`).
- **Prova no CI:** a cada commit, o GitHub constrói a imagem num Linux limpo e confere que as dependências carregam ([`ci.yml`](.github/workflows/ci.yml), job `docker`). Se uma atualização quebrar no Linux, o erro aparece antes de chegar ao servidor.
- **Implantação repetível:** subir uma versão nova é trocar a imagem; voltar atrás é usar a imagem anterior.

**Como a imagem foi pensada:**

| Escolha | Por quê | Prova |
|---|---|---|
| Sem `.env` e sem `data/private/` na imagem | Imagem pode ser compartilhada; segredo e material com direito autoral não | [`.dockerignore`](.dockerignore) e [teste](tests/test_docker.py#L13) |
| Usuário sem privilégio (`rag`), não root | Se alguém explorar a API, não manda no container | [teste](tests/test_docker.py#L19) e CI (`whoami`) |
| Modelo de embedding (2,2 GB) num volume, fora da imagem | A imagem fica pequena e o modelo baixa uma vez só | `FASTEMBED_CACHE_PATH=/cache` no [`Dockerfile`](Dockerfile) |
| Dependências instaladas antes do código | Mudar o código não reinstala tudo (cache de camadas): build mais rápido | ordem dos `COPY` no [`Dockerfile`](Dockerfile) |
| API em `0.0.0.0` só dentro do container; `-p 127.0.0.1:8000:8000` fora | A API não tem login: continua acessível só desta máquina | [teste](tests/test_cli.py#L96) do `--host` |

```powershell
docker build -t study-rag .
docker run --env-file .env -p 127.0.0.1:8000:8000 -v rag-model:/cache study-rag
```

Na primeira vez, o container baixa o modelo para o volume `rag-model`, indexa `data/` e sobe a API em `http://127.0.0.1:8000/docs`.

## Dados
No repositório, só material livre: legislação (sem direito autoral, Lei 9.610/98, art. 8º, IV) e textos sintéticos escritos para o projeto. Material com direito autoral (apostilas, PDFs de curso) fica só em `data/private/`, ignorado pelo Git; ele só é indexado com `--include-private`, e o eval, a PoC e a calibração usam um índice só público. Detalhes em [data/README.md](data/README.md).

## Transparência
Desenvolvido com auxílio de LLM, com outputs testados.

