# RAG com citação de fonte para documentos que mudam

> RAG que responde sobre documentos que mudam, sempre citando a fonte (artigo, seção ou página), e, quando a resposta não está no material, avisa que não encontrou em vez de inventar. Testado com dados públicos: leis, resumos, transcrições de aula e PDF.

[![CI](https://github.com/kainan-beep/rag-citacao-fonte/actions/workflows/ci.yml/badge.svg)](https://github.com/kainan-beep/rag-citacao-fonte/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Testes](https://img.shields.io/badge/testes-322-brightgreen)
![Cobertura](https://img.shields.io/badge/cobertura-86%25-brightgreen)

**Português** · [English](README.en.md)

![Demonstração: a pergunta sobre racismo recebe resposta com a fonte (Art. 5º); ao abrir a fonte aparece o inciso XLII; a pergunta sobre bolo de cenoura recebe o aviso de que não foi encontrada nos documentos](assets/demo.gif)

*A página de demonstração em `/`: resposta com a fonte, o trecho original para conferir e o aviso quando o material não traz a resposta.*

✅ As 7 etapas do [plano](document/other/plan.md) estão concluídas: RAG com citação, indexação incremental, LangChain, avaliação com LLM-as-a-Judge, memória, agentes e API. O passo a passo, com o que deu errado, está na [jornada](document/journey.md).

### Em 30 segundos

| | |
|---|---|
| **Qualidade** | citação certa em **96%** das 30 perguntas do eval; pergunta fora do material → avisa que não encontrou, sem inventar, em **100%** |
| **Custo** | **US$ 0,96** por 1.000 perguntas · resposta típica em **0,78 s** |
| **Privacidade** | embedding roda na máquina: o material não sai dela na indexação |
| **Engenharia** | 322 testes sem rede · CI em todo commit · imagem Docker testada no CI · `pip-audit` com 0 vulnerabilidades |

Cada número tem fonte: veja [De onde vem cada número](document/detalhes.md#de-onde-vem-cada-número).

**Índice:** [Problema](#o-problema) · [Onde se encaixa](#onde-se-encaixa) · [Exemplo](#exemplo-real) · [API](#api) · [Arquitetura](#arquitetura) · [Resultados](#resultados) · [Custo e latência](#avaliação-da-poc-custo-latência-e-qualidade) · [Limitações](#limitações-do-rag-e-como-lidar-com-elas) · [Como rodar](#como-rodar) · [Para aprofundar](#para-aprofundar)

## O problema
Conhecimento técnico e normativo vive espalhado em PDFs, manuais, políticas e normas que mudam com o tempo. Achar a resposta certa toma tempo, e um chatbot comum inventa a resposta sem dizer de onde tirou: num assunto técnico ou regulado, isso é pior do que não responder.

Este RAG responde **só com o que está nos documentos**, cita a fonte de cada afirmação (artigo, seção, parágrafo ou página), avisa que não encontrou quando o documento não traz a resposta (em vez de inventar uma) e se atualiza sozinho quando um arquivo muda. Para medir tudo isso com números reproduzíveis, ele foi testado com **dados públicos**: legislação brasileira (que é alterada), resumos (reescritos), transcrições de aula e um PDF.

## Onde se encaixa
O conjunto de teste é público, mas o desenho serve a qualquer área com documentos que mudam e perguntas que precisam de fonte:

| Situação | Documentos | Pergunta típica | O que deste projeto resolve |
|---|---|---|---|
| Catálogo técnico de produtos | bulas, fichas técnicas, manuais | "Qual a dose recomendada deste produto?" | resposta com a página do documento; se o documento não diz, avisa em vez de inventar |
| Políticas que mudam | políticas comerciais e de crédito, contratos-padrão | "Qual o prazo de pagamento nesta modalidade?" | indexação incremental: a versão nova substitui a antiga e a velha sai da busca |
| Procedimentos e segurança | procedimentos operacionais, normas internas | "Qual o procedimento de parada do equipamento?" | corte por seção e citação exata do procedimento |
| Treinamento de equipe | o mesmo material acima | "Me faz uma questão sobre este produto" | gerador de questões e corretor, com memória de acertos e erros por pessoa |
| Números do negócio | tabelas de vendas e estoque, não texto | "Quanto vendemos em março?" | o roteador manda para consulta SQL, não para o RAG (limitação já mapeada) |

**Para usar com outros documentos:** trocar `assets/data/` (cada pasta vira uma área), criar um chunker se o formato pedir, escrever as perguntas do eval com gabarito, recalibrar o limite do "não sei" (`python -m src.cli calibrate`) e usar o LLM numa [nuvem corporativa](document/detalhes.md#melhoria-o-llm-numa-nuvem-corporativa-azure-openai-ou-aws-bedrock). O código não muda.

## A solução
- **RAG com citação obrigatória:** o prompt exige que a resposta cite a fonte (artigo, seção, parágrafo ou página), e toda resposta vem com a lista dos trechos usados. Se nenhum trecho do material é parecido com a pergunta, responde "Não sei com base no material." sem nem chamar o LLM: melhor admitir que não encontrou do que inventar ([teste](tests/test_lc_chain.py#L63)).
- **Indexação incremental com hash:** só reprocessa o que mudou. Editou uma seção? 1 embedding, não 28 (o material inteiro).
- **Agentes especialistas:** um roteador manda cada mensagem para o **explicador**, o **gerador de questões** (múltipla escolha A–E com gabarito e referência, para treinar quem usa o material) ou o **corretor**, que registra seus erros na memória sozinho.
- **Memória por usuário:** numa sessão nova, o RAG lembra o que você errou ("Da última vez você errou: Art. 5º. Quer revisar?") e entende perguntas de continuação ("e qual é a pena?" depois de falar de racismo) ([teste 1](tests/test_memory.py#L52), [teste 2](tests/test_rewrite.py#L58)).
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
                                               │ Memória por usuário: acertos e   │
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

Em **`/`** fica uma página de demonstração: pergunta, resposta, fontes clicáveis que abrem o trecho que o LLM recebeu (para conferir que nada foi inventado) e o aviso de "não encontrei". É HTML, CSS e JavaScript puros, sem framework e sem dependência nova. A política de segurança (CSP) só aceita arquivos do próprio servidor, e todo texto vindo da API entra na tela como texto, nunca como HTML ([teste](tests/test_api.py#L250)).

| Endpoint | Entrada | Saída |
|---|---|---|
| `POST /ask` | `question` (3 a 500 caracteres), `subject` e `user_id` opcionais | resposta, citações, agente e como a pergunta foi entendida |
| `POST /quiz` | `topic`, `user_id` opcional | questão de múltipla escolha **sem o gabarito** e um `quiz_id` |
| `POST /grade` | `quiz_id` + `choice`, **ou** `answer` (afirmação livre) | veredito, explicação com referência e a alternativa certa |
| `DELETE /memory/{user_id}` | — | apaga a memória daquele id (LGPD); exige chave |
| `GET /metrics` | — | por endpoint: requisições, status, latência p50/p95/máx e taxa de "não encontrei" |
| `GET /metrics/prometheus` | — | as mesmas métricas no formato do Prometheus (contadores e histograma de latência) |
| `GET /health` | — | status, trechos indexados e modelo do RAG |

```text
SEQUÊNCIA: uma pergunta do começo ao fim (POST /ask)

 Navegador        API (FastAPI)        Retriever + sqlite-vec      LLM (Gemini/Groq)
     │                 │                         │                        │
     │ POST /ask ─────►│                         │                        │
     │                 │ chave? limite? teto?    │                        │
     │◄── 401/429/503 ─┤ (se barrar, para aqui)  │                        │
     │                 │ pergunta ──────────────►│                        │
     │                 │                         │ embedding local        │
     │                 │                         │ (texto não sai daqui)  │
     │                 │◄─ até 5 trechos + dist.┤                        │
     │                 │ nenhum perto o bastante?│                        │
     │◄─ "não sei" ────┤ (sem chamar o LLM)      │                        │
     │                 │ prompt: regras + trechos (como dados) + pergunta►│
     │                 │◄──────────────────────── resposta com [Art. 5º] ─┤
     │                 │ citações montadas da busca, não do modelo        │
     │◄── 200 ─────────┤ resposta + citações + trecho original            │
```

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
  403 questão de outro aluno · 502 saída inválida do LLM · 503 cota do LLM esgotada
  401 sem chave · 429 limite de perguntas · 503 demo_paused (teto do dia da demo)
```

```python
import httpx

quiz = httpx.post(
    "http://127.0.0.1:8000/quiz", json={"topic": "crase", "user_id": "usuario-demo"}
).json()
httpx.post("http://127.0.0.1:8000/grade", json={"quiz_id": quiz["quiz_id"], "choice": "C"}).json()
# formato da resposta: {"verdict": "correto" | "errado", "explanation": "...", "reference": "## Crase", "correct_choice": "C", ...}
```

- **O gabarito não sai do servidor:** `/quiz` só devolve o enunciado; a resposta certa aparece em `/grade`, e cada questão é corrigida uma vez ([teste](tests/test_api.py#L67)).
- **Entrada inválida → 422** dizendo o campo e o motivo ([teste](tests/test_api.py#L61)).
- **Chave de API:** com `RAG_API_KEYS` no `.env`, `/ask`, `/quiz` e `/grade` exigem o cabeçalho `X-API-Key` (chave ausente ou errada → 401, com a mesma mensagem; comparação em tempo constante) ([teste](tests/test_api.py#L182)). Sem chave configurada, o `serve` se recusa a subir fora de `127.0.0.1` ([teste](tests/test_cli.py#L149)). `/health` fica aberto para o healthcheck.
- **HTTPS fora da máquina:** em host exposto, o `serve` também exige HTTPS, com `--ssl-certfile`/`--ssl-keyfile` ou `--behind-tls-proxy` quando um proxy faz o HTTPS. Sem isso a chave trafegaria em texto ([teste](tests/test_cli.py#L173)).
- **Limite por chave:** 30 requisições por minuto por chave (`RAG_RATE_LIMIT`, ex.: `100/h`). Passou disso → 429 com `Retry-After`; uma chave vazada não esgota a cota do LLM dos outros clientes ([teste](tests/test_api.py#L203)).
- **Demo pública** (`RAG_PUBLIC_DEMO=1`, [decisão 0008](document/decisions/0008-public-demo.md)): aberta sem chave, com 5 perguntas/min por IP ([teste](tests/test_api.py#L288)), IP lido do último item do `X-Forwarded-For`, que é o que o proxy acrescenta ([teste](tests/test_api.py#L297)), teto de 200 perguntas/dia no total, depois 503 `demo_paused` até 00:00 UTC ([teste](tests/test_api.py#L308)), e memória desligada para visitantes ([teste](tests/test_api.py#L320)). Passo a passo: [deploy/huggingface/publish.md](deploy/huggingface/publish.md).
- **Métricas (`GET /metrics`):** por endpoint, quantas requisições, quais status, latência p50/p95/máx das últimas 1.000 e, no `/ask`, a taxa de "não encontrei" (o acervo cobre o que perguntam?) ([teste](tests/test_metrics.py#L25)). O erro 500 também conta ([teste](tests/test_metrics.py#L50)); URL desconhecida não, senão robô varrendo caminhos faria a memória crescer ([teste](tests/test_metrics.py#L43)). Cada requisição vira uma linha de log com rota, status e tempo. Para histórico, `GET /metrics/prometheus` expõe contadores e histograma cumulativos no formato que o Prometheus coleta, sem biblioteca nova ([teste](tests/test_metrics.py#L65)). O [Prometheus](https://prometheus.io/docs/introduction/overview/) é uma ferramenta gratuita de monitoramento: lê esse endpoint de tempos em tempos e guarda os números ao longo do tempo, para responder "a API ficou lenta ontem às 15h?", montar gráficos (no Grafana, por exemplo) e criar alertas. Ele não faz parte do projeto; a API só deixa os dados prontos.
- **Falha do LLM não derruba a API:** saída inválida → 502 `llm_invalid_output`; cota esgotada → 503 `llm_quota_exceeded`; erro inesperado → 500, com o traceback no log ([teste](tests/test_api.py#L113)).

## Arquitetura

O sistema faz duas coisas, em dois momentos diferentes:

```text
① INDEXAÇÃO: roda ao indexar, ou sozinha quando o monitor vê um arquivo salvo

  assets/data/<matéria>/   lei · resumo · aula · PDF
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
② RAG: roda a cada pergunta do usuário (cadeia LCEL do LangChain)

  "Quais são os Poderes da União?"
            │
            ▼
  ┌───────────────────┐
  │ 1. Query          │  a pergunta vira números com o MESMO modelo dos pedaços
  └─────────┬─────────┘  (outro modelo = outra régua: não dá para comparar)
            ▼
  ┌───────────────────┐
  │ 2. Retrieval      │  pega até 5 pedaços: os que estão perto do mais próximo
  └─────────┬─────────┘  (StudyRetriever: um BaseRetriever do LangChain sobre o sqlite-vec)
            │
            ├── nenhum pedaço com distância até 0,184? ──► "Não sei com base no material."
            │                                              (sem chamar o LLM)
            ▼
  ┌───────────────────┐
  │ 3. Prompt         │  regras + pedaços (como dados, não ordens) + pergunta
  └─────────┬─────────┘  (ChatPromptTemplate do LangChain, texto em config/prompts/)
            ▼
  ┌───────────────────┐
  │ 4. LLM            │  Gemini por padrão, ou Qwen3.8-27B na Groq (o dos números medidos)
  └─────────┬─────────┘  temperatura 0; trocável sem mexer na cadeia
            ▼
  ┌───────────────────┐
  │ 5. Grounding      │  resposta com [Art. 2º — arquivo]; a lista de citações
  └───────────────────┘  vem da busca, não do modelo
```

Na frente das duas fica a API:

```text
③ API: o que acontece antes de uma pergunta chegar ao RAG

  Página em /  ·  app  ·  curl
            │  POST /ask
            ▼
  ┌───────────────────┐
  │ 1. Chave          │  X-API-Key válida? (RAG_API_KEYS) → dono: passa direto na demo
  └─────────┬─────────┘  sem chave: 401, a não ser na demo pública (RAG_PUBLIC_DEMO=1)
            ▼
  ┌───────────────────┐
  │ 2. Limite         │  por chave (30/min) ou, na demo, por IP (5/min) → 429
  └─────────┬─────────┘  IP = último item do X-Forwarded-For (o que o proxy pôs)
            ▼
  ┌───────────────────┐
  │ 3. Demo           │  visitante pediu memória? 403 · teto do dia (200)? 503
  └─────────┬─────────┘  só pedido aceito gasta vaga do teto
            ▼
       etapa ② (RAG)  →  resposta + citações com o trecho original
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
| ② | **Retrieval** (busca por similaridade) | Acha os pedaços mais próximos da pergunta: se o melhor não estiver abaixo do limite calibrado para o modelo, responde "não sei"; senão, manda ao LLM os que estão a até 0,03 dele (no máximo 5) | [`lc/retriever.py`](src/lc/retriever.py) |
| ② | **Prompt** | Monta a mensagem para o modelo: as regras, os pedaços (como dados, não como ordens) e a pergunta | [`config/prompts/answer.md`](config/prompts/answer.md) |
| ② | **LLM** | O modelo (Gemini por padrão; ou Groq, OpenAI e Azure OpenAI, que falam o mesmo formato `/chat/completions` e usam um cliente só) escreve a resposta usando só os pedaços que recebeu. Troca com `RAG_PROVIDER` no `.env` ([teste](tests/test_openai_compat.py#L34)) | [`lc/chain.py`](src/lc/chain.py), [`openai_compat.py`](src/openai_compat.py) |
| ② | **Grounding** (citação) | A resposta cita a fonte no texto, e a lista de citações é montada a partir dos trechos usados, sem depender do modelo | [`lc/chain.py`](src/lc/chain.py) |

Os três caminhos de dados (indexar, perguntar e avaliar), com um diagrama para cada um, estão em **[document/architecture.md](document/architecture.md)**.

### Por que essas escolhas

| Escolha | Por quê | Evidência |
|---|---|---|
| **Cortar por estrutura** (artigo, seção, página), não por tamanho | A citação fica exata e um pedaço nunca mistura dois artigos. Artigo gigante é dividido por incisos, sempre com o caput | Dividir o Art. 5º levou a citação certa de 89% para 96% ([limitações](document/rag-limitations.md)) |
| **k dinâmico**: até 5 trechos, só os que estão a até 0,03 do melhor | Pergunta com um vencedor claro manda 1 trecho (mais barato); pergunta sobre artigo dividido manda as partes vizinhas. Com k = 3 fixo, a resposta de "casa à noite" (inciso XI, em 5º lugar) não chegava ao LLM ([teste](tests/test_dynamic_k.py#L38)) | Referência certa 26 → **27** de 27, resposta do Art. 5º no contexto 3/5 → **5/5**, custo igual: 2,19 → 2,22 trechos por pergunta ([experimento](document/results/dynamic-k-2026-12-05.json)) |
| **Limite do "não sei" de 0,184** | Ponto entre a pior pergunta do material (0,182) e a melhor de fora (0,187), medido com o modelo atual | [`python -m src.cli calibrate`](document/results/threshold-intfloat_multilingual-e5-large.json) e [teste](tests/test_embeddings.py#L64) |
| **Embedding local** `multilingual-e5-large` | O texto não sai da máquina (material com direito autoral), sem cota de API. Lê até 512 tokens: uma página inteira; modelos menores cortam em 128 | [decisão 0005](document/decisions/0005-local-embeddings.md) |
| **Temperatura 0** no RAG | A mesma pergunta dá a mesma resposta, o que torna o eval comparável entre rodadas | [`lc/chain.py`](src/lc/chain.py) |

## Resultados

| O quê | Número |
|---|---|
| Reindexar sem mudanças | **0 chamadas de embedding** (28 pedaços ignorados) |
| Editar 1 seção com o monitor ligado | **1 atualizado, 17 ignorados** (medido quando o material tinha 18 trechos, antes do PDF), e a próxima pergunta já usa o texto novo |
| Perguntas fora do material | "não sei" **sem chamar o LLM** |
| Vulnerabilidades em dependências (`pip-audit`) | **0**, sem nenhum ignore (troquei o Chroma pelo sqlite-vec, ver [decisão 0003](document/decisions/0003-chromadb-server-vulns.md)) |
| Testes | **322**, rodam em ~6 s sem gastar API, cobertura de 86% |
| Avaliação LLM-as-a-Judge (30 perguntas) | acerto **4,67** · citação **4,67** · fidelidade **5,0** (notas de 1 a 5). RAG Qwen e juiz gpt-oss, de outra família, na Groq ([decisão 0004](document/decisions/0004-groq-for-eval.md), [relatório](assets/eval-report.md), [histórico das rodadas](document/detalhes.md#de-onde-vem-cada-número)) |
| Citação certa, medida sem LLM | **89% → 96%** depois de dividir o Art. 5º · pergunta fora do material → avisa que não encontrou, sem inventar, em **100%** |
| "Não sei" indevido | **2** de 27 perguntas do material: a busca trouxe trechos do Art. 5º, mas não o inciso certo ([limitações](document/rag-limitations.md)) |
| Roteador (qual agente atende) | **20 de 20** frases para o agente certo, incluindo 10 difíceis (gíria, injeção, "faz outra", resposta com justificativa) que dependem do contexto da conversa ([casos](config/eval/router_cases.jsonl), [resultado](document/results/router-2026-12-04.json)) |
| Concordância juiz × pessoa | **75%** das notas iguais e **79%** com até 1 ponto de diferença, **em 8 respostas** avaliadas à mão ([detalhes](document/other/judge-agreement.md)) |

### E com 3.167 pedaços?
Os números acima usam só o material público (28 pedaços). Para ver se a busca aguenta um acervo maior, indexei **localmente** também os PDFs da minha faculdade, que uso para estudo pessoal. Eles têm direito autoral, por isso **não sobem ao GitHub** e **não vão para nenhum LLM**: a medição só faz busca na minha máquina (`python -m src.cli scale`). O resultado guarda só números agregados, sem trecho nem nome de arquivo ([resultado](document/results/scale-2026-12-04.json)).

As mesmas 27 perguntas do material e 43 fora do tema (inclusive "quase do tema", como direito fora dos artigos indexados), nos dois índices:

| | 28 pedaços (público) | 3.167 pedaços, limite 0,184 | 3.167 pedaços, limite 0,170 |
|---|---|---|---|
| Trecho certo entre os 3 primeiros (hit@3) | **96,3%** | **96,3%** | 88,9% |
| "Não sei" indevido | 0 de 27 | 0 de 27 | 2 de 27 |
| Fora do tema barrado pelo "não sei" | **95,3%** (2 de 43 passaram) | 81,4% (8 passaram) | **95,3%** (2 passaram) |
| Tempo da busca (p50) | 2,9 ms | 12,7 ms | 12,8 ms |

A busca não se perdeu no meio de 100 vezes mais pedaços. O que piorou foi o limite do "não sei", calibrado com 28 pedaços: com mais assunto no índice, mais perguntas de fora caem perto de algum trecho. Nenhum limite separa os dois grupos. Recalibrei para **0,170**: volta a barrar 95% das perguntas de fora, ao custo de 2 "não sei" indevidos (avisar que não encontrou é melhor do que responder fora do material). Lição: **o limite depende do acervo, não só do modelo**. O índice público segue com 0,184. O índice grande usa `RAG_DISTANCE_LIMIT=0.170` (ignorado no eval).

**Testei um reranker e ele não entrou.** Um segundo modelo (`bge-reranker-v2-m3`, local) relia os 10 melhores trechos e dava uma nota de relevância. O hit@3 ficou igual (26 de 27), as notas também não separaram os dois grupos (uma pergunta de fora teve nota maior que 3 do material) e cada pergunta ficou **~9,7 s** mais lenta na CPU ([resultado](document/results/rerank-2026-12-04.json), [script](scripts/rerank_experiment.py)). Mais custo sem ganho: fica o limite de distância.

## Avaliação da PoC: custo, latência e qualidade

**Como foi medido:** o comando `python -m src.cli poc --limit 10` fez 10 perguntas reais do eval ao RAG (modelo **Qwen3.8-27B**, rodando na Groq, com o embedding local) e anotou, para cada uma, o tempo e os tokens. A própria API da Groq informa os tokens de cada chamada, e o comando grava tudo em [`document/results/poc-2026-12-04.json`](document/results/poc-2026-12-04.json).

| O quê | Número | De onde vem |
|---|---|---|
| Tokens de entrada por pergunta | **911** (média) | Média da coluna `tokens_in` do [arquivo da medição](document/results/poc-2026-12-04.json) |
| Tokens de saída por pergunta | **57** (média) | Média da coluna `tokens_out` do mesmo arquivo |
| Preço da entrada | **US$ 0,80** por 1 milhão de tokens | [Tabela de modelos da Groq](https://console.groq.com/docs/models), linha `qwen/qwen3.8-27b`, consultada em 2026-12-04 |
| Preço da saída | **US$ 4,00** por 1 milhão de tokens | A mesma tabela |
| **Custo de 1.000 perguntas** | **US$ 0,96** | Conta abaixo |
| **Latência típica (p50)** | **0,78 s** | Campo `p50_total_s` do arquivo da medição |
| Latência das mais lentas (p95) | **3,2 s** | Campo `p95_total_s` |
| Tempo da busca | **55 ms** | Campo `avg_retrieval_s` |
| **Qualidade** | acerto **4,67** e fidelidade **5,0**, numa escala de 1 a 5 | [Relatório do eval](assets/eval-report.md): 30 perguntas avaliadas por outro modelo (gpt-oss-120b) |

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
- **Custo:** a entrada responde por 76% do custo, e ela é quase toda feita dos trechos que vão junto com a pergunta. A prova: quando o limite do "não sei" foi calibrado para o modelo local, trechos fracos deixaram de entrar no prompt, a entrada caiu de 1.170 ([antes](document/results/poc-2026-12-04-before-threshold-fix.json)) para 911 tokens ([depois](document/results/poc-2026-12-04.json)) e o custo de **US$ 1,20 para US$ 0,96** por 1.000 perguntas, sem perder citação certa (96%).
- **Latência:** streaming (o texto aparecendo aos poucos) e cache de perguntas repetidas melhoram a sensação de velocidade.
- **Qualidade:** qualquer troca para baratear (um modelo menor, menos trechos) precisa passar de novo pelo eval de 30 perguntas antes de valer.

Os cálculos têm teste: [conta do custo](tests/test_poc.py#L38), [tempo da busca separado do tempo do LLM](tests/test_poc.py#L15), [tokens lidos da resposta da API](tests/test_groq_client.py#L71).

## Limitações do RAG (e como lidar com elas)

RAG não é mágica: troca "o modelo inventa" por "o modelo responde com o que a busca trouxer", e a busca também erra. Cada limitação abaixo tem o que **já está feito** (✓) e o **próximo passo** (→).

| Limitação | O que o projeto já faz (✓) | Próximo passo (→) |
|---|---|---|
| A busca pode trazer o trecho errado | chunk por estrutura, filtro por matéria, eval mede a citação | busca híbrida e reranker testados: ganho só no índice pequeno ou nenhum ([híbrida](document/results/hybrid-2026-12-04.json), [escala](#e-com-3167-pedaços)) |
| Limite do "não sei" depende do modelo e do acervo | limite calibrado por modelo; sem calibração, erro na hora; `RAG_DISTANCE_LIMIT` para índice maior ([escala](#e-com-3167-pedaços)) | nenhum limite separa os grupos com 3.167 pedaços; reranker testado e descartado (lento, não separou): mais perguntas de calibração do acervo |
| Poucos trechos podem não bastar para perguntas amplas | k dinâmico (até 5, janela de 0,03 sobre o melhor), calibrado por modelo | calibrar com mais perguntas: 27 é pouco, e a janela pode estar ajustada a elas |
| Pedaços desiguais (Art. 5º: 13.464 caracteres) | artigo longo dividido por incisos, com o caput | medir tokens por pedaço; 2 perguntas do Art. 5º ainda falham |
| O LLM ainda pode inventar | "só com os trechos", "não sei" sem LLM, juiz mede fidelidade | mais notas humanas para calibrar o juiz |
| Documento malicioso ("ignore as regras") | trechos tratados como dados, delimitados, com teste; e na ingestão, trecho com cara de ordem ao modelo fica em quarentena, fora do índice ([teste](tests/test_screening.py#L30)). Padrões estreitos: 0 falsos positivos em 3.167 trechos ([teste](tests/test_screening.py#L50)) | ataque reescrito com outras palavras passa pelo filtro: a 1ª camada (prompt) continua necessária |
| Material desatualizado | indexação incremental + monitor de pasta | — |
| Depende de serviços externos | embedding local; Gemini, Groq, OpenAI ou Azure OpenAI pelo `.env`; nova tentativa em 429/503 | Bedrock ou LLM local (Ollama) |
| Pergunta que não é de busca ("quantos artigos há?") | reconhecida por regra estreita e respondida com SQL nos metadados, sem LLM ([teste](tests/test_catalog.py#L79)); com assunto ("quantos artigos tratam de X?") continua no RAG ([teste](tests/test_catalog.py#L70)) | contar por assunto (exige ler o conteúdo); listar incisos |

**Prova real, com antes e depois:** na primeira avaliação, as 3 falhas foram perguntas sobre o Art. 5º. A busca achava o artigo certo em 1º lugar, mas, com 13.464 caracteres, o vetor dele ficava "diluído" (distância 0,36 a 0,40, acima do limite de 0,35 que o Gemini usava). Dividi artigos longos em grupos de incisos, cada um com o caput, e juntei o parágrafo de 74 caracteres ao anterior. Resultado: citação certa de **89% para 96%**, falhas de **3 para 1**, sem mexer no limite. A pergunta que ainda falhava ("casa à noite", distância 0,377) ficou registrada como próximo passo; com o embedding local, são 2 falhas, ambas no Art. 5º. Detalhes em [document/rag-limitations.md](document/rag-limitations.md).

## Como rodar

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env        # coloque a chave do LLM (GEMINI_API_KEY; ou GROQ_API_KEY com RAG_PROVIDER=groq)
python -m src.cli index            # indexa assets/data/ (a 1ª vez baixa o modelo de embedding, 2,2 GB)
python -m src.cli ask "Quais são os fundamentos da República?"
python -m src.cli ask "Qual a negação de 'se estudo, sou aprovado'?" --subject raciocinio-logico
python -m src.cli watch            # reindexa sozinho quando um arquivo muda
python -m src.cli chat --user ana  # conversa com memória e agentes (use nomes fictícios)
python -m src.cli router-eval      # confere o roteador nos 20 casos
python -m src.cli eval             # LLM-as-a-Judge nas 30 perguntas (índice só público)
python -m src.cli poc              # custo, tokens e latência de 10 perguntas
python -m src.cli calibrate        # mede o limite do "não sei" do modelo de embedding
python -m src.cli serve            # sobe a API (documentação em http://127.0.0.1:8000/docs)
pytest                             # 322 testes, sem chamar a API
```

## Para aprofundar

- [Por que indexação incremental com hash?](document/detalhes.md#por-que-indexação-incremental-com-hash): economia, qualidade e integridade, com um teste para cada promessa.
- [Por que não se troca o modelo de embedding à toa](document/detalhes.md#por-que-não-se-troca-o-modelo-de-embedding-à-toa): ida e volta pelo mesmo modelo e o exemplo do "bolo de cenoura".
- [Melhoria: o LLM numa nuvem corporativa (Azure OpenAI ou AWS Bedrock)](document/detalhes.md#melhoria-o-llm-numa-nuvem-corporativa-azure-openai-ou-aws-bedrock): Azure × Bedrock com fontes oficiais e a ligação com a LGPD.
- [Docker: o mesmo ambiente no PC, no CI e no servidor](document/detalhes.md#docker-o-mesmo-ambiente-no-pc-no-ci-e-no-servidor): compatibilidade com o servidor, imagem sem root e sem segredo.
- [De onde vem cada número](document/detalhes.md#de-onde-vem-cada-número): a fonte de cada número deste README.
- [A jornada, etapa por etapa](document/detalhes.md#a-jornada-etapa-por-etapa): as 8 etapas, com o que deu errado.
- [Decisões técnicas](document/detalhes.md#decisões-técnicas): por que roteador explícito, indexação própria e banco atrás de interface.

## Privacidade e LGPD

| Cuidado | Como o projeto faz | Prova |
|---|---|---|
| **Minimização** | A memória guarda só um id escolhido pelo cliente (letras, números, `-` e `_`), sem nome, e-mail ou CPF; a documentação da API pede ids fictícios | [`schemas.py`](src/api/schemas.py) |
| **Direito de eliminação** (art. 18, VI) | `DELETE /memory/{user_id}` apaga a conversa, o histórico de estudo e as questões pendentes daquele id, e só dele; o SQLite sobrescreve o que apaga (`secure_delete`) | [teste](tests/test_memory.py#L95), [teste da API](tests/test_api.py#L363) |
| **Visitante anônimo** | Na demo pública a memória fica desligada: nada de quem visita é gravado, e sem chave ninguém apaga a memória de outro | [teste](tests/test_api.py#L320), [teste](tests/test_api.py#L371) |
| **Texto não sai da máquina** | O embedding roda localmente; ao LLM só vão a pergunta e os trechos usados (no máximo 5) | [decisão 0005](document/decisions/0005-local-embeddings.md) |
| **Material de terceiros** | PDFs com direito autoral ficam em `assets/data/private/`, fora do Git e da imagem Docker (o CI confere) | [`.gitignore`](.gitignore), [CI](.github/workflows/ci.yml) |
| **Segredos** | Chaves só no `.env` (fora do Git); chave de API comparada em tempo constante e nunca repetida em mensagem de erro | [`auth.py`](src/api/auth.py) |
| **Criptografia em repouso** | Com `RAG_MEMORY_KEY`, a conversa é cifrada (Fernet) e o `user_id` vira pseudônimo (HMAC): o arquivo não mostra o que foi dito nem quem disse ([teste](tests/test_memory_crypto.py#L26)). Banco antigo é migrado na 1ª abertura, sem sobrar texto em página livre ([teste](tests/test_memory_crypto.py#L37)); chave errada falha na abertura, em vez de a memória parecer vazia ([teste](tests/test_memory_crypto.py#L57)) | [`store.py`](src/memory/store.py) |

Limite conhecido: sem prazo de retenção (a memória fica até o aluno pedir para apagar), e a criptografia é opcional: sem `RAG_MEMORY_KEY`, o arquivo fica em texto puro. Perder a chave é perder a memória.

## Dados
No repositório, só material livre: legislação (sem direito autoral, Lei 9.610/98, art. 8º, IV) e textos sintéticos escritos para o projeto. Material com direito autoral (apostilas, PDFs de curso) fica só em `assets/data/private/`, ignorado pelo Git; ele só é indexado com `--include-private`, e o eval, a PoC e a calibração usam um índice só público. Detalhes em [assets/data/README.md](assets/data/README.md).

## Transparência
Desenvolvido com auxílio de LLM, com outputs testados.

