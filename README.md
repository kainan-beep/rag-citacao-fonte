# Tutor de Estudos com RAG

> Tutor com IA para quem estuda para concurso: responde sobre o seu material de estudo, de qualquer matéria, sempre citando a fonte, e se atualiza sozinho quando o material muda.

🚧 **Em construção** (etapa 4 de 7: avaliação feita, falta a conferência humana do juiz). Acompanhe a [jornada](docs/journey.md) e o [plano](docs/plan.md).

## O problema
Quem estuda para concurso acumula PDFs, leis, resumos e aulas de várias matérias, e perde tempo procurando onde está cada coisa. O material muda (leis são alteradas, resumos são reescritos). Um chatbot comum inventa a resposta e não diz de onde tirou.

## A solução
- **RAG com citação obrigatória:** o prompt exige que a resposta cite a fonte (artigo, seção, parágrafo ou página), e toda resposta vem com a lista dos trechos usados. Se nenhum trecho do material é parecido com a pergunta, responde "não sei" sem nem chamar o LLM.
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
| Reindexar sem mudanças | **0 chamadas de embedding** (21 trechos ignorados) |
| Editar 1 seção com o monitor ligado | **1 atualizado, 17 ignorados** (medido quando o material tinha 18 trechos, antes do PDF), e a próxima pergunta já usa o texto novo |
| Perguntas fora do material | "não sei" **sem chamar o LLM** |
| Vulnerabilidades em dependências (`pip-audit`) | **0**, sem nenhum ignore (troquei o Chroma pelo sqlite-vec, ver [decisão 0003](docs/decisions/0003-chromadb-server-vulns.md)) |
| Testes | **58**, rodam em ~2 s sem gastar API |
| Avaliação LLM-as-a-Judge (30 perguntas) | fidelidade **5,0** · acerto **4,53** · citação **4,53** (notas de 1 a 5; tutor Qwen e juiz gpt-oss na Groq, ver [decisão 0004](docs/decisions/0004-groq-for-eval.md) e o [relatório](docs/assets/eval-report.md)) |
| Citação certa, medida sem LLM | **89%** · fora do material → "não sei" em **100%** |
| Falhas encontradas pelo eval | **3** "não sei" indevidos, todos no Art. 5º (ver [limitações](docs/rag-limitations.md)) |

## Por que indexação incremental com hash?

Cada pedaço do material ganha uma **impressão digital**: o SHA-256 do texto, junto com a data da redação e o modelo de embedding. Antes de processar, o sistema compara essa impressão com a da última vez. Se for igual, pula; se mudou, refaz só aquele pedaço; se sumiu, apaga.

![Vantagens da indexação incremental com hash](docs/assets/hash-benefits.svg)

<details>
<summary><b>Detalhes de cada vantagem</b></summary>

### 💰 Economia
O material de exemplo tem **21 pedaços**: 6 artigos da CF, 5 seções do resumo, 7 parágrafos da aula e 3 páginas do PDF.

| Sem hash (reindexa tudo) | Com hash (só o que mudou) |
|---|---|
| Editou 1 artigo → 21 embeddings | Editou 1 artigo → **1 embedding** |
| Rodar de novo sem mudanças → 21 embeddings (4 requisições) | Rodar de novo sem mudanças → **0 embeddings, 0 requisições** |
| Custo cresce com o **tamanho** do acervo | Custo cresce com o tamanho da **mudança** |

*Embedding* é o vetor de um pedaço; *requisição* é uma ida à API, que leva até 50 pedaços de uma vez. A cota e o custo contam os dois.

O plano gratuito do Gemini tem limites por minuto e por dia, e um acervo grande consumiria esses limites só para reprocessar o que já estava pronto. Quanto maior o acervo e menor a mudança, maior a economia.

