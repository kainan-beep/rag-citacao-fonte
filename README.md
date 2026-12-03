# Tutor de Estudos com RAG

> Tutor com IA para quem estuda para concurso: responde sobre o seu material de estudo, de qualquer matéria, sempre citando a fonte, e se atualiza sozinho quando o material muda.

🚧 **Em construção** (etapas 1 a 6 concluídas; falta a API). Acompanhe a [jornada](docs/journey.md) e o [plano](docs/plan.md).

## O problema
Quem estuda para concurso acumula PDFs, leis, resumos e aulas de várias matérias, e perde tempo procurando onde está cada coisa. O material muda (leis são alteradas, resumos são reescritos). Um chatbot comum inventa a resposta e não diz de onde tirou.

## A solução
- **RAG com citação obrigatória:** o prompt exige que a resposta cite a fonte (artigo, seção, parágrafo ou página), e toda resposta vem com a lista dos trechos usados. Se nenhum trecho do material é parecido com a pergunta, responde "não sei" sem nem chamar o LLM ([teste](tests/test_rag.py#L44)).
- **Indexação incremental com hash:** só reprocessa o que mudou. Editou uma seção? 1 embedding, não 28 (o material inteiro).
- **Agentes especialistas:** um roteador manda cada mensagem para o **explicador**, o **gerador de questões** (múltipla escolha A–E com gabarito e referência) ou o **corretor**, que registra seus erros na memória sozinho.
- **Memória por aluno:** numa sessão nova, o tutor lembra o que você errou ("Da última vez você errou: Art. 5º. Quer revisar?") e entende perguntas de continuação ("e qual é a pena?" depois de falar de racismo) ([teste 1](tests/test_memory.py#L52), [teste 2](tests/test_rewrite.py#L58)).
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

![Indexação: Ingestão, Chunking, Indexação incremental, Embedding e Banco vetorial](docs/assets/flow-1-indexacao.svg)

![RAG: Query, Retrieval, Prompt, LLM e Grounding](docs/assets/flow-2-rag.svg)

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
| ② | **Grounding** (citação) | A resposta cita a fonte no texto, e a lista de citações é montada a partir dos trechos usados, sem depender do modelo | [`lc/chain.py`](src/lc/chain.py) |

Os três caminhos de dados (indexar, perguntar e avaliar), com um diagrama para cada um, estão em **[docs/architecture.md](docs/architecture.md)**.

## Resultados até agora

| O quê | Número |
|---|---|
| Reindexar sem mudanças | **0 chamadas de embedding** (28 pedaços ignorados) |
| Editar 1 seção com o monitor ligado | **1 atualizado, 17 ignorados** (medido quando o material tinha 18 trechos, antes do PDF), e a próxima pergunta já usa o texto novo |
| Perguntas fora do material | "não sei" **sem chamar o LLM** |
| Vulnerabilidades em dependências (`pip-audit`) | **0**, sem nenhum ignore (troquei o Chroma pelo sqlite-vec, ver [decisão 0003](docs/decisions/0003-chromadb-server-vulns.md)) |
| Testes | **111**, rodam em ~2 s sem gastar API |
| Avaliação LLM-as-a-Judge (30 perguntas) | acerto **4,53 → 4,80** · citação **4,53 → 4,80** · fidelidade **5,0** (notas de 1 a 5; tutor Qwen e juiz gpt-oss na Groq, ver [decisão 0004](docs/decisions/0004-groq-for-eval.md)) |
| Citação certa, medida sem LLM | **89% → 96%** · fora do material → "não sei" em **100%** |
| "Não sei" indevido | **3 → 1** depois de dividir o Art. 5º (ver [limitações](docs/rag-limitations.md)) |
| Roteador (qual agente atende) | **10 de 10** frases para o agente certo, inclusive as ambíguas ([casos](eval/router_cases.jsonl)) |
| Concordância juiz × pessoa | **75%** das notas iguais e **79%** com até 1 ponto de diferença, **em 8 respostas** avaliadas à mão ([detalhes](docs/judge-agreement.md)) |

## Por que indexação incremental com hash?

Cada pedaço do material ganha uma **impressão digital**: o SHA-256 do texto, junto com a data da redação e o modelo de embedding. Antes de processar, o sistema compara essa impressão com a da última vez. Se for igual, pula; se mudou, refaz só aquele pedaço; se sumiu, apaga.

![Vantagens da indexação incremental com hash](docs/assets/hash-benefits.svg)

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
- **Sem "fantasmas":** o que foi apagado do material sai do banco. Sem isso, o tutor continuaria citando uma regra que você removeu ([teste](tests/test_incremental.py#L72)).
- **Sem vetores misturados:** trocar o modelo de embedding força a reindexação. Vetores de modelos diferentes não se comparam, e misturá-los pioraria a busca **sem nenhuma mensagem de erro** ([teste](tests/test_incremental.py#L132)).
- **Sem duplicatas:** o ID de cada pedaço é estável (`arquivo::Art. 5º`), então reindexar substitui em vez de copiar. Duplicatas ocupariam as 3 vagas da busca com o mesmo texto ([teste](tests/test_incremental.py#L105)).

### 🛡️ Segurança e integridade dos dados
- **Falha sem dado errado:** o banco vetorial é gravado **antes** do registro. Se cair no meio, o registro continua com o estado antigo e a próxima execução refaz o trabalho. Na ordem inversa, o registro diria "já atualizado" para um texto velho, para sempre ([teste](tests/test_incremental.py#L92)).
- **Idempotente:** rodar uma vez ou dez vezes dá o mesmo resultado ([teste](tests/test_incremental.py#L105)).
- **Autorrecuperação:** se o `vectors.db` for apagado, o sistema percebe que o registro lembra de vetores que não existem e reconstrói ([teste](tests/test_incremental.py#L180)).
- **Arquivo ilegível não apaga nada:** um arquivo que não dá para ler (PDF corrompido, texto em outra codificação) é reportado e pulado; os pedaços dele que já estavam indexados ficam onde estão ([teste 1](tests/test_incremental.py#L152), [teste 2](tests/test_incremental.py#L206)).
- **Rastreabilidade:** o registro guarda quando cada pedaço foi indexado, de qual versão e com qual modelo.
- **Hash forte:** SHA-256. A chance de dois textos diferentes darem o mesmo hash é desprezível, menor que a de um meteoro cair no seu PC durante a indexação. (A Indexing API do LangChain usa SHA-1 por padrão, que o próprio LangChain avisa não ser resistente a colisões.)

> **Limite honesto:** aqui o hash serve para **detectar mudança**, não para proteger contra ataque. Quem consegue alterar os arquivos de `data/` consegue alterar o que o tutor responde. A proteção contra conteúdo malicioso nos trechos está no prompt (trechos são dados, não ordens).

### 😌 Qualidade de vida de quem mantém
- **Pode rodar sem medo:** "indexar de novo" nunca custa caro nem estraga nada ([teste](tests/test_incremental.py#L48)).
- **Log que explica o que aconteceu:** `1 atualizados, 17 ignorados, 0 removidos` diz exatamente o que mudou.
- **Monitor de pasta:** salvou o arquivo, está indexado. Ninguém precisa lembrar de rodar um comando ([teste](tests/test_watcher.py#L23)).

</details>

## Limitações do RAG (e como lidar com elas)

RAG não é mágica: troca "o modelo inventa" por "o modelo responde com o que a busca trouxer", e a busca também erra. Cada limitação abaixo tem o que **já está feito** (✓) e o **próximo passo** (→).

![Limitações do RAG e como lidar com elas](docs/assets/rag-limits.svg)

**Prova real, com antes e depois:** na primeira avaliação, as 3 falhas foram perguntas sobre o Art. 5º. A busca achava o artigo certo em 1º lugar, mas, com 13.464 caracteres, o vetor dele ficava "diluído" (distância 0,36 a 0,40, acima do limite de 0,35). Dividi artigos longos em grupos de incisos, cada um com o caput, e juntei o parágrafo de 74 caracteres ao anterior. Resultado: citação certa de **89% para 96%**, falhas de **3 para 1**, sem mexer no limite. A pergunta que ainda falha ("casa à noite", distância 0,377) está registrada como próximo passo. Detalhes em [docs/rag-limitations.md](docs/rag-limitations.md).

## De onde vem cada número

Todo número deste README pode ser reproduzido ou conferido:

| Número | O que é | Como conferir |
|---|---|---|
| **28 pedaços** | Todo o material de exemplo: 14 da lei (Arts. 1º–4º e 6º + 9 partes do Art. 5º), 5 seções do resumo, 6 parágrafos da aula, 3 páginas do PDF | `python -m src.cli index` → `sync: ... 28 ignorados` |
| **0 embeddings** ao reindexar | Nada mudou, então nada vai para a API | mesmo log acima; [teste](tests/test_incremental.py#L48) |
| **4 requisições** numa reindexação completa | Uma por arquivo; cada requisição leva até 50 pedaços | [`llm_client.py`](src/llm_client.py) (`embed_documents`) |
| **1 atualizado, 17 ignorados** | Edição da seção Crase com o monitor ligado, em 2026-11-27, quando o material tinha 18 pedaços | [jornada, etapa 2](docs/journey.md) |
| **0,35** (limite do "não sei") | Calibrado com o Gemini: trecho relevante a 0,20–0,28; fora do tema a 0,39–0,43 | [jornada, etapa 1](docs/journey.md) |
| **13.464 e 74 caracteres** | O maior (Art. 5º inteiro) e o menor pedaço, antes da correção | [limitações, item 3](docs/rag-limitations.md) |
| **4,53 → 4,80**, **89% → 96%**, **3 → 1** | Avaliação de 30 perguntas antes e depois de dividir o Art. 5º | [`eval/results/`](eval/results/) (JSON de cada rodada) e [relatório](docs/assets/eval-report.md) |
| **0 vulnerabilidades** | `pip-audit` nas dependências, sem nenhum ignore | CI do GitHub em todo commit |
| **4 CVEs** do Chroma | Motivo da troca pelo sqlite-vec | [decisão 0003](docs/decisions/0003-chromadb-server-vulns.md) |
| **1.000 requisições/dia** (Groq) | Limite lido nos cabeçalhos da API nesta conta | [decisão 0004](docs/decisions/0004-groq-for-eval.md) |
| **75% / 79%** de concordância | Notas do juiz comparadas com as de uma pessoa em 8 respostas | [`eval/human_scores.jsonl`](eval/human_scores.jsonl) e [detalhes](docs/judge-agreement.md) |
| **111 testes** | Rodam com LLM falso, sem rede | `pytest` |

## Decisões técnicas

- **Cortar por estrutura, não por tamanho:** lei por artigo, resumo por seção, PDF por página. A citação fica precisa e um trecho nunca mistura dois artigos.
- **Banco vetorial atrás de uma interface pequena:** trocar o Chroma pelo sqlite-vec mexeu em um arquivo de código só (`store.py`).
- **Indexação própria em vez da Indexing API do LangChain:** comparei as duas com [testes que rodam o `index()` de verdade](tests/test_langchain_indexing_api.py). Ver [langchain-comparison.md](docs/langchain-comparison.md).
- **Trechos recuperados são dados, não ordens:** proteção contra prompt injection ([teste](tests/test_rag.py#L54)).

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
python -m src.cli chat --user ana  # conversa com memória e agentes (use nomes fictícios)
python -m src.cli router-eval      # confere o roteador nos 10 casos
pytest                             # 111 testes, sem chamar a API
```

## Dados
Só material livre: legislação (sem direito autoral, Lei 9.610/98, art. 8º, IV) e textos sintéticos escritos para o projeto. Detalhes em [data/README.md](data/README.md).

## Transparência
Desenvolvido com auxílio de LLM, com outputs testados.

---

*English version will be added in stage 7.*
