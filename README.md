# Tutor de Estudos com RAG

> Tutor com IA para quem estuda para concurso: responde sobre o seu material de estudo, de qualquer matéria, sempre citando a fonte, e se atualiza sozinho quando o material muda.

🚧 **Em construção** (etapa 4 de 7). Acompanhe a [jornada](docs/journey.md) e o [plano](docs/plan.md).

## O problema
Quem estuda para concurso acumula PDFs, leis, resumos e aulas de várias matérias, e perde tempo procurando onde está cada coisa. O material muda (leis são alteradas, resumos são reescritos). Um chatbot comum inventa a resposta e não diz de onde tirou.

## A solução
- **RAG com citação obrigatória:** toda resposta diz de onde veio (artigo, seção, parágrafo ou página). Se não está no material, responde "não sei" sem nem chamar o LLM.
- **Indexação incremental com hash:** só reprocessa o que mudou. Editou um artigo? 1 embedding, não 21.
- **Avaliação com LLM-as-a-Judge:** 30 perguntas com gabarito, notas por matéria e uma métrica objetiva que não depende de LLM.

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

## Arquitetura

O sistema faz duas coisas, em dois momentos diferentes:

### ① Indexação: preparar o material quando ele muda

```mermaid
flowchart LR
    P1["📄 Ingestão<br/>lê lei, resumo,<br/>aula e PDF"] --> P2["✂️ Chunking<br/>corta em pedaços<br/>por artigo ou seção"] --> P3["🔁 Indexação incremental<br/>compara o hash e só<br/>reprocessa o que mudou"] --> P4["🔢 Embedding<br/>transforma o texto em<br/>números de significado"] --> DB[("🗄️ Banco vetorial<br/>guarda os números")]
```

### ② RAG: responder quando o aluno pergunta

```mermaid
flowchart LR
    R1["❓ Query<br/>a pergunta também<br/>vira números"] --> R2["🔎 Retrieval<br/>busca no banco vetorial<br/>os 3 pedaços mais parecidos"] --> R3["🧩 Prompt<br/>entrega só esses pedaços<br/>com as regras"] --> R4["🤖 LLM / Gemini<br/>responde usando<br/>só os pedaços"] --> R5["✅ Grounding<br/>resposta com citação<br/>da fonte"]
```

O elo entre as duas etapas é o **banco vetorial**: a etapa ① guarda os pedaços nele, e a etapa ② busca neles.

| Etapa | Termo técnico | O que faz, em linguagem simples | Onde está no código |
|---|---|---|---|
| ① | **Ingestão** | Lê os arquivos de cada matéria, seja texto ou PDF | [`ingest/loader.py`](src/ingest/loader.py) |
| ① | **Chunking** | Corta o material em pedaços que fazem sentido sozinhos: um artigo, uma seção, uma página | [`ingest/chunkers.py`](src/ingest/chunkers.py) |
| ① | **Indexação incremental** | Tira uma "impressão digital" (hash SHA-256) de cada pedaço; se for igual à da última vez, pula | [`ingest/incremental.py`](src/ingest/incremental.py) |
| ① | **Embedding** | Transforma o texto numa lista de números; textos com significado parecido viram números parecidos | [`llm_client.py`](src/llm_client.py) |
| ① | **Banco vetorial** | Guarda esses números e sabe achar rápido os mais parecidos com outros | [`retrieval/store.py`](src/retrieval/store.py) |
| ② | **Query embedding** | A pergunta passa pelo mesmo processo e vira números também | [`lc/retriever.py`](src/lc/retriever.py) |
| ② | **Retrieval** (busca por similaridade) | Acha os 3 pedaços mais próximos da pergunta; se nenhum estiver perto, responde "não sei" | [`lc/retriever.py`](src/lc/retriever.py) |
| ② | **Prompt** | Monta a mensagem para o modelo: as regras, os pedaços (como dados, não como ordens) e a pergunta | [`prompts/answer.md`](prompts/answer.md) |
| ② | **LLM** | O Gemini escreve a resposta usando só os pedaços que recebeu | [`lc/chain.py`](src/lc/chain.py) |
| ② | **Grounding** (citação) | Cada afirmação vem com a fonte, então dá para conferir no material original | [`lc/chain.py`](src/lc/chain.py) |

Os três caminhos de dados (indexar, perguntar e avaliar), com um diagrama para cada um, estão em **[docs/architecture.md](docs/architecture.md)**.

## Resultados até agora

| O quê | Número |
|---|---|
| Reindexar sem mudanças | **0 chamadas de embedding** (21 trechos ignorados) |
| Editar 1 seção com o monitor ligado | **1 atualizado, 17 ignorados**, e a próxima pergunta já usa o texto novo |
| Perguntas fora do material | "não sei" **sem chamar o LLM** |
| Vulnerabilidades em dependências (`pip-audit`) | **0**, sem nenhum ignore (troquei o Chroma pelo sqlite-vec, ver [decisão 0003](docs/decisions/0003-chromadb-server-vulns.md)) |
| Testes | **52**, rodam em ~2 s sem gastar API |
| Avaliação LLM-as-a-Judge | ⏳ em andamento (limitada pela cota grátis do Gemini) |

## Decisões técnicas

- **Cortar por estrutura, não por tamanho:** lei por artigo, resumo por seção, PDF por página. A citação fica precisa e um trecho nunca mistura dois artigos.
- **Banco vetorial atrás de uma interface pequena:** trocar o Chroma pelo sqlite-vec mexeu em um arquivo só.
- **Indexação própria em vez da Indexing API do LangChain:** comparei as duas com testes que rodam o `index()` de verdade. Ver [langchain-comparison.md](docs/langchain-comparison.md).
- **Trechos recuperados são dados, não ordens:** proteção contra prompt injection, com teste.

## Como rodar

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env        # coloque sua GEMINI_API_KEY
python -m src.cli index            # indexa data/
python -m src.cli ask "Quais são os fundamentos da República?"
python -m src.cli ask "Qual a negação de 'se estudo, sou aprovado'?" --subject raciocinio-logico
python -m src.cli watch            # reindexa sozinho quando um arquivo muda
pytest                             # 52 testes, sem chamar a API
```

## Dados
Só material livre: legislação (sem direito autoral, Lei 9.610/98, art. 8º, IV) e textos sintéticos escritos para o projeto. Detalhes em [data/README.md](data/README.md).

## Transparência
Desenvolvido com auxílio de LLM, com outputs testados.

---

*English version will be added in stage 7.*
