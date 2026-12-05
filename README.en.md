# Source-citing RAG for documents that change

> A RAG that answers about documents that change, always citing the source (article, section or page), and, when the answer isn't in the material, says it couldn't find it instead of making one up. Tested on public data: laws, notes, lecture transcripts and a PDF.

[![CI](https://github.com/kainan-beep/rag-citacao-fonte/actions/workflows/ci.yml/badge.svg)](https://github.com/kainan-beep/rag-citacao-fonte/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Tests](https://img.shields.io/badge/tests-322-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-86%25-brightgreen)

[Português](README.md) · **English**

![Demo: the racism question gets an answer citing its source (Art. 5); opening the source shows clause XLII; the carrot cake question gets the notice that it was not found in the documents](assets/demo.gif)

*The demo page at `/` (in Portuguese): answer with its source, the original passage to check it, and the notice when the material has no answer.*

✅ All 7 stages of the [plan](document/other/plan.md) are done: RAG with citations, incremental indexing, LangChain, LLM-as-a-Judge evaluation, memory, agents and an API. The step-by-step story, including what went wrong, is in the [journey](document/journey.md) (in Portuguese).

### In 30 seconds

| | |
|---|---|
| **Quality** | correct citation in **96%** of the 30 eval questions; off-material question → says it couldn't find it, without making things up, in **100%** |
| **Cost** | **US$ 0.96** per 1,000 questions · typical answer in **0.78 s** |
| **Privacy** | embedding runs on the machine: the material doesn't leave it during indexing |
| **Engineering** | 322 tests with no network · CI on every commit · Docker image tested in CI · `pip-audit` with 0 vulnerabilities |

Every number is sourced: see [Where each number comes from](document/details.en.md#where-each-number-comes-from).

**Contents:** [Problem](#the-problem) · [Where it fits](#where-it-fits) · [Example](#real-example) · [API](#api) · [Architecture](#architecture) · [Results](#results) · [Cost and latency](#poc-evaluation-cost-latency-and-quality) · [Limitations](#rag-limitations-and-how-this-project-handles-them) · [How to run](#how-to-run) · [Going deeper](#going-deeper)

> The RAG works in Portuguese (the test data is Brazilian law and course material), so examples below are kept in Portuguese with translations.

## The problem
Technical and regulatory knowledge lives scattered across PDFs, manuals, policies and rules that change over time. Finding the right answer takes time, and a regular chatbot makes up an answer without saying where it came from: on a technical or regulated subject, that is worse than not answering.

This RAG answers **only from the documents**, cites the source of every claim (article, section, paragraph or page), says it couldn't find it when the documents don't have the answer (instead of making one up), and updates itself when a file changes. To measure all of this with reproducible numbers, it was tested on **public data**: Brazilian legislation (which gets amended), notes (rewritten), lecture transcripts and a PDF.

## Where it fits
The test set is public, but the design fits any area with documents that change and questions that need a source:

| Situation | Documents | Typical question | What this project solves |
|---|---|---|---|
| Technical product catalog | labels, data sheets, manuals | "What is this product's recommended rate?" | answer with the document page; if the document doesn't say, it says so instead of guessing |
| Policies that change | commercial and credit policies, standard contracts | "What is the payment deadline for this option?" | incremental indexing: the new version replaces the old one, and the old one leaves search |
| Procedures and safety | operating procedures, internal rules | "What is the equipment shutdown procedure?" | section-based chunking and exact citation of the procedure |
| Team training | the same material | "Quiz me on this product" | quiz generator and grader, with per-person memory of hits and misses |
| Business numbers | sales and inventory tables, not text | "How much did we sell in March?" | the router sends it to a SQL query, not to the RAG (known limitation) |

**To use it with other documents:** swap `assets/data/` (each folder becomes an area), add a chunker if the format needs it, write eval questions with answers, recalibrate the "I don't know" threshold (`python -m src.cli calibrate`) and run the LLM in a [corporate cloud](document/details.en.md#improvement-the-llm-in-a-corporate-cloud-azure-openai-or-aws-bedrock). The code doesn't change.

## The solution
- **RAG with mandatory citations:** the prompt requires the answer to cite its source (article, section, paragraph or page), and every answer ships with the list of chunks used. If no chunk is similar to the question, it answers "Não sei com base no material." (I don't know based on the material) without even calling the LLM: better to admit it found nothing than to make something up ([test](tests/test_lc_chain.py#L63)).
- **Hash-based incremental indexing:** only what changed is reprocessed. Edited one section? 1 embedding, not 28 (the whole material).
- **Specialist agents:** a router sends each message to the **explainer**, the **quiz generator** (to train whoever uses the material; multiple choice A–E with answer key and source) or the **grader**, which records your mistakes in memory on its own.
- **Per-user memory:** in a new session, the RAG remembers what you got wrong ("Last time you got Art. 5 wrong. Want to review?") and understands follow-up questions ("and what's the penalty?" after talking about racism) ([test 1](tests/test_memory.py#L52), [test 2](tests/test_rewrite.py#L58)).
- **LLM-as-a-Judge evaluation:** 30 questions with answer keys, scores per subject and an objective metric that doesn't depend on an LLM.

```text
AGENTS: who handles each message

  Message: "me faz uma questão sobre crase" (quiz me on crase)
      │
      ▼
  ┌─ ROUTER (cheapest path first) ─────────────────────────────────────────┐
  │ 1. No-LLM shortcut: pending quiz + just "B" → grader                   │
  │ 2. LLM with validated JSON, seeing context ("make another")            │
  │ 3. LLM failed? → "explain": RAG never goes down for it                 │
  └──────────┬─────────────────────────┬─────────────────────────┬─────────┘
             ▼                         ▼                         ▼
  ┌────────────────────┐    ┌────────────────────┐    ┌────────────────────┐
  │ Explainer          │    │ Quiz generator     │    │ Grader             │
  │ RAG with citation  │    │ A–E questions      │    │ compares with      │
  │ + memory           │    │ with answer key    │    │ the answer key     │
  └────────────────────┘    └────────────────────┘    └──────────┬─────────┘
                                                                 ▼
                                               ┌──────────────────────────────────┐
                                               │ Per-user memory: hits and        │
                                               │ mistakes ("Last time you         │
                                               │ missed Art. 5. Review it?")      │
                                               └──────────────────────────────────┘

Result: 20 out of 20 messages to the right agent, including slang, injection and "make another".
```

## Real example

```text
$ python -m src.cli ask "Como a Constituição protege os dados pessoais e qual princípio
  de segurança garante que só quem tem autorização acesse a informação?"
  (How does the Constitution protect personal data, and which security principle ensures
   only authorized people access information?)

A Constituição protege os dados pessoais ao assegurar, nos termos da lei, o direito à
proteção dos dados pessoais, inclusive nos meios digitais
[Art. 5º — direito-constitucional/cf88-arts-1-6.txt].

O princípio de segurança que garante que só quem tem autorização acessa a informação é
a confidencialidade [parágrafo 2 — informatica/aula-seguranca-informacao.txt].

Citações:
  - [informatica] parágrafo 2 — informatica/aula-seguranca-informacao.txt
  - [direito-constitucional] Art. 5º — direito-constitucional/cf88-arts-1-6.txt
```

One question, **two sources of different kinds** (a law and a lecture transcript), each claim with its own citation.

## API

`python -m src.cli serve` starts the API at `http://127.0.0.1:8000`. Interactive docs, generated from the Pydantic contracts, live at **`/docs`**.

**`/`** serves a demo page: question, answer, clickable sources that open the passage the LLM received (to check nothing was made up) and the "not found" notice. Plain HTML, CSS and JavaScript, no framework and no new dependency. The security policy (CSP) only allows files from the server itself, and every piece of text from the API goes on screen as text, never as HTML ([test](tests/test_api.py#L250)).

| Endpoint | Input | Output |
|---|---|---|
| `POST /ask` | `question` (3 to 500 chars), optional `subject` and `user_id` | answer, citations, agent and how the question was understood |
| `POST /quiz` | `topic`, optional `user_id` | a multiple-choice question **without the answer key**, plus a `quiz_id` |
| `POST /grade` | `quiz_id` + `choice`, **or** `answer` (a free-form claim) | verdict, explanation with source and the correct option |
| `DELETE /memory/{user_id}` | — | erases that id's memory (LGPD); needs a key |
| `GET /metrics` | — | per endpoint: requests, status codes, p50/p95/max latency and "not found" rate |
| `GET /metrics/prometheus` | — | the same metrics in Prometheus format (counters and latency histogram) |
| `GET /health` | — | status, indexed chunks and RAG model |

```text
SEQUENCE: one question end to end (POST /ask)

 Browser          API (FastAPI)        Retriever + sqlite-vec      LLM (Gemini/Groq)
     │                 │                         │                        │
     │ POST /ask ─────►│                         │                        │
     │                 │ key? rate? daily cap?   │                        │
     │◄── 401/429/503 ─┤ (if blocked, stops here)│                        │
     │                 │ question ──────────────►│                        │
     │                 │                         │ local embedding        │
     │                 │                         │ (text stays here)      │
     │                 │◄─ up to 5 chunks+dist.─┤                        │
     │                 │ none close enough?      │                        │
     │◄─ "don't know" ─┤ (no LLM call)           │                        │
     │                 │ prompt: rules + chunks (as data) + question ────►│
     │                 │◄─────────────────────── answer with [Art. 5º] ───┤
     │                 │ citations built from the search, not the model   │
     │◄── 200 ─────────┤ answer + citations + original excerpt            │
```

```text
API: the answer key never leaves the server

   Client (app)                          Server (FastAPI)
     │                                              │
     │ 1. POST /quiz {"topic": "crase"}             │  picks a question and KEEPS the key
     │ ───────────────────────────────────────────► │
     │ 2. 200: question + A–E + quiz_id             │  the key is not sent
     │ ◄─────────────────────────────────────────── │
     │ 3. POST /grade {quiz_id, "choice": "C"}      │  grades it only once
     │ ───────────────────────────────────────────► │
     │ 4. 200: verdict + explanation + reference    │  records the hit or miss in memory
     │ ◄─────────────────────────────────────────── │

When something goes wrong, the API answers with a stable code instead of crashing:
  422 invalid input · 404 already graded · 500 unexpected error (logged)
  403 another student's quiz · 502 invalid LLM output · 503 LLM quota exhausted
  401 no key · 429 rate limited · 503 demo_paused (demo's daily cap)
```

```python
import httpx

quiz = httpx.post(
    "http://127.0.0.1:8000/quiz", json={"topic": "crase", "user_id": "usuario-demo"}
).json()
httpx.post("http://127.0.0.1:8000/grade", json={"quiz_id": quiz["quiz_id"], "choice": "C"}).json()
# response shape: {"verdict": "correto" | "errado", "explanation": "...", "reference": "## Crase", "correct_choice": "C", ...}
```

- **The answer key never leaves the server:** `/quiz` returns only the question; the right answer shows up in `/grade`, and each quiz can be graded once ([test](tests/test_api.py#L67)).
- **Invalid input → 422** naming the field and the reason ([test](tests/test_api.py#L61)).
- **API key:** with `RAG_API_KEYS` in `.env`, `/ask`, `/quiz` and `/grade` require the `X-API-Key` header (missing or wrong key → 401, same message for both; constant-time comparison) ([test](tests/test_api.py#L182)). With no key configured, `serve` refuses to start outside `127.0.0.1` ([test](tests/test_cli.py#L149)). `/health` stays open for the healthcheck.
- **HTTPS off this machine:** on an exposed host, `serve` also requires HTTPS, via `--ssl-certfile`/`--ssl-keyfile` or `--behind-tls-proxy` when a proxy handles HTTPS. Otherwise the key would travel in plain text ([test](tests/test_cli.py#L173)).
- **Per-key limit:** 30 requests per minute per key (`RAG_RATE_LIMIT`, e.g. `100/h`). Beyond that → 429 with `Retry-After`; a leaked key can't drain the other clients' LLM quota ([test](tests/test_api.py#L203)).
- **Metrics (`GET /metrics`):** per endpoint, request count, status codes, p50/p95/max latency over the last 1,000 and, on `/ask`, the "not found" rate (does the corpus cover what people ask?) ([test](tests/test_metrics.py#L25)). 500 errors count too ([test](tests/test_metrics.py#L50)); unknown URLs don't, or bots scanning paths would grow memory ([test](tests/test_metrics.py#L43)). Each request becomes a log line with route, status and time. For history, `GET /metrics/prometheus` exposes cumulative counters and histogram in the format Prometheus scrapes, with no new library ([test](tests/test_metrics.py#L65)). [Prometheus](https://prometheus.io/docs/introduction/overview/) is a free monitoring tool: it reads this endpoint every few seconds and stores the numbers over time, so you can ask "was the API slow yesterday at 3 pm?", draw charts (e.g. in Grafana) and set alerts. Prometheus itself isn't part of the project; the API only exposes the data.
- **Public demo** (`RAG_PUBLIC_DEMO=1`, [decision 0008](document/decisions/0008-public-demo.md)): open without a key, 5 questions/min per IP ([test](tests/test_api.py#L288)), IP taken from the last `X-Forwarded-For` entry, the one the proxy appends ([test](tests/test_api.py#L297)), a cap of 200 questions/day in total, then 503 `demo_paused` until 00:00 UTC ([test](tests/test_api.py#L308)), and memory off for visitors ([test](tests/test_api.py#L320)). Steps: [deploy/huggingface/publish.md](deploy/huggingface/publish.md).
- **LLM failures don't take the API down:** invalid output → 502 `llm_invalid_output`; quota exhausted → 503 `llm_quota_exceeded`; unexpected error → 500, with the traceback in the log ([test](tests/test_api.py#L113)).

## Architecture

The system does two things, at two different moments:

```text
① INDEXING: runs on index, or by itself when the watcher sees a saved file

  assets/data/<subject>/   law · notes · lecture · PDF
            │
            ▼
  ┌───────────────────┐
  │ 1. Ingestion      │  reads the files; the folder sets the subject
  └─────────┬─────────┘
            ▼
  ┌───────────────────┐
  │ 2. Chunking       │  splits by structure: law → article, notes → section,
  └─────────┬─────────┘  lecture → paragraph, PDF → page
            ▼
  ┌───────────────────┐
  │ 3. Hash           │  SHA-256 + date + model: same as last time? skip
  └─────────┬─────────┘  (edited 1 section → 1 updated, 17 skipped)
            ▼
  ┌───────────────────┐
  │ 4. Embedding      │  text → 1024 numbers (multilingual-e5-large)
  └─────────┬─────────┘  runs on the machine: the text never leaves it
            ▼
  ┌───────────────────┐
  │ 5. Vector store   │  sqlite-vec: stores vectors and finds the nearest ones
  └───────────────────┘
```

```text
② RAG: runs for every user question (LangChain LCEL chain)

  "Quais são os Poderes da União?" (what are the branches of government?)
            │
            ▼
  ┌───────────────────┐
  │ 1. Query          │  the question becomes numbers with the SAME model as the chunks
  └─────────┬─────────┘  (another model = another ruler: not comparable)
            ▼
  ┌───────────────────┐
  │ 2. Retrieval      │  takes up to 5 chunks: those close to the nearest one
  └─────────┬─────────┘  (StudyRetriever: a LangChain BaseRetriever over sqlite-vec)
            │
            ├── no chunk within distance 0.184? ──► "Não sei com base no material."
            │                                        (I don't know; no LLM call)
            ▼
  ┌───────────────────┐
  │ 3. Prompt         │  rules + chunks (as data, not orders) + question
  └─────────┬─────────┘  (LangChain ChatPromptTemplate, text in config/prompts/)
            ▼
  ┌───────────────────┐
  │ 4. LLM            │  Gemini by default, or Qwen3.8-27B on Groq (used for the measured numbers)
  └─────────┬─────────┘  temperature 0; swappable without touching the chain
            ▼
  ┌───────────────────┐
  │ 5. Grounding      │  answer with [Art. 2º — file]; the citation list
  └───────────────────┘  comes from retrieval, not from the model
```

In front of both sits the API:

```text
③ API: what happens before a question reaches the RAG

  Page at /  ·  app  ·  curl
            │  POST /ask
            ▼
  ┌───────────────────┐
  │ 1. Key            │  valid X-API-Key? (RAG_API_KEYS) → owner: skips the demo limits
  └─────────┬─────────┘  no key: 401, unless in the public demo (RAG_PUBLIC_DEMO=1)
            ▼
  ┌───────────────────┐
  │ 2. Rate limit     │  per key (30/min) or, in the demo, per IP (5/min) → 429
  └─────────┬─────────┘  IP = last X-Forwarded-For entry (the one the proxy added)
            ▼
  ┌───────────────────┐
  │ 3. Demo           │  visitor asked for memory? 403 · daily cap (200)? 503
  └─────────┬─────────┘  only accepted requests use up the cap
            ▼
       stage ② (RAG)  →  answer + citations with the original excerpt
```

The link between them is the **vector store**: stage ① writes the chunks into it, and stage ② searches them.

| Stage | Technical term | What it does, in plain words | Where in the code |
|---|---|---|---|
| ① | **Ingestion** | Reads each subject's files, text or PDF | [`ingest/loader.py`](src/ingest/loader.py) |
| ① | **Chunking** | Cuts the material into pieces that make sense on their own: an article, a section, a page | [`ingest/chunkers.py`](src/ingest/chunkers.py) |
| ① | **Incremental indexing** | Takes a "fingerprint" (SHA-256 hash) of each chunk; if it matches last time's, skips it | [`ingest/incremental.py`](src/ingest/incremental.py) |
| ① | **Embedding** | Turns text into a list of numbers; texts with similar meaning become similar numbers. Runs on the machine itself (`multilingual-e5-large`); Gemini is optional | [`embeddings.py`](src/embeddings.py) |
| ① | **Vector store** | Stores those numbers and quickly finds the most similar ones | [`retrieval/store.py`](src/retrieval/store.py) |
| ② | **Query embedding** | The question goes through the same process and becomes numbers too | [`lc/retriever.py`](src/lc/retriever.py) |
| ② | **Retrieval** (similarity search) | Finds the chunks closest to the question: if the best one is not below the threshold calibrated for the model, answers "I don't know"; otherwise sends the LLM those within 0.03 of it (at most 5) | [`lc/retriever.py`](src/lc/retriever.py) |
| ② | **Prompt** | Builds the message for the model: rules, chunks (as data, not orders) and the question | [`config/prompts/answer.md`](config/prompts/answer.md) |
| ② | **LLM** | The model (Gemini by default; or Groq, OpenAI and Azure OpenAI, which share the `/chat/completions` format and one client) writes the answer using only the chunks it got. Switch with `RAG_PROVIDER` in `.env` ([test](tests/test_openai_compat.py#L34)) | [`lc/chain.py`](src/lc/chain.py), [`openai_compat.py`](src/openai_compat.py) |
| ② | **Grounding** (citation) | The answer cites the source inline, and the citation list is built from the chunks used, not by the model | [`lc/chain.py`](src/lc/chain.py) |

The three data paths (indexing, asking and evaluating), each with its own diagram, are in **[document/architecture.md](document/architecture.md)**.

### Why these choices

| Choice | Why | Evidence |
|---|---|---|
| **Split by structure** (article, section, page), not by size | Citations stay exact and a chunk never mixes two articles. A huge article is split by clauses, always with its opening text | Splitting Art. 5 raised correct citations from 89% to 96% ([limitations](document/rag-limitations.md)) |
| **Dynamic k**: up to 5 chunks, only those within 0.03 of the best | A question with a clear winner sends 1 chunk (cheaper); a question about a split article sends the neighboring parts. With a fixed k = 3, the "house at night" answer (item XI, ranked 5th) never reached the LLM ([test](tests/test_dynamic_k.py#L38)) | Right reference 26 → **27** of 27, Art. 5 answer in context 3/5 → **5/5**, same cost: 2.19 → 2.22 chunks per question ([experiment](document/results/dynamic-k-2026-12-05.json)) |
| **"I don't know" threshold of 0.184** | Midpoint between the worst in-material question (0.182) and the best off-topic one (0.187), measured with the current model | [`python -m src.cli calibrate`](document/results/threshold-intfloat_multilingual-e5-large.json) and [test](tests/test_embeddings.py#L64) |
| **Local embedding** `multilingual-e5-large` | Text never leaves the machine (copyrighted material), no API quota. Reads up to 512 tokens: a whole page; smaller models cut at 128 | [decision 0005](document/decisions/0005-local-embeddings.md) |
| **Temperature 0** for the RAG | The same question gets the same answer, so eval runs are comparable | [`lc/chain.py`](src/lc/chain.py) |

## Results

| What | Number |
|---|---|
| Re-indexing with no changes | **0 embedding calls** (28 chunks skipped) |
| Editing 1 section with the folder watcher on | **1 updated, 17 skipped** (measured when the material had 18 chunks, before the PDF), and the next question already uses the new text |
| Questions outside the material | "I don't know" **without calling the LLM** |
| Dependency vulnerabilities (`pip-audit`) | **0**, with no ignores (Chroma was replaced by sqlite-vec, see [decision 0003](document/decisions/0003-chromadb-server-vulns.md)) |
| Tests | **322**, run in ~6 s without any API calls, 86% coverage |
| LLM-as-a-Judge evaluation (30 questions) | correctness **4.67** · citation **4.67** · faithfulness **5.0** (1–5 scale). Qwen RAG and a gpt-oss judge, from another model family, on Groq ([decision 0004](document/decisions/0004-groq-for-eval.md), [report](assets/eval-report.md), [run history](document/details.en.md#where-each-number-comes-from)) |
| Correct citation, measured without an LLM | **89% → 96%** after splitting Art. 5 · off-material questions → "I don't know" in **100%** |
| Wrong "I don't know" answers | **2** out of 27 in-material questions: retrieval brought Art. 5 passages, but not the right clause ([limitations](document/rag-limitations.md)) |
| Router (which agent handles it) | **20 out of 20** messages to the right agent, including 10 hard ones (slang, injection, "make another", answers with justification) that depend on conversation context ([cases](config/eval/router_cases.jsonl), [result](document/results/router-2026-12-04.json)) |
| Judge × human agreement | **75%** identical scores and **79%** within 1 point, **on 8 answers** checked by hand ([details](document/other/judge-agreement.md)) |

### And with 3,167 chunks?
The numbers above use only the public material (28 chunks). To check whether retrieval holds up on a larger corpus, I also indexed **locally** the PDFs from my college course, which I use for personal study. They are copyrighted, so they **are not uploaded to GitHub** and **are not sent to any LLM**: the measurement only runs searches on my machine (`python -m src.cli scale`). The result keeps only aggregate numbers, with no excerpt or file name ([result](document/results/scale-2026-12-04.json)).

The same 27 in-material and 43 off-topic questions (including "near-topic" ones, such as law outside the indexed articles), on both indexes:

| | 28 chunks (public) | 3,167 chunks, limit 0.184 | 3,167 chunks, limit 0.170 |
|---|---|---|---|
| Right passage in the top 3 (hit@3) | **96.3%** | **96.3%** | 88.9% |
| Wrong "I don't know" | 0 of 27 | 0 of 27 | 2 of 27 |
| Off-topic blocked by "I don't know" | **95.3%** (2 of 43 got through) | 81.4% (8 got through) | **95.3%** (2 got through) |
| Search time (p50) | 2.9 ms | 12.7 ms | 12.8 ms |

Retrieval did not get lost among 100 times more chunks. What got worse was the "I don't know" limit, calibrated on 28 chunks: with more subjects in the index, more off-topic questions land near some passage. No limit separates the two groups. I recalibrated to **0.170**: it blocks 95% of off-topic questions again, at the cost of 2 wrong "I don't know" answers (saying it found nothing beats answering outside the material). Lesson: **the limit depends on the corpus, not just the model**. The public index keeps 0.184. The large index uses `RAG_DISTANCE_LIMIT=0.170` (ignored by eval).

**I tested a reranker and left it out.** A second model (`bge-reranker-v2-m3`, local) re-read the top 10 passages and scored their relevance. hit@3 stayed the same (26 of 27), the scores did not separate the two groups either (one off-topic question scored higher than 3 in-material ones) and each question became **~9.7 s** slower on CPU ([result](document/results/rerank-2026-12-04.json), [script](scripts/rerank_experiment.py)). More cost, no gain: the distance limit stays.

## PoC evaluation: cost, latency and quality

**How it was measured:** the command `python -m src.cli poc --limit 10` asked the RAG (model **Qwen3.8-27B**, running on Groq, with the local embedding) 10 real eval questions and recorded the time and tokens of each one. Groq's API reports the tokens of every call itself, and the command saves everything to [`document/results/poc-2026-12-04.json`](document/results/poc-2026-12-04.json).

| What | Number | Where it comes from |
|---|---|---|
| Input tokens per question | **911** (average) | Average of the `tokens_in` column in the [run file](document/results/poc-2026-12-04.json) |
| Output tokens per question | **57** (average) | Average of the `tokens_out` column in the same file |
| Input price | **US$ 0.80** per 1M tokens | [Groq model table](https://console.groq.com/docs/models), row `qwen/qwen3.8-27b`, checked 2026-12-04 |
| Output price | **US$ 4.00** per 1M tokens | Same table |
| **Cost of 1,000 questions** | **US$ 0.96** | Math below |
| **Typical latency (p50)** | **0.78 s** | `p50_total_s` field in the run file |
| Slowest latency (p95) | **3.2 s** | `p95_total_s` field |
| Retrieval time | **55 ms** | `avg_retrieval_s` field |
| **Quality** | correctness **4.67** and faithfulness **5.0**, on a 1-5 scale | [Eval report](assets/eval-report.md): 30 questions graded by another model (gpt-oss-120b) |

```text
COST: US$ 0.96 per 1,000 questions (Qwen3.8-27B on Groq)
  input    ██████████████████████████████            US$ 0.73 (76%) · 911 tokens × US$ 0.80/million
  output   █████████▌                                US$ 0.23 (24%) ·  57 tokens × US$ 4.00/million

LATENCY (bars on the same scale)
  search   ▌                                         55 ms   (embedding + store, on the machine)
  p50      █████████▌                                0.78 s  (half the questions are faster)
  p95      ████████████████████████████████████████  3.2 s   (the slowest ones)

Lesson: input is almost all retrieved passages; sending fewer passages saves more
than shortening the answer. Almost all of the time is the LLM call.
```

**The cost math**, step by step:

```
input:  911 tokens × US$ 0.80 ÷ 1,000,000 = US$ 0.000728 per question
output:  57 tokens × US$ 4.00 ÷ 1,000,000 = US$ 0.000230 per question
total:                                       US$ 0.000958 per question
× 1,000 questions                          ≈ US$ 0.96
```

**How to read the latency:**
- **p50 = 0.78 s:** half of the questions were answered in under 0.78 s. That is the typical experience.
- **p95 = 3.2 s:** the time of the slowest questions. With 10 measurements, it is the worst one (question 10, whose LLM call took 3.2 s).
- **Retrieval barely counts:** 55 ms, because it runs on the computer itself. Almost all the time is the LLM call (1.0 s on average).
- **Watch the free quota:** in an earlier run, two questions waited 12 s and 14 s for Groq's limit (HTTP 429) and p95 went to 15 s. The wait comes from the quota, not the model: a paid tier removes it.

**What the numbers teach:**
- **Cost:** input is 76% of the cost, and it is mostly the passages sent along with the question. The proof: once the "I don't know" threshold was calibrated for the local model, weak passages stopped reaching the prompt, input fell from 1,170 ([before](document/results/poc-2026-12-04-before-threshold-fix.json)) to 911 tokens ([after](document/results/poc-2026-12-04.json)) and the cost from **US$ 1.20 to US$ 0.96** per 1,000 questions, with correct citations unchanged (96%).
- **Latency:** streaming (text appearing as it is generated) and caching repeated questions make it feel faster.
- **Quality:** any change to cut cost (a smaller model, fewer passages) must pass the 30-question eval again before it counts.

The math is tested: [cost math](tests/test_poc.py#L38), [retrieval timed apart from the LLM](tests/test_poc.py#L15), [tokens read from the API response](tests/test_groq_client.py#L71).

## RAG limitations (and how this project handles them)

RAG isn't magic: it trades "the model makes things up" for "the model answers with whatever retrieval brings", and retrieval makes mistakes too. Each limitation below shows what is **already done** (✓) and the **next step** (→).

| Limitation | Already done (✓) | Next step (→) |
|---|---|---|
| Retrieval can bring the wrong passage | split by structure, subject filter, eval measures citations | hybrid search and reranker tested: gain only on the small index, or none ([hybrid](document/results/hybrid-2026-12-04.json), [scale](#and-with-3167-chunks)) |
| The "I don't know" threshold depends on the model and the corpus | threshold calibrated per model; uncalibrated model fails right away; `RAG_DISTANCE_LIMIT` for a larger index ([scale](#and-with-3167-chunks)) | no threshold separates the groups with 3,167 chunks; reranker tested and dropped (slow, did not separate): more calibration questions from the corpus |
| Few chunks may not be enough for broad questions | dynamic k (up to 5, 0.03 window over the best), calibrated per model | calibrate with more questions: 27 is few, and the window may be fitted to them |
| Uneven chunks (Art. 5: 13,464 characters) | long articles split by clauses, keeping the opening text | measure tokens per chunk; 2 Art. 5 questions still fail |
| The LLM can still make things up | "only from the passages", "I don't know" without the LLM, judge measures faithfulness | more human scores to calibrate the judge |
| Malicious document ("ignore the rules") | chunks treated as data, delimited, with a test; and at ingestion, a chunk that looks like an order to the model is quarantined, kept out of the index ([test](tests/test_screening.py#L30)). Narrow patterns: 0 false positives in 3,167 chunks ([test](tests/test_screening.py#L50)) | an attack reworded in other terms gets past the filter: the 1st layer (prompt) is still needed |
| Outdated material | incremental indexing + folder watcher | — |
| Depends on external services | local embeddings; Gemini, Groq, OpenAI or Azure OpenAI via `.env`; retry on 429/503 | Bedrock or a local LLM (Ollama) |
| Questions that aren't search ("how many articles are there?") | recognized by a narrow rule and answered with SQL over the metadata, no LLM ([test](tests/test_catalog.py#L79)); with a topic ("how many articles cover X?") they still go to the RAG ([test](tests/test_catalog.py#L70)) | counting by topic (needs reading the content); listing items of an article |

**Real evidence, before and after:** in the first evaluation, all 3 failures were questions about Art. 5. Retrieval ranked the right article first, but at 13,464 characters its vector was "diluted" (distance 0.36–0.40, above the 0.35 threshold Gemini used). I split long articles into groups of clauses, each keeping the article's opening text, and merged a 74-character paragraph into the previous one. Result: correct citations **89% → 96%**, failures **3 → 1**, without touching the threshold. The one still failing then ("house at night", distance 0.377) was logged as a next step; with the local embedding there are 2 failures, both on Art. 5. Details in [document/rag-limitations.md](document/rag-limitations.md).

## How to run

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env        # add the LLM key (GEMINI_API_KEY; or GROQ_API_KEY with RAG_PROVIDER=groq)
python -m src.cli index            # index assets/data/ (the first run downloads the embedding model, 2.2 GB)
python -m src.cli ask "Quais são os fundamentos da República?"
python -m src.cli chat --user ana  # chat with memory and agents (use fictitious names)
python -m src.cli serve            # start the API (docs at http://127.0.0.1:8000/docs)
python -m src.cli eval             # LLM-as-a-Judge on the 30 questions (public-only index)
python -m src.cli poc              # cost, tokens and latency of 10 questions
python -m src.cli calibrate        # measure the "I don't know" threshold for the embedding model
pytest                             # 322 tests, no API calls
```

## Going deeper

- [Why hash-based incremental indexing?](document/details.en.md#why-hash-based-incremental-indexing): cost, quality and integrity, with a test for each promise.
- [Why you don't swap the embedding model casually](document/details.en.md#why-you-dont-swap-the-embedding-model-casually): same model both ways, and the "carrot cake" example.
- [Improvement: the LLM in a corporate cloud (Azure OpenAI or AWS Bedrock)](document/details.en.md#improvement-the-llm-in-a-corporate-cloud-azure-openai-or-aws-bedrock): Azure vs Bedrock with official sources, and the LGPD link.
- [Docker: the same environment on my PC, in CI and on the server](document/details.en.md#docker-the-same-environment-on-my-pc-in-ci-and-on-the-server): server compatibility, image without root or secrets.
- [Where each number comes from](document/details.en.md#where-each-number-comes-from): the source of every number in this README.
- [The journey, stage by stage](document/details.en.md#the-journey-stage-by-stage): the 8 stages, including what went wrong.
- [Technical decisions](document/details.en.md#technical-decisions): why an explicit router, own indexing and a store behind an interface.

## Privacy and LGPD (Brazil's data protection law)

| Concern | How the project handles it | Proof |
|---|---|---|
| **Minimization** | Memory stores only a client-chosen id (letters, digits, `-`, `_`), no name, e-mail or tax id; the API docs ask for fictitious ids | [`schemas.py`](src/api/schemas.py) |
| **Right to erasure** (art. 18, VI) | `DELETE /memory/{user_id}` erases that id's conversation, study history and pending quizzes, and only that id's; SQLite overwrites what it deletes (`secure_delete`) | [test](tests/test_memory.py#L95), [API test](tests/test_api.py#L363) |
| **Anonymous visitors** | In the public demo memory is off: nothing about visitors is stored, and without a key nobody can erase someone else's memory | [test](tests/test_api.py#L320), [test](tests/test_api.py#L371) |
| **Text stays on the machine** | Embeddings run locally; only the question and the chunks used (at most 5) go to the LLM | [decision 0005](document/decisions/0005-local-embeddings.md) |
| **Third-party material** | Copyrighted PDFs live in `assets/data/private/`, outside Git and the Docker image (CI checks it) | [`.gitignore`](.gitignore), [CI](.github/workflows/ci.yml) |
| **Secrets** | Keys only in `.env` (outside Git); the API key is compared in constant time and never echoed in errors | [`auth.py`](src/api/auth.py) |
| **Encryption at rest** | With `RAG_MEMORY_KEY`, the conversation is encrypted (Fernet) and the `user_id` becomes a pseudonym (HMAC): the file shows neither what was said nor who said it ([test](tests/test_memory_crypto.py#L26)). An old database is migrated on first open, with no plaintext left in free pages ([test](tests/test_memory_crypto.py#L37)); a wrong key fails on open instead of memory looking empty ([test](tests/test_memory_crypto.py#L57)) | [`store.py`](src/memory/store.py) |

Known limit: no retention period (memory stays until the student asks to erase it), and encryption is optional: without `RAG_MEMORY_KEY`, the file is plaintext. Losing the key means losing the memory.

## Data
In the repository, only free material: Brazilian legislation (not copyrighted, Law 9,610/98, art. 8, IV) and synthetic texts written for this project. Copyrighted material (course handouts and PDFs) stays only in `assets/data/private/`, ignored by Git; it is indexed only with `--include-private`, and the eval, PoC and calibration use a public-only index. Details in [assets/data/README.md](assets/data/README.md).

## Transparency
Built with the help of an LLM, with outputs tested.