### 🎯 Qualidade das respostas
- **Sempre atualizado:** com o monitor ligado, editar um artigo atualiza o banco em segundos, e a próxima pergunta já usa o texto novo. Lei alterada não continua sendo citada na versão antiga.
- **Sem "fantasmas":** o que foi apagado do material sai do banco. Sem isso, o tutor continuaria citando uma regra que você removeu.
- **Sem vetores misturados:** trocar o modelo de embedding força a reindexação. Vetores de modelos diferentes não se comparam, e misturá-los pioraria a busca **sem nenhuma mensagem de erro**.
- **Sem duplicatas:** o ID de cada pedaço é estável (`arquivo::Art. 5º`), então reindexar substitui em vez de copiar. Duplicatas ocupariam as 3 vagas da busca com o mesmo texto.

### 🛡️ Segurança e integridade dos dados
- **Falha sem dado errado:** o banco vetorial é gravado **antes** do registro. Se cair no meio, o registro continua com o estado antigo e a próxima execução refaz o trabalho. Na ordem inversa, o registro diria "já atualizado" para um texto velho, para sempre.
- **Idempotente:** rodar uma vez ou dez vezes dá o mesmo resultado (há teste para isso).
- **Autorrecuperação:** se o `vectors.db` for apagado, o sistema percebe que o registro lembra de vetores que não existem e reconstrói.
- **Arquivo ilegível não apaga nada:** um PDF corrompido é reportado e pulado; os pedaços dele que já estavam indexados ficam onde estão.
- **Rastreabilidade:** o registro guarda quando cada pedaço foi indexado, de qual versão e com qual modelo.
- **Hash forte:** SHA-256. A chance de dois textos diferentes darem o mesmo hash é desprezível, menor que a de um meteoro cair no seu PC durante a indexação. (A Indexing API do LangChain usa SHA-1 por padrão, que o próprio LangChain avisa não ser resistente a colisões.)

> **Limite honesto:** aqui o hash serve para **detectar mudança**, não para proteger contra ataque. Quem consegue alterar os arquivos de `data/` consegue alterar o que o tutor responde. A proteção contra conteúdo malicioso nos trechos está no prompt (trechos são dados, não ordens).

### 😌 Qualidade de vida de quem mantém
- **Pode rodar sem medo:** "indexar de novo" nunca custa caro nem estraga nada.
- **Log que explica o que aconteceu:** `1 atualizados, 17 ignorados, 0 removidos` diz exatamente o que mudou.
- **Monitor de pasta:** salvou o arquivo, está indexado. Ninguém precisa lembrar de rodar um comando.

</details>

## Limitações do RAG (e como lidar com elas)

RAG não é mágica: troca "o modelo inventa" por "o modelo responde com o que a busca trouxer", e a busca também erra. Cada limitação abaixo tem o que **já está feito** (✓) e o **próximo passo** (→).

![Limitações do RAG e como lidar com elas](docs/assets/rag-limits.svg)

**Prova real:** na avaliação, as 3 falhas foram perguntas sobre o Art. 5º. A busca achou o artigo certo em 1º lugar, mas, por ele ter 13.464 caracteres, o vetor ficou "diluído" (distância 0,36 a 0,40) e passou do limite de 0,35. É a limitação nº 3 acontecendo. Detalhes em [docs/rag-limitations.md](docs/rag-limitations.md).

## Decisões técnicas

- **Cortar por estrutura, não por tamanho:** lei por artigo, resumo por seção, PDF por página. A citação fica precisa e um trecho nunca mistura dois artigos.
- **Banco vetorial atrás de uma interface pequena:** trocar o Chroma pelo sqlite-vec mexeu em um arquivo de código só (`store.py`).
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
pytest                             # 58 testes, sem chamar a API
```

## Dados
Só material livre: legislação (sem direito autoral, Lei 9.610/98, art. 8º, IV) e textos sintéticos escritos para o projeto. Detalhes em [data/README.md](data/README.md).

## Transparência
Desenvolvido com auxílio de LLM, com outputs testados.

---

*English version will be added in stage 7.*
