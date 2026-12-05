# RAG deep dive

Deep dive for the [README](../README.en.md): each section stands on its own.

## Why hash-based incremental indexing?

Each chunk gets a **fingerprint**: the SHA-256 of its text, plus its version date and the embedding model. Before processing, the system compares it with last time's. Same: skip; changed: redo just that chunk; gone: delete it.

```text
Each chunk gets a fingerprint (SHA-256). Unchanged? Nothing is redone.

  COST                  QUALITY               INTEGRITY             MAINTENANCE
  ────                  ───────               ─────────             ───────────
  0 embeddings on       seconds from save     a crash never marks   re-running is
  re-index with no      to the new answer     old text as new       never expensive
  changes
                        no deleted chunks     run 10 times =        watcher indexes
  1 edited section      in search             run once              on save
  = 1 embedding,
  not 28                no vectors from 2     rebuilds if the       clear log: "1
                        models mixed          store vanishes        updated, 17
  cost follows the                                                  skipped"
  change, not the       no duplicates
  collection size

Honest limit: the hash detects change; it doesn't protect against someone who can edit assets/data/.
```

<details>
<summary><b>Details of each benefit</b></summary>

### 💰 Cost
The sample material has **28 chunks**: 14 from the law (Arts. 1–4 and 6 whole, plus Art. 5 split into 9 parts), 5 note sections, 6 lecture paragraphs and 3 PDF pages.

| Without hash (re-index everything) | With hash (only what changed) |
|---|---|
| Edit 1 section → 28 embeddings | Edit 1 section → **1 embedding** |
| Run again with no changes → 28 embeddings (4 requests) | Run again with no changes → **0 embeddings, 0 requests** |
| Cost grows with the **size** of the collection | Cost grows with the size of the **change** |

An *embedding* is one chunk's vector; a *request* is one trip to the API, carrying up to 50 chunks. Quotas and billing count both.

### 🎯 Answer quality
- **Always up to date:** with the watcher on, editing an article updates the store in seconds, and the next question uses the new text ([test](../tests/test_incremental.py#L57)).
- **No "ghosts":** whatever is deleted from the material leaves the store ([test](../tests/test_incremental.py#L72)).
- **No mixed vectors:** changing the embedding model forces re-indexing; mixing models would silently degrade search ([test](../tests/test_incremental.py#L132)).
- **No duplicates:** chunk IDs are stable (`file::Art. 5º`), so re-indexing replaces instead of copying ([test](../tests/test_incremental.py#L105)).

### 🛡️ Data integrity
- **Failures never leave wrong data:** the vector store is written **before** the registry, so a crash means redoing work, never "already updated" for stale text ([test](../tests/test_incremental.py#L92)).
- **Idempotent:** running once or ten times gives the same result ([test](../tests/test_incremental.py#L105)).
- **Self-healing:** if the vector database (`vectors-local.db`) is deleted, the system notices and rebuilds ([test](../tests/test_incremental.py#L180)).
- **An unreadable file deletes nothing:** a corrupt PDF or a file in another encoding is reported and skipped ([test 1](../tests/test_incremental.py#L152), [test 2](../tests/test_incremental.py#L206)).
- **Strong hash:** SHA-256 (LangChain's Indexing API defaults to SHA-1, which LangChain itself warns is not collision-resistant).

> **Honest limit:** the hash detects change; it does not protect against an attacker who can edit the files in `assets/data/`. Protection against malicious content in chunks lives in the prompt (chunks are data, not orders).

### 😌 Maintainer quality of life
- **Safe to run anytime** ([test](../tests/test_incremental.py#L48)); the log says exactly what changed; the folder watcher indexes on save ([test](../tests/test_watcher.py#L23)).

</details>

## Why you don't swap the embedding model casually

Each embedding model builds its own **vector space**, a kind of map of meanings. On Gemini's map, "crase" lands in one spot; on `multilingual-e5-large`'s, somewhere else, and even the size differs (3072 numbers vs 1024). Measuring the distance between a vector from one map and a vector from the other gives a meaningless result.

That is why **the question must be embedded by the same model that indexed the documents**. If they differ, nothing errors out: the system confidently returns the wrong passages. It is a **silent loss**, the worst kind of RAG failure.

How the project guards against it:
- The model is part of each chunk's fingerprint: change the model and everything is reindexed ([test](../tests/test_incremental.py#L132)). LangChain's `index()` API, in its default mode, does not notice the change ([test](../tests/test_langchain_indexing_api.py#L56)).
- **Local embeddings by default** (fastembed + `multilingual-e5-large`): the text never leaves the machine during indexing, which allows copyrighted material in `assets/data/private/`. Gemini is still available with `EMBED_PROVIDER=gemini`. Each provider has its own database (`vectors.db` and `vectors-local.db`), so the two spaces never mix ([test](../tests/test_embeddings.py#L33)).
- At question time, the retrieved passages still go into the prompt of the LLM that writes the answer. For nothing to leave the machine, the LLM would also need to be local.

### Example: what a model swap causes if nothing follows it

A question makes a **round trip** through the same map: documents are embedded on the way in (indexing) and the question on the way back (search). If only one side changes model, or if something calibrated on the old model stays in place, the comparison stops making sense. An example measured in this project shows how bad it gets.

The RAG answers "I don't know" when no passage is close enough to the question. That "close enough" is a ruler (a distance threshold) measured **with a specific model**. With Gemini, the threshold was 0.35. But each model spreads its vectors differently:

```text
Each embedding model measures distance with its own ruler

Each question is compared with the nearest passage of the material. Smaller distance
means more similar. The threshold (┃) separates "in the material" from "I don't know".

  distance →      0.0       0.1       0.2       0.3       0.4
                  ┼─────────┼─────────┼─────────┼─────────┼─────

  Gemini                              ▓▓▓▓▓▓▓▓▓      ┃   ░░░░░
  threshold 0.35                      material ≤ 0.28    off ≥ 0.39

  e5 (local)                  ▓▓▓▓▓▓┃░░░●░░          ┆
  threshold 0.184    material ≤ 0.182
                                     off ≥ 0.187
                                        └ "carrot cake": 0.225
                                                     └ if Gemini's ruler (0.35) were kept

  ▓ in-material questions   ░ off-topic questions   ┃ measured threshold   ┆ other model's ruler

With Gemini's ruler on the local model, "carrot cake" (0.225) would fall below 0.35 and pass
as "in the material". No error would show up: the RAG would just start answering what is
not in the material.
```

- **What the swap would cause:** on the local model, "carrot cake recipe" is 0.225 away from the nearest passage. With the old ruler (0.35), the question would pass as "in the material" and go to the LLM instead of getting "I don't know".
- **Why it matters:** nothing errors out. It is the same **silent loss** as using different models on the way in and back: everything seems to work, but answers get worse with no warning.
- **The lesson:** swapping the embedding model is not swapping one part. **Everything that depends on it must be redone together:** the vectors (reindex), the question (same model) and the rulers (recalibrate).
- **How the project enforces it:** the threshold is **per model**. `python -m src.cli calibrate` measures the distance of the 27 in-material questions and 13 off-topic ones and stores the midpoint ([result](results/threshold-intfloat_multilingual-e5-large.json)). A model without a measured threshold **fails immediately**, with a message saying to calibrate ([test](../tests/test_embeddings.py#L56)), and a test reproduces the carrot-cake case ([test](../tests/test_embeddings.py#L74)).
- **Honest limit:** with the local model, the gap between the two groups is narrow (0.182 vs 0.187). More calibration questions would add safety; it is listed under limitations.

## Where each number comes from

| Number | What it is | How to check |
|---|---|---|
| **28 chunks** | The whole sample material | `python -m src.cli index` → `sync: ... 28 ignorados` |
| **0 embeddings** on re-index | Nothing changed, so nothing goes to the API | same log; [test](../tests/test_incremental.py#L48) |
| **0.35** (Gemini's "I don't know" threshold) | Calibrated on Gemini: relevant chunks at 0.20–0.28, off-topic at 0.39–0.43 | [journey, stage 1](journey.md) |
| **0.184** (local model's "I don't know" threshold) | Midpoint between 0.182 (worst in-material question) and 0.187 (best off-topic one) | `python -m src.cli calibrate` → [result](results/threshold-intfloat_multilingual-e5-large.json) |
| **US$ 0.96**, **0.78 s**, **3.2 s** | PoC cost of 1,000 questions, p50 and p95 | `python -m src.cli poc` → [result](results/poc-2026-12-04.json) |
| Correctness **4.53 → 4.80 → 4.73 → 4.67**; correct citation **89% → 96%**; wrong "I don't know" **3 → 1 → 2** | 30-question eval runs: before and after splitting Art. 5 (Gemini), after switching to the local embedding, , after renaming "tutor" to "RAG" in the prompt, and after making the prompts domain-neutral (correctness 4.67, faithfulness 5.0) | [`document/results/`](results) and the [report](../assets/eval-report.md) |
| **75% / 79%** agreement | Judge scores vs. a human's, on 8 answers | [`config/eval/human_scores.jsonl`](../config/eval/human_scores.jsonl), [details](other/judge-agreement.md) |
| **241 tests**, **86%** coverage | Run with a fake LLM and embedding, no network | `pytest` |

## The journey, stage by stage

1. **Plain RAG, no framework.** Split the law by article, not by size, so citations are exact. Gemini's default model no longer accepted new users; model names became configuration. Calibrated "I don't know" with real distances.
2. **Incremental indexing.** Per-chunk hashes and a SQLite registry: re-indexing with no changes costs 0 embeddings. `pip-audit` found 4 unpatched vulnerabilities in Chroma: replaced it with sqlite-vec, changing one code file. A weak-point review fixed 6 silent failures.
3. **LangChain + PDFs.** Before using a ready-made integration, I read the installed code: the package was being sunset and had no `delete()`. Used only the core, and compared my indexing with LangChain's Indexing API **by running `index()` in tests**.
4. **LLM-as-a-Judge.** Gemini's free quota (20/day) couldn't cover the eval, so the judge moved to Groq with a model from another family. The eval confirmed a suspicion: oversized Art. 5 was "diluted". Splitting it raised correct citations from **89% to 96%**. Checked the judge by hand: **75%** agreement on 8 answers.
5. **Memory.** The RAG remembers mistakes and opens sessions offering a review. Follow-up questions failed retrieval; rewriting them with the history moved the right chunk from 3rd to 1st place.
6. **Router + agents.** Explainer, quiz generator and grader, with every LLM output validated. Answering "B" to a quiz never hits the LLM. A review with hard messages found 4 context bugs ("make another" without a topic, answers with justification not graded, and more); with conversation context, the router reached **20/20**.
7. **API.** Pydantic contracts, stable error codes and the answer key kept server-side. Tests caught a design bug: grading didn't record the mistake for the right user when the client omitted `user_id`.
8. **Local embedding.** To use copyrighted material without sending it to an API, embedding moved onto the machine. The swap showed in practice that everything depending on the model must follow it, including the "I don't know" threshold; recalibrating became the `calibrate` command. The PoC cost dropped from US$ 1.20 to US$ 0.96 per 1,000 questions.

## Technical decisions

Beyond the choices in [Why these choices](../README.en.md#why-these-choices):

- **Vector store behind a small interface:** swapping Chroma for sqlite-vec touched one code file (`store.py`).
- **Own incremental indexing instead of LangChain's Indexing API:** compared with [tests that run `index()` for real](../tests/test_langchain_indexing_api.py). See [langchain-comparison.md](other/langchain-comparison.md).
- **Explicit router instead of an autonomous agent:** the flow is always "one decision, one specialist"; a router is cheaper, predictable and testable.
- **Retrieved chunks are data, not orders:** prompt-injection protection ([test](../tests/test_lc_chain.py#L71)).

## Improvement: the LLM in a corporate cloud (Azure OpenAI or AWS Bedrock)

**Where the project is today:** embedding runs on the machine, so the material doesn't leave it during indexing. But on every question, the 3 retrieved passages go in the prompt to the LLM, which today is Gemini or Groq, on free plans of public APIs. That's fine for a portfolio. Not for a company with customer or staff data.

**What a corporate cloud changes:** the same kind of model, but contracted inside the company's own cloud account, with a contract and data-use rules.

```text
  Today (portfolio)                         Improvement (company)
  ─────────────────                         ─────────────────────
  question + 3 passages                     question + 3 passages
        │                                         │
        ▼                                         ▼
  public API (Gemini / Groq)                company's cloud account
  free plan, standard terms                 (Azure OpenAI or AWS Bedrock)
                                            · contract with the cloud provider
                                            · data doesn't go to the model's maker
                                            · region chosen by the company
                                            · configurable retention
```

**What each one promises, per the official documentation (checked on 2026-12-04):**

| | Azure OpenAI | AWS Bedrock |
|---|---|---|
| Training on your data | Prompts and completions don't train models without your permission ([source](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | The data-protection page doesn't mention training; confirm in the contract ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html)) |
| Does the model's maker see the data? | No: "NOT available to OpenAI" ([source](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | No: model providers have no access to prompts and completions ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/data-protection.html)) |
| Where data is processed | Standard deployment: in the chosen geography; "Global" deployment: any geography ([source](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | Option to process strictly within one region ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)) |
| Retention | Kept for abuse monitoring; a modified option exists, with approval ([source](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)) | Configurable, including no retention ("none" mode) ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)) |

**The link to LGPD** (Brazil's data protection law; text checked against the official source on 2026-12-04): [art. 46](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709compilado.htm) requires technical and administrative security measures to protect personal data, applied from the product's design phase on (§ 2). [Art. 33](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709compilado.htm) allows international transfers only in listed cases, such as when the controller proves safeguards through contractual clauses (item II). A contract with the provider, a chosen region and data kept out of training are exactly what a company uses to comply. That's why a company prefers Azure OpenAI or Bedrock over a public API, even at a higher price.

**Things to check before choosing:**
- **Region:** not every model runs inside the São Paulo region; some only through global routing, which leaves the country. Check the region table ([Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html)).
- **"Global" is cheaper but spreads data:** Azure's global deployment may process in any geography. For personal data of customers or staff, prefer regional.
- **Marketing isn't a contract:** the signed terms are what count. The table above summarizes documentation; it doesn't replace legal review.

**What it would take in code:** the project already has the `LLMClient` interface ([decision 0004](decisions/0004-groq-for-eval.md) switched the judge's provider without touching anything else). After switching, rerun the 30-question eval and the PoC, because a new model can change quality, cost and latency.

### Research: how to plug in AWS Bedrock (not implemented; checked on 2026-12-05)

**Main finding:** Bedrock has an **OpenAI-compatible** endpoint (`/chat/completions`) at `https://bedrock-runtime.{region}.amazonaws.com/openai/v1`, authenticated with a key in the `Authorization: Bearer` header ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-chat-completions.html)). That is the same format and header `ChatCompletionsClient` ([src/openai_compat.py](../src/openai_compat.py)) already uses for OpenAI. So Bedrock would likely be **one more branch** in `client_from_env`, with no `boto3` and no SigV4 signing, which were the reasons it was left out.

```text
  RAG_PROVIDER=bedrock
        │
        ▼
  ChatCompletionsClient (same as OpenAI and Azure)
        │  POST /openai/v1/chat/completions
        │  Authorization: Bearer <Bedrock key>
        ▼
  bedrock-runtime.<region>.amazonaws.com  →  chosen model (e.g. gpt-oss-120b)
```

**Steps (for someone with an AWS account):**
1. Create the AWS account (needs a card).
2. In the Bedrock console, under **API keys**, generate a key. AWS recommends **short-term** keys (up to 12 h) for production and **long-term** keys only for exploration ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys.html)).
3. Pick model and region. Many models are enabled by default; third-party ones subscribe on first call (up to 15 min), and some Anthropic models need a use-case form first ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/model-access.html)).
4. In code: add `bedrock` to `client_from_env`, URL and model from `.env`, tested with a fake transport like OpenAI and Azure.
5. Rerun the eval and the PoC with the new model.

**Cost:** pay per token (price per 1M input and output tokens, varies by model and region) ([source](https://aws.amazon.com/bedrock/pricing/)). New accounts get up to US$ 200 in credits for 6 months and Bedrock is listed on the free plan; the page doesn't explicitly say the credits cover Bedrock usage ([source](https://aws.amazon.com/free/)). Check before using.

**Advantages over what the project uses today (free Gemini and Groq):**
- data stays in the company's account, under contract, chosen region and configurable retention (table above);
- several model makers behind one account: switching models is changing a name in `.env`;
- billing and permissions live with the rest of the company's cloud (IAM, invoicing).

**Drawbacks:** needs an account with a card and costs per use; not every model is in every region; the `bedrock-runtime` endpoint doesn't list models (`GET /models`) ([source](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-chat-completions.html)).

**Why it isn't implemented:** without an AWS account the real call couldn't be tested. Recorded as a next step.

## The API in detail: security, limits and metrics

Summary in the [README](../README.en.md#api); here, each guarantee with its test.

- **The answer key never leaves the server:** `/quiz` returns only the question; the right answer shows up in `/grade`, and each quiz can be graded once ([test](../tests/test_api.py#L67)).
- **Invalid input → 422** naming the field and the reason ([test](../tests/test_api.py#L61)).
- **API key:** with `RAG_API_KEYS` in `.env`, `/ask`, `/quiz` and `/grade` require the `X-API-Key` header (missing or wrong key → 401, same message for both; constant-time comparison) ([test](../tests/test_api.py#L182)). With no key configured, `serve` refuses to start outside `127.0.0.1` ([test](../tests/test_cli.py#L149)). `/health` stays open for the healthcheck.
- **HTTPS off this machine:** on an exposed host, `serve` also requires HTTPS, via `--ssl-certfile`/`--ssl-keyfile` or `--behind-tls-proxy` when a proxy handles HTTPS. Otherwise the key would travel in plain text ([test](../tests/test_cli.py#L173)).
- **Per-key limit:** 30 requests per minute per key (`RAG_RATE_LIMIT`, e.g. `100/h`). Beyond that → 429 with `Retry-After`; a leaked key can't drain the other clients' LLM quota ([test](../tests/test_api.py#L203)).
- **Public demo** (`RAG_PUBLIC_DEMO=1`, [decision 0008](decisions/0008-public-demo.md)): open without a key, 5 questions/min per IP ([test](../tests/test_api.py#L288)), IP taken from the last `X-Forwarded-For` entry, the one the proxy appends ([test](../tests/test_api.py#L297)), a cap of 200 questions/day in total, then 503 `demo_paused` until 00:00 UTC ([test](../tests/test_api.py#L308)), and memory off for visitors ([test](../tests/test_api.py#L320)). Steps: [deploy/huggingface/publish.md](../deploy/huggingface/publish.md).
- **Metrics (`GET /metrics`):** per endpoint, request count, status codes, p50/p95/max latency over the last 1,000 and, on `/ask`, the "not found" rate ([test](../tests/test_metrics.py#L25)). 500 errors count too ([test](../tests/test_metrics.py#L50)); unknown URLs don't, or bots scanning paths would grow memory ([test](../tests/test_metrics.py#L43)). Each request becomes a log line with route, status and time.
- **Prometheus (`GET /metrics/prometheus`):** cumulative counters and histogram in the format Prometheus scrapes, with no new library ([test](../tests/test_metrics.py#L65)). [Prometheus](https://prometheus.io/docs/introduction/overview/) is a free monitoring tool: it reads this endpoint every few seconds and stores the numbers over time, so you can ask "was the API slow yesterday at 3 pm?", draw charts (e.g. in Grafana) and set alerts. It isn't part of the project; the API only exposes the data.
- **LLM failures don't take the API down:** invalid output → 502 `llm_invalid_output`; quota exhausted → 503 `llm_quota_exceeded`; unexpected error → 500, with the traceback in the log ([test](../tests/test_api.py#L113)).

## Docker: the same environment on my PC, in CI and on the server

**The problem Docker solves:** the project runs on my Windows machine with Python 3.13, but servers are usually Linux, with another Python version and other system libraries. `sqlite-vec` and `fastembed` use native code (compiled per system), so "works on my machine" doesn't mean it works on the server.

**What a container is:** a box with everything the program needs (OS, Python, libraries and code), described in one file, the [`Dockerfile`](../Dockerfile). Anyone with Docker runs the same box, on any machine.

```text
  Without Docker                           With Docker
  ──────────────                           ───────────
  my PC: Windows, Python 3.13              my PC   ─┐
  server: Linux, Python 3.11, other        CI      ─┼─► the SAME image: Linux,
          library versions                 server   ┘   Python 3.12, pinned versions
  → "works here, breaks there"             → tested once, runs the same everywhere
```

**Why it matters:**
- **Compatibility:** the server doesn't need Python or the right libraries, only Docker. Versions are pinned in `requirements.txt` and in the base image (`python:3.12-slim-bookworm`).
- **Proof in CI:** on every commit, GitHub builds the image on a clean Linux and checks that the dependencies load ([`ci.yml`](../.github/workflows/ci.yml), `docker` job). If an update breaks on Linux, it shows up before reaching the server.
- **Repeatable deploys:** shipping a new version means swapping the image; rolling back means using the previous one.

**How the image is designed:**

| Choice | Why | Proof |
|---|---|---|
| No `.env` and no `assets/data/private/` in the image | An image can be shared; secrets and copyrighted material can't | [`.dockerignore`](../.dockerignore) and [test](../tests/test_docker.py#L13) |
| Unprivileged user (`rag`), not root | If someone exploits the API, they don't own the container | [test](../tests/test_docker.py#L19) and CI (`whoami`) |
| Embedding model (2.2 GB) in a volume, outside the image | The image stays small and the model downloads once | `FASTEMBED_CACHE_PATH=/cache` in the [`Dockerfile`](../Dockerfile) |
| Dependencies installed before the code | Changing code doesn't reinstall everything (layer cache): faster builds | `COPY` order in the [`Dockerfile`](../Dockerfile) |
| API on `0.0.0.0` only inside the container; `-p 127.0.0.1:8000:8000` outside | Defense in depth: besides the API key (`RAG_API_KEYS`, required to start on `0.0.0.0`), access stays on this machine; for the network, an HTTPS proxy in front (the container starts with `--behind-tls-proxy`) | refusal-without-key [test](../tests/test_cli.py#L149) |

```powershell
docker build -t rag-api .
docker run --env-file .env -p 127.0.0.1:8000:8000 -v rag-model:/cache rag-api
```

On the first run, the container downloads the model into the `rag-model` volume, indexes `assets/data/` and starts the API at `http://127.0.0.1:8000/docs`.

