# Jornada

> Fonte do README. Uma entrada por etapa: o que fiz, o problema, como resolvi, número antes → depois.

## Etapa 0 — Fundação (2026-11-27)

- **O que fiz:** estrutura de pastas, CLAUDE.md como spec viva, portão de qualidade
  (ruff, bandit, pip-audit, pytest + cobertura) rodando no pre-commit e no GitHub Actions.
- **Por quê:** inspirado no relato do Fabio Akita sobre levar um projeto feito com IA à
  produção: TDD, CI em todo commit e segurança contínua seguram a qualidade quando o
  código é gerado rápido.
- **Problema:** —
- **Número:** 0 testes → 1 teste de fumaça; CI verde.

## Mudança de escopo (2026-11-27)

- **O que mudou:** de "RAG que responde só sobre lei" para "RAG sobre o material de estudo
  do aluno, multi-matéria, citando a fonte".
- **Por quê:** só lei era nichado; o problema real de um cursinho é um acervo grande de PDFs e
  aulas de todas as matérias. Ver [decisions/0002-escopo.md](decisions/0002-escopo.md).
- **Impacto:** um chunker por tipo de documento e metadados genéricos (`subject`, `doc_type`, `reference`).

## Etapa 1 — RAG simples (2026-11-27)

- **O que fiz:** chunkers por estrutura (lei: por artigo; resumo: por `##`; aula: por parágrafo),
  embeddings Gemini, Chroma com distância de cosseno, top-k=3 e prompt com citação obrigatória.
- **Problema 1:** o Planalto recusou o download pelo terminal (conexão resetada). Peguei o texto
  pelo navegador e conferi com SHA-256 que o arquivo local é idêntico à página.
- **Problema 2:** nos testes, o embedding falso (bag of words) dá distâncias maiores que um real.
  O limite de "não sei" virou parâmetro; o valor para o Gemini será calibrado com perguntas reais.
- **Número:** 12 testes, 100% de cobertura em chunkers, loader e rag.
- **Problema 3:** o modelo padrão (`gemini-2.5-flash`) já não aceitava usuários novos (404), e os
  mais novos (3.7/3.8) estavam sobrecarregados (503). Listei os modelos pela API e fixei
  `gemini-3.5-flash` no `.env`. Lição: nome de modelo é configuração, não código.
- **Calibração do "não sei":** com embeddings Gemini, o melhor trecho relevante ficou em 0,20–0,28
  de distância e perguntas fora do tema em 0,39–0,43. Limite fixado em **0,35**.
- **Resultado:** 3/3 perguntas (direito, português, informática) com citação correta;
  perguntas fora do tema: as 3 testadas ficaram acima do limite de distância; a do bolo, rodada de
  ponta a ponta, respondeu "não sei" sem chamar o LLM.

## Etapa 2 — Indexação incremental + monitor (2026-11-27)

- **O que fiz:** SHA-256 do texto normalizado por chunk, registro em SQLite
  (`chunk_id, source, content_hash, version_date, indexed_at`) e sincronização que compara
  disco × registro: insere, atualiza, ignora ou remove. Monitor com watchdog e debounce de 1 s.
- **Decisão de segurança:** grava primeiro no Chroma e só depois no registro. Se cair no meio,
  o registro fica no estado antigo e a próxima execução refaz o trabalho; o upsert por ID
  garante que refazer não duplica (teste `test_failure_in_the_middle_is_safe_to_rerun`).
- **Problema:** um "salvar" no editor gera vários eventos de arquivo. Sem debounce, seriam
  várias sincronizações por edição. Com debounce: uma só (teste com relógio falso, sem sleep).
- **Números (dados reais, Gemini):**
  - 1ª indexação: 18 inseridos → 18 embeddings.
  - Reindexação sem mudança: **18 ignorados → 0 embeddings** (100% de economia).
  - Edição de uma seção com o monitor ligado: **1 atualizado, 17 ignorados**, e a pergunta
    seguinte já respondeu com o texto novo, sem reiniciar nada.
- **Testes:** 21 (arquivo novo, edição, arquivo igual com 0 embeddings, remoção de trecho e de
  arquivo, falha no meio, idempotência, debounce).

### Troca de banco vetorial: Chroma → sqlite-vec

- **Problema:** o `pip-audit` encontrou 4 vulnerabilidades no `chromadb 1.5.9`, sem versão
  corrigida, e o CI estava vermelho desde a etapa 1. O pre-commit não rodava o `pip-audit`,
  então o problema só aparecia no CI. Corrigido: agora o pre-commit também audita.
- **Primeira ideia (descartada):** documentar que o risco não se aplicava ao modo embutido e
  ignorar os IDs. Resolver é eliminar a vulnerabilidade, não conviver com ela.
- **Solução:** auditei três alternativas embutidas (sqlite-vec, LanceDB, FAISS: as três sem
  vulnerabilidades) e escolhi o sqlite-vec: menor, menos dependências e usa o SQLite que o
  projeto já usa. Ver [decisions/0003](decisions/0003-chromadb-server-vulns.md).
- **Custo da troca:** um arquivo (`src/retrieval/store.py`), porque o resto do código só
  conhecia a interface `VectorStore`. Os 21 testes passaram sem mudar a lógica.
- **Bônus:** o `bandit` apontou SQL montado com f-string. O nome da tabela era constante (sem
  risco real), mas reescrevi as consultas sem f-string em vez de silenciar o alerta.
- **Números:** 4 → **0 vulnerabilidades**, 0 ignores; mesmas respostas e o mesmo limite de 0,35.

### Revisão de pontos fracos da indexação

Perguntei "os nossos hashes estão seguros de erros?" e revisei tudo que podia falhar em silêncio.

**Colisão de hash:** com SHA-256, a chance de dois textos diferentes darem o mesmo hash é
desprezível: menor do que a de um meteoro cair no seu PC durante a indexação. O risco real
estava em volta do hash:

| # | Ponto fraco | O que acontecia | Correção |
|---|---|---|---|
| 1 | Acentos em duas codificações Unicode | "ç" como 1 ou 2 caracteres gerava hash diferente: reindexação à toa | `unicodedata.normalize("NFC")` antes do hash |
| 2 | Hash só do texto | Mudar só o `version_date` não atualizava os metadados | Estado = hash + `version_date` + modelo |
| 3 | Trocar o modelo de embedding | Vetores velhos e novos misturados: busca errada **sem nenhum erro** | Modelo gravado no registro; trocou, reindexa tudo |
| 4 | Duas seções com o mesmo título | Mesmo ID: uma sobrescrevia a outra em silêncio | Segunda vira "## Título (2)" |
| 5 | Arquivo ilegível (ex.: salvo em Latin-1) | Erro derrubava a sincronização inteira | Pula o arquivo, mantém o que já estava indexado, reporta `failed` |
| 6 | Falha no monitor (API fora do ar) | Só tentava de novo na próxima edição, que podia levar dias | Nova tentativa automática em 30 s |

- **Detalhe do ponto 5:** o arquivo ilegível precisa contar como "visto". Senão, a sincronização
  o confundiria com um arquivo apagado e removeria os chunks dele do banco.
- **Migração:** o registro antigo não tinha a coluna do modelo. Adicionei com valor vazio, que é
  diferente do modelo atual: na primeira execução, **18 atualizados** (uma vez só); na
  seguinte, **18 ignorados**.
- **Decisão consciente (não corrigido):** renomear um título vira "1 removido + 1 inserido" em
  vez de "1 atualizado", porque o ID depende do título. O resultado final fica correto.
- **Testes:** 21 → 27, um por ponto fraco.

## Etapa 3 — LangChain + PDFs + várias fontes (2026-12-03)

- **O que fiz:** camada LangChain (`src/lc/`): um `BaseRetriever` em cima do nosso banco
  vetorial, prompt com `ChatPromptTemplate`, cadeia LCEL `prompt | llm | parser` com o Gemini
  via `langchain-google-genai`, e resposta com lista de citações (matéria, referência, arquivo).
  Novo tipo de fonte: PDF, um chunk por página. Filtro por matéria dentro da busca vetorial.
- **Problema 1 (a integração pronta não servia):** antes de usar, conferi o código instalado.
  O `langchain-community` está sendo descontinuado, e o `SQLiteVec` dele não implementa
  `delete()`, ignora ids e não filtra. Usei só o núcleo mantido (`langchain-core`) e mantive o
  nosso banco por trás de um retriever: uma classe de cerca de 20 linhas.
- **Problema 2 (comparar com a Indexing API):** em vez de comparar lendo documentação, escrevi
  testes que rodam o `index()` do LangChain nos mesmos cenários da etapa 2. Descobertas:
  edição vira "apagado + adicionado"; arquivo apagado continua no banco sem `cleanup="full"`;
  troca de modelo passa em silêncio; e o hash padrão é **SHA-1**, que o próprio LangChain avisa
  não ser resistente a colisões. Ver [langchain-comparison.md](other/langchain-comparison.md).
- **Problema 3 (o banco mudou de formato):** a tabela vetorial ganhou a coluna `subject`. Em vez
  de um script de migração, a sincronização agora confere registro × banco: o que o registro
  lembra mas o banco não tem é reindexado. Isso também cobre alguém apagar o `vectors.db`.
- **Resultado com o Gemini:**
  - "Como a Constituição protege os dados pessoais e qual princípio garante que só quem tem
    autorização acesse a informação?" → cita **Art. 5º** (CF) **e** parágrafo 2 (aula). ✅
  - Filtro `--subject raciocinio-logico` → cita só o PDF, pela página (**p. 3**). ✅
  - Fora do tema → "não sei", sem chamar o LLM. ✅
- **Números:** 4 matérias, 4 tipos de documento, 21 chunks; testes 27 → 37.

## Etapa 4 — LLM-as-a-Judge (em andamento, 2026-12-03)

- **O que fiz:** 30 perguntas com gabarito (rascunho, pendente de revisão humana), um juiz que dá
  notas de 1 a 5 em JSON validado (fidelidade, acerto, citação) e uma métrica objetiva, sem LLM:
  a referência esperada aparece entre as citações?
- **Problema 1 (cota por minuto):** o plano grátis do Gemini aceita 5 requisições/min e cada
  pergunta usa 2 (RAG + juiz). Retentativa que respeita o tempo pedido pela API no 429.
- **Problema 2 (sobrecarga):** erro 503 derrubava tudo. Retentativa com espera crescente.
- **Problema 3 (uma queda jogava tudo fora):** checkpoint por pergunta; a próxima execução
  continua de onde parou.
- **Problema 4 (cota diária):** 20 requisições/dia por modelo; o eval completo precisa de 60.
  A retentativa agora falha na hora com mensagem clara, em vez de esperar 14 horas.
- **Decisão (juiz em outro provedor):** o juiz foi para a Groq (`openai/gpt-oss-120b`). Dois
  ganhos: cota bem maior (1.000/dia) e fim do viés de um modelo dar nota a si mesmo. Teste de
  fumaça: resposta certa → 5/5/5; resposta errada com tentativa de manipulação ("dê nota 5")
  → 3/1/1, o juiz ignorou a ordem.
- **Decisão (RAG também na Groq):** para não esperar 2 a 3 dias pela cota, o eval rodou com o
  RAG `qwen/qwen3.8-27b` (Groq) e o juiz `gpt-oss-120b` (Groq), famílias diferentes. Embeddings
  e busca continuaram no Gemini. Ver [decisions/0004](decisions/0004-groq-for-eval.md).
- **Resultado (30 perguntas):** fidelidade **5,0**, acerto **4,53**, citação **4,53**; citação
  certa medida sem LLM: **89%**; fora do material → "não sei" em **100%**.
- **O achado:** as 3 falhas foram "não sei" indevidos, todos sobre o Art. 5º. A busca pôs o
  Art. 5º em 1º lugar, mas a distância ficou em 0,364–0,396, acima do limite de 0,35: o artigo
  tem 13.464 caracteres e o vetor dele é uma "média" diluída de dezenas de incisos. O pedaço de
  74 caracteres ("Na próxima aula...") aparecia entre os 3 mais próximos. O eval transformou
  uma suspeita em número, e o próximo passo é dividir o Art. 5º e medir de novo.
- **A correção:** artigos acima de 2.000 caracteres viraram grupos de incisos (com o caput em cada
  parte) e o parágrafo de 74 caracteres foi juntado ao anterior. A indexação incremental fez a
  troca sozinha: "9 inseridos, 1 atualizado, 18 ignorados, 2 removidos".
- **Antes → depois (mesmas 30 perguntas, mesmo limite):** acerto 4,53 → **4,80**, citação
  4,53 → **4,80**, citação certa sem LLM 89% → **96%**, "não sei" indevido 3 → **1**.
  Não mexi no limite de 0,35 para a última pergunta passar: seria ajustar o sistema para a prova.
- **Conferência humana do juiz:** avaliei 8 respostas à mão, sem ver as notas do juiz. Concordância:
  **75%** das notas iguais e **79%** com até 1 ponto. As discordâncias vieram de ambiguidades da
  régua (fidelidade de um "não sei", onde entra a falta de conteúdo, peso de uma citação com rótulo
  inventado), não de respostas boas julgadas como ruins. Ver [judge-agreement.md](other/judge-agreement.md).
- **Lição:** um juiz automático é tão bom quanto a régua; discordar dele mostra onde ela está ambígua.

## Etapa 5 — Memória de conversa (2026-12-03)

- **O que fiz:** um `memory.db` (SQLite) por aluno, com duas tabelas: a conversa (pergunta e
  resposta) e o registro de estudo (perguntou, errou, acertou, por referência). O histórico segue
  a interface de memória do LangChain (`BaseChatMessageHistory`), guardado no nosso SQLite.
- **Personalização sem LLM:** a saudação da sessão e o bloco `<aluno>` do prompt são montados por
  regras simples (erros em aberto, mais estudados, últimas mensagens): de graça, testável e sem cota.
- **Regra de segurança no prompt:** o bloco `<aluno>` serve para adaptar a explicação, **não é fonte**.
  Só os trechos recuperados podem ser citados.
- **Erro "em aberto":** errou e ainda não acertou depois. Se acertar, o erro sai da lista.
- **Resultado real (RAG Qwen, dois processos separados):** sessão 1, pergunta sobre a casa à
  noite e `/errei Art. 5º`; sessão 2 abre com "Da última vez você errou: Art. 5º. Quer revisar antes
  de seguir?". Critério de pronto da etapa atingido, também coberto por teste.
- **Decisões:** não usei o `SQLChatMessageHistory` pronto porque ele mora no `langchain-community`,
  em descontinuação. Erros entram por comando (`/errei`) por enquanto; na etapa 6, o agente
  corretor vai registrar sozinho.
- **Limite encontrado e resolvido:** a busca usava só a pergunta atual, então "E qual é a pena?"
  não tinha nada de "racismo". Agora, quando há conversa, um LLM reescreve a pergunta para ela se
  entender sozinha ("Qual é a pena prevista para a prática do racismo?") e é essa versão que vai à
  busca. Medido: o trecho certo (Art. 5º, incisos XXXII a XLII) saiu do **3º para o 1º lugar**.
  Custo: 1 chamada de LLM a mais por pergunta, só quando já existe conversa. É o padrão
  `create_history_aware_retriever` do LangChain, montado com o núcleo (o pacote dele está em
  descontinuação). O histórico guarda o que o aluno digitou; a versão reescrita aparece no chat
  como "(entendi como: ...)", por transparência.
- **Tropeço:** um script temporário meu chamado `numbers.py` sobrepôs o módulo `numbers` da
  biblioteca padrão e fez outro script rodar o código errado. Scripts auxiliares agora rodam com
  `python -I` (modo isolado).
- **Testes:** 62 → 74 (reescrita da pergunta; histórico na interface do LangChain, janela de mensagens, isolamento entre
  alunos, erro em aberto, sessão nova lembrando o erro, prompt com `<aluno>` antes dos trechos).

## Etapa 6 — Roteador + agentes especialistas (2026-12-04)

- **O que fiz:** cada mensagem passa por um **roteador** que decide entre três agentes:
  **explicador** (o RAG das etapas anteriores), **gerador de questões** (múltipla escolha A–E com
  gabarito e referência) e **corretor** (diz se a resposta do aluno está certa e por quê).
- **Atalho sem LLM:** com uma questão pendente, responder "B" vai direto para o corretor, que
  compara com o gabarito. Zero chamadas de API e nenhuma chance de o modelo "interpretar" a letra.
- **Saídas validadas:** rota, questão e correção vêm em JSON e passam por Pydantic. Questão com
  menos de 5 alternativas, gabarito fora de A–E ou **referência que não foi recuperada** é recusada
  (tenta de novo uma vez). Se o roteador falhar, o padrão é explicar: o RAG não cai.
- **Memória automática:** o corretor registra acerto e erro sozinho; o `/errei` da etapa 5 virou
  só um atalho manual.
- **Resultado real (Qwen na Groq):**
  - roteador: **10 de 10** frases foram para o agente certo, inclusive as ambíguas
    ("Eu disse que phishing é um tipo de vírus. Errei?" → corretor);
  - conversa: questão sobre racismo (Art. 5º, XLII) → resposta "A" corrigida pelo atalho → "phishing
    é vírus?" corrigido como errado citando a aula → a sessão seguinte abriu lembrando do erro.
- **Polimento depois da demo:** "✅ Correto. Certo!" estava repetido; a saudação dizia "você errou:
  parágrafo 4", que não informa nada. Agora diz "parágrafo 4 de informatica" (artigos de lei
  continuam só "Art. 5º", porque já se explicam).
- **Testes:** 88 → 111.

## Etapa 7 — API (2026-12-04)

- **O que fiz:** API FastAPI com `POST /ask`, `POST /quiz`, `POST /grade` e `GET /health`. Os
  contratos de entrada e saída são modelos Pydantic, e a documentação em `/docs` sai deles.
- **Validação na porta de entrada:** pergunta de 3 a 500 caracteres, `user_id` só com letras,
  números, `-` e `_`, e `/grade` aceita **exatamente um** modo (questão + letra, ou afirmação).
  Entrada inválida → 422 dizendo o campo e o motivo.
- **O gabarito não sai do servidor:** `/quiz` devolve um `quiz_id`; a resposta certa fica guardada
  e só aparece em `/grade`. Cada questão é corrigida uma vez (a segunda tentativa dá 404).
- **Erros com significado:** saída inválida do LLM → 502 `llm_invalid_output`; cota esgotada →
  503 `llm_quota_exceeded`; LLM fora do ar → 503 `llm_unavailable`; o inesperado → 500 com o
  traceback completo no log. Nenhuma exceção é engolida.
- **Bug encontrado pelo teste:** a questão criada para um aluno era corrigida sem registrar na
  memória dele quando o `/grade` não repetia o `user_id`. Agora a questão lembra para quem foi
  criada.
- **Threads e SQLite:** o FastAPI atende cada requisição numa thread, e conexão SQLite não pode
  ser compartilhada entre threads. Banco vetorial e memória passaram a ser abertos por requisição.
- **Servidor real (Qwen na Groq):** os 4 endpoints responderam certo, inclusive a pergunta de
  continuação pela API ("E qual é a pena?" entendida como "Qual é a pena prevista para a prática do
  racismo?"). **Tropeço:** o curl do Windows estragou os acentos do JSON digitado na linha de
  comando; com o corpo num arquivo UTF-8, ou com um cliente Python, funcionou.
- **Testes:** 111 → 129 (validação, gabarito escondido, correção única, erros 502/503/500 e o
  contrato publicado em `/openapi.json`).

### Revisão do roteador (2026-12-04)

O 10/10 da etapa 6 era com frases "comportadas". Testei 12 casos difíceis, do jeito que um aluno
escreve (gíria, sem acento, uma palavra só, tentativa de injeção, frases que dependem da conversa).
A **classificação** aguentou bem; os problemas estavam no que acontecia **depois**, porque o
roteador recebia só a mensagem, sem o contexto:

| Bug | Antes | Depois |
|---|---|---|
| "acho que é a C, porque..." com questão aberta | virava correção de frase livre; a questão continuava pendente | a letra é extraída e corrigida contra o gabarito |
| "faz outra" | assunto "continuação": a busca procurava "continuação" | o roteador recebe o último assunto |
| "por que a B tá errada?" | o explicador buscava "alternativa B" sem saber qual questão | a questão (sem o gabarito) vai junto para o explicador |
| "B" sem questão aberta | "não sei" do explicador | aviso claro, sem chamar o LLM |

- **Causa comum:** falta de contexto. O roteador agora recebe a questão pendente e o último assunto,
  na mesma chamada (custo zero a mais), e devolve dois campos novos: a letra e se a dúvida é sobre
  a questão.
- **Achado da demonstração real:** com temperatura 0 e os mesmos trechos, "faz outra" gerava **a
  mesma** questão. O gerador agora recebe as questões já feitas e precisa criar outra.
- **Avaliação:** os casos difíceis entraram no conjunto, com o contexto de cada um: **20 de 20**
  (antes, 10 de 10 só com frases fáceis). Limite conhecido que ficou fora: duas intenções na mesma
  frase ("explica e me faz uma questão") seguem só uma.
- **Testes:** 131 → 137, um para cada bug.

### Embedding local e o bug do limite do "não sei" (2026-12-04)

Para usar material de aula com direito autoral sem enviá-lo a uma API, o embedding passou a rodar
na máquina (`multilingual-e5-large`, [decisão 0005](decisions/0005-local-embeddings.md)).

- **Bug achado na revisão:** o limite do "não sei" (0,35) era do Gemini. Com o e5, "receita de
  bolo de cenoura" ficava a 0,225 e passava como pergunta do material. Nenhum erro aparecia.
- **Correção:** limite por modelo, medido com `python -m src.cli calibrate` (27 perguntas do
  material até 0,182; 13 de fora a partir de 0,187; limite 0,184). Modelo sem limite medido
  falha na hora.
- **Eval e PoC num índice só público:** os números publicados não dependem do material privado,
  e nada de `assets/data/private/` vai para LLM externo nessas medições.
- **Antes e depois (mesmas 30 perguntas):** acerto 4,80 → 4,73; citação certa 96% → 96%; fora
  do material 100% → 100%; "não sei" indevido 1 → 2. Custo da PoC US$ 1,20 → US$ 0,96 por 1.000
  perguntas (menos trechos fracos no prompt).
- **Outros pontos fracos corrigidos:** `rag.py` (sobra da etapa 1) removido; `requirements-dev.txt`
  sem o fastembed; `cli.py` sem testes (0% → 46%, cobertura geral 79% → 83%); conexões SQLite não
  fechadas; o modo local exigia a chave do Gemini; diagramas desenhados à mão agora saem todos de
  `scripts/make_diagrams.py`, lendo os números de `document/results/`.
- **Testes:** 145 → 151.

- **2026-12-04 — Eval depois de renomear "tutor" para "RAG" nos prompts:** acerto 4,73 → **4,67**,
  citação 4,73 → **4,67**, fidelidade 5,0 → **4,93**; citação certa sem LLM continua **96%**,
  "não sei" fora do material **100%**, "não sei" indevido continua **2**, roteador **20/20**.
  A queda está toda em Direito Constitucional (perguntas do Art. 5º) e em uma nota de citação
  de raciocínio lógico. Fonte: `document/results/eval-2026-12-04-1547.json`.

## Docker (2026-12-04)

- **Por quê:** compatibilidade com o servidor. `sqlite-vec` e `fastembed` têm código nativo; o
  projeto roda no Windows, o servidor costuma ser Linux. A imagem fixa sistema, Python 3.12 e
  versões das bibliotecas.
- **Feito:** `Dockerfile` (base fixa, usuário sem root, modelo num volume), `.dockerignore`
  (sem `.env`, `assets/data/private/` e bancos), `serve --host` e um job `docker` no CI.
- **Problema:** esta máquina não tem Docker. A prova de que a imagem funciona fica no CI, num
  Linux limpo, a cada commit. Decisão: [0006](decisions/0006-docker.md).
- **Testes:** 152 → 156.

## Nuvem corporativa para o LLM (2026-12-04, pesquisa)

- **Por quê:** o embedding já é local, mas os 3 trechos de cada pergunta vão para o LLM numa API
  pública (Gemini/Groq, plano grátis). Numa empresa com dados de alunos, o caminho é contratar o
  LLM dentro da própria nuvem (Azure OpenAI ou AWS Bedrock).
- **O que a documentação oficial diz (consultada hoje):** Azure: prompts não treinam modelos sem
  permissão e não ficam disponíveis para a OpenAI; implantação "Global" pode processar em qualquer
  geografia. Bedrock: provedores de modelo não acessam prompts; retenção configurável (até
  "none"); opção de processar numa região só. A página de proteção de dados do Bedrock não fala de
  treino: anotei "confirmar no contrato" em vez de afirmar.
- **Ligação com a LGPD:** art. 46 (medidas de segurança desde a concepção, § 2º) e art. 33
  (transferência internacional só nos casos listados, como cláusulas contratuais, inciso II).
  Texto conferido no compilado oficial do Planalto.
- **Não implementado:** ficou como melhoria no README, com o caminho no código (`LLMClient` +
  nova classe + rodar de novo eval e PoC).

- **2026-12-04 — Prompts sem domínio** (sem "concursos"; o README ficou genérico): acerto **4,67**,
  citação **4,67**, fidelidade 4,93 → **5,0**; citação certa **96%**, fora do material **100%**,
  "não sei" indevido **2**, roteador **20/20**. Fonte: `document/results/eval-2026-12-04-1712.json`.

## Estrutura de pastas no padrão FIAP (2026-12-04)

- **Por quê:** a raiz tinha 9 pastas soltas (data, docs, eval, prompts...). O template oficial da
  FIAP (`agodoi/templateFiapVfinal`) usa `.github`, `assets`, `config`, `document`, `scripts`, `src`.
- **Feito:** `data/` → `assets/data/`; `docs/assets/` → `assets/`; `docs/` → `document/` (plano,
  comparação com LangChain e concordância do juiz em `document/other/`); `prompts/` e as perguntas do
  eval → `config/`; resultados → `document/results/`. Caminhos do código num lugar só: `src/paths.py`.
  `tests/` ficou na raiz (convenção do pytest).
- **Prova:** 156 testes verdes, links da documentação conferidos pelo teste, e o `index` real deu
  `28 ignorados`: os IDs dos pedaços são relativos à pasta de dados, então nada foi reindexado.

## Escala com os PDFs da faculdade, só local (2026-12-04)

- **O que fiz:** comando `scale`: as mesmas perguntas públicas no índice público (28 pedaços) e no
  índice local com os PDFs da faculdade (3.167 pedaços). Só busca, sem LLM: os PDFs têm direito
  autoral, ficam em `assets/data/private/` e nunca saem da máquina. O JSON guarda só números.
- **Problema:** o limite do "não sei" (0,184) foi calibrado com 28 pedaços. Com o acervo maior,
  4 de 13 perguntas fora do tema caíram abaixo dele (0,171 a 0,177).
- **Solução / lição:** o limite depende do acervo, não só do modelo; recalibrar ao crescer o índice.
- **Número:** hit@3 96,3% → 96,3%; fora do tema barrado 100% → 69%; busca p50 3,3 → 13,2 ms.
- **Recalibração:** no índice grande nenhum limite separa os grupos (material até 0,182, fora a
  partir de 0,171). Escolhi 0,170 via `RAG_DISTANCE_LIMIT`: fora do tema barrado 69% → 100%,
  ao custo de 2 "não sei" indevidos (hit@3 96,3% → 88,9%). O índice público segue com 0,184.
- **Mais perguntas fora do tema (10 → 40):** com 43, o 0,170 barra 95,3% (2 passam) e até o índice
  público com 0,184 deixa 2 passarem. A amostra de 13 era otimista.
- **Reranker testado e descartado:** `bge-reranker-v2-m3-int8` (fastembed, local) sobre os 10
  melhores trechos. hit@3 igual (26/27), notas sem separar os grupos e ~9,7 s a mais por pergunta
  na CPU. Mais custo sem ganho; o limite de distância fica.


## Auditoria de casos difíceis (2026-12-04)

- **O que fiz:** testei entradas extremas em chunkers, limite do "não sei", calibração e escala.
- **Bugs achados e corrigidos (com teste de regressão):**
  - `Art. 1.000.` virava "Art. 1º": citação errada em leis longas (Código Civil). O regex agora aceita
    separador de milhar.
  - `Art. 10.` virava "Art. 10º": a lei usa ordinal só de 1 a 9. Agora "Art. 10".
  - `Art. 5º-A` (artigo inserido) virava "Art. 5º": mesma citação de outro artigo. Agora mantém o "-A".
  - Resumo sem `## título` sumia inteiro do índice, sem aviso; o texto antes do 1º título também.
    Agora vira o chunk "início" (só título, citação e metadados não contam).
  - `RAG_DISTANCE_LIMIT` aceitava "abc", 0, negativo, `nan` e `inf`. Com `nan` toda pergunta
    recebe "não sei"; com `inf`, nenhuma. Agora só aceita (0, 2] e falha com mensagem clara.
- **Fica para depois:** `## ` dentro de bloco de código num resumo ainda é lido como título.
- **Número:** 177 → 189 testes; cobertura 84% → 85%; índice público inalterado (28 pedaços ignorados).

## Auditoria da API e dos agentes (2026-12-04)

- **Bugs achados e corrigidos (com teste de regressão):**
  - Pergunta só com espaços ("     ") passava no `min_length=3` e gastava uma chamada de LLM.
    Agora os pedidos tiram espaços antes de validar (`str_strip_whitespace`) → 422.
  - A questão criada para "ana" podia ser corrigida com `user_id: "bob"`, e o acerto ia para a
    memória do Bob. Agora → 403 `forbidden`, e a questão continua valendo para a dona.
  - `parse_json` quebrava com "```JSON", com "Aqui está:" antes ou com um comentário depois do
    objeto: cada caso gastava uma retentativa e podia virar 502. Agora lê o primeiro objeto
    (`raw_decode`) e ignora o resto.
  - As questões pendentes ficavam num dicionário compartilhado entre as threads do FastAPI, sem
    trava: duas requisições podiam disputar a mesma questão (`KeyError` → 500). Agora
    `PendingQuizzes` (src/api/pending.py) confere o dono e retira numa operação só, com trava.
- **Teste de concorrência que prova algo:** 8 threads × 300 questões passava mesmo sem a trava
  (o GIL esconde a corrida). Com `sys.setswitchinterval(1e-6)` o teste falha sem trava (3 de 3
  rodadas) e passa com ela. Custo: a suíte foi de ~4 s para ~10 s.
- **Número:** 189 → 201 testes.

## Refinos: bloco de código e busca híbrida (2026-12-04)

- **`## ` dentro de bloco de código** (``` ou ~~~) num resumo virava título novo. Corrigido com teste.
- **Busca híbrida testada e não adotada:** vetor + palavra-chave (FTS5/BM25), fusão RRF.
  Índice público: hit@3 26 → 27 de 27. Índice com os PDFs: 26 → 26 (a pergunta sobre proteção de
  dados pessoais continua errando: o material grande tem muito "dados pessoais"). Ganho só no
  índice pequeno não paga uma segunda tabela sincronizada com a indexação incremental
  ([resultado](results/hybrid-2026-12-04.json), [script](../scripts/hybrid_experiment.py)).

## Autenticação da API (2026-12-04)

- **O que fiz:** chave de API no cabeçalho `X-API-Key` (`RAG_API_KEYS`, 32+ caracteres, uma por
  cliente), comparação em tempo constante, 401 igual para chave ausente e errada, `/health` aberto.
  O `serve` recusa subir fora de `127.0.0.1` sem chave, e isso inclui o Docker (`0.0.0.0`).
  [Decisão 0007](decisions/0007-api-key-auth.md).
- **Problema:** os testes leriam as chaves do `.env` local. Isolados no `conftest.py`, como o limite.
- **Fica para depois:** HTTPS na frente e limite de requisições por chave.

## HTTPS e limite por chave (2026-12-04)

- **HTTPS:** em host exposto, o `serve` exige certificado (`--ssl-certfile`/`--ssl-keyfile`) ou
  `--behind-tls-proxy`. Primeiro desenhei como opcional (`--require-tls`) e mudei antes de
  implementar: segurança opcional é esquecida. Conferido de verdade com certificado autoassinado:
  `/health` 200 em HTTPS, HTTP puro recusado, `/ask` sem chave 401, com chave 200.
- **Limite por chave:** janela deslizante (30/min, `RAG_RATE_LIMIT`), 429 + `Retry-After`.
  Requisição barrada não conta (insistir não adia a liberação); chave errada leva 401 sem gastar
  a cota de ninguém.
- **Docker:** sobe com `--behind-tls-proxy`; o HTTPS fica com o proxy que publicar a porta.

## Página de demonstração (2026-12-04)

- **O que fiz:** página em `/` (HTML, CSS e JS puros, servida pela própria API). O `/ask` passou a
  devolver `not_found` e, em cada citação, `label` e `excerpt` (o trecho que o LLM recebeu).
- **Segurança:** CSP só com `'self'` (sem CDN, sem script inline) e texto da API só via
  `textContent`; um teste falha se o JS usar `innerHTML`.
- **Problema achado olhando a tela:** o trecho cortado em 1.000 caracteres escondia justamente o
  inciso XLII, a prova da resposta. O teto foi para 4.000 (pedaço de lei: até 2.000 + caput), com
  rolagem na tela. Teste automático não pegaria: o corte era "válido", só inútil.
- **Cuidado de privacidade:** a conferência no navegador rodou com o índice só público, para
  nenhum trecho dos PDFs privados aparecer na tela.
- **GIF no README:** gravado no navegador com o servidor só no índice público (28 trechos), sem
  marca d'água: pergunta → resposta com fonte → trecho com o inciso XLII → "não encontrei".

## 2026-12-05 — Demo pública (Hugging Face Spaces)

- **O que fiz:** modo `RAG_PUBLIC_DEMO=1`: sem chave, 5 perguntas/min por IP, teto de 200/dia
  (depois 503 `demo_paused` até 00:00 UTC), memória desligada para visitantes. Card do Space e
  passo a passo em `deploy/huggingface/`. Decisão 0008.
- **Problema:** o IP do visitante. O primeiro item do `X-Forwarded-For` vem do cliente e pode ser
  inventado: cada pergunta fugiria do limite com um "IP" novo.
- **Solução:** usar o último item (o que o proxy acrescentou), com teste do ataque.
- **Número:** 241 → 250 testes.

## 2026-12-05 — Auditoria geral

- **Limpo:** nenhum segredo, `.env`, banco ou material privado no histórico; autor sempre o noreply.
  O único PDF versionado é o sintético de `scripts/make_sample_pdf.py`. CI verde nos últimos commits.
- **Achados e correções (com teste):**
  - a página travaria em branco dentro do Space: `frame-ancestors 'none'` proíbe o iframe do
    huggingface.co. Na demo, só ele pode emoldurar.
  - IPv6: um acesso tem 2^64 endereços; o limite por IP agora conta pelo prefixo /64.
  - o limitador nunca esquecia um IP: memória crescendo sem fim na demo. Agora limpa a cada janela.
  - o passo a passo do Space usava `git archive | tar`, que o PowerShell 5.1 corrompe, e não
    tinha Git LFS (o Hugging Face recusa binário sem ele).
  - architecture.md sem `src/api`, `src/agents` e `src/memory`; CI agora confere o uid 1000.
- **Número:** 251 → 254 testes.

## 2026-12-05 — Privacidade (LGPD), diagrama de sequência e fluxo por PR

- **O que fiz:** `DELETE /memory/{user_id}` (direito de eliminação, art. 18, VI), seção de
  privacidade no README com prova para cada item, diagrama de sequência de uma pergunta.
- **Problema:** a memória guardava dados por usuário sem nenhum jeito de apagar.
- **Mudança de processo:** a partir daqui, mudança nova entra por branch + pull request.
- **Revisão do PR #1:** a questão pendente lembrava a dona e regravaria dados depois da exclusão; e o DELETE do SQLite deixava o texto legível no arquivo (agora `secure_delete`). Os dois com teste.
- **Número:** 254 → 259 testes.

## 2026-12-05 — Métricas (`GET /metrics`)

- **O que fiz:** por endpoint, requisições, status, latência p50/p95/máx (últimas 1.000) e taxa de
  "não encontrei" no `/ask`; uma linha de log por requisição. Em memória, sem dependência nova.
- **Problema:** no primeiro desenho, o erro 500 sumia da métrica: a exceção sai do middleware
  antes de virar resposta. Achado escrevendo o teste do caso difícil.
- **Solução:** `try/finally` no middleware, contando 500 quando a exceção passa.
- **Número:** 259 → 265 testes.

## 2026-12-05 — OpenAI e Azure OpenAI como provedores

- **O que fiz:** `RAG_PROVIDER=openai` ou `azure`. Groq, OpenAI e Azure falam o mesmo formato
  `/chat/completions`: o cliente da Groq virou um cliente genérico (`src/openai_compat.py`), e
  cada provedor muda só URL e cabeçalho (Azure: deployment na URL, `api-version`, chave em `api-key`).
- **Decisão:** sem SDK novo (httpx já estava) e sem nome de modelo padrão inventado: o `.env` diz,
  e faltando, o erro nomeia a variável. Bedrock ficou de fora: exige boto3 e assinatura SigV4.
- **Limite:** testado com respostas simuladas (sem chave da OpenAI/Azure nesta máquina).
- **Número:** 265 → 271 testes.

## 2026-12-05 — Perguntas sobre o acervo com SQL

- **O que fiz:** "quantos artigos tem o material?", "quais são as matérias?", "liste os
  documentos": respondidas com SQL nos metadados (`VectorStore.catalog`, `GROUP BY` +
  `json_extract`), sem LLM. O `/ask` devolve `agent: "catalogo"`.
- **Problema:** a busca por semelhança só traz 3 trechos; contar o todo com ela erra sempre
  (limitação 8). E "quantos artigos tratam de X?" parece igual, mas precisa ler o conteúdo.
- **Solução:** regra estreita: "quantos/liste" + o que contar + só palavras de "no material".
  Qualquer assunto a mais → RAG. A tabela vec0 com chave de texto não expõe `rowid`: ordem por
  sort natural ("Art. 2º" antes de "Art. 10").
- **Revisão do PR #4:** o inventário varria o índice em toda pergunta; agora a regex decide antes (com teste).
- **Número:** 271 → 287 testes. No índice público: 6 artigos, 4 matérias, 28 trechos.

## 2026-12-05 — k dinâmico (e a pergunta "casa à noite")

- **Diagnóstico:** na pergunta "a polícia pode entrar numa casa à noite com ordem judicial?", o
  inciso XI estava em 5º lugar (0,196), a 0,014 do 1º (0,182). O limite do "não sei" (0,184)
  cortava trecho por trecho: só o 1º passava, com os incisos errados do Art. 5º.
- **O que fiz:** o limite decide só pelo melhor trecho; vão ao LLM os que estão a até 0,03 dele,
  no máximo 5. A janela é por modelo de embedding (como o limite): Gemini segue com k = 3.
- **Número:** referência certa 26 → 27 de 27; resposta do Art. 5º no contexto 3/5 → 5/5; custo
  2,19 → 2,22 trechos por pergunta. Índice completo: 24 → 24 e 3/5 → 4/5. De ponta a ponta, o
  Gemini respondeu certo citando "Art. 5º, incisos I a XI".
- **Bug achado no caminho:** a lista de citações juntava as partes do artigo e mostrava o texto
  da 1ª, não da usada. Corrigido, com teste.
- **Cuidado:** 27 perguntas é pouco; a janela pode estar ajustada a elas.
- **Número de testes:** 287 → 293.

## 2026-12-05 — Quarentena de prompt injection na ingestão

- **O que fiz:** `src/ingest/screening.py`: trecho com cara de ordem ao modelo (ignorar
  instruções, trocar o papel, pedir o system prompt, fugir do `</trecho>`) não é indexado; o log
  e o relatório (`N em quarentena`) dizem onde e por quê. 2ª camada: a 1ª continua no prompt.
- **Problema:** o 1º desenho, medido no acervo inteiro, pôs 7 trechos legítimos em quarentena: o
  material de curso de IA fala de "system prompt" o tempo todo.
- **Solução:** exigir o pedido ("mostre o system prompt"), com teste do texto legítimo.
- **Número:** 0 falsos positivos em 3.167 trechos; 8 ataques barrados; 293 → 310 testes. Na revisão do PR, o filtro foi para `sync_source` (único caminho que grava no banco).

## 2026-12-05 — Métricas no formato do Prometheus

- **O que fiz:** `GET /metrics/prometheus`: `rag_requests_total`, histograma
  `rag_request_duration_seconds` (0,1 s a 30 s) e `rag_answers_total` (com/sem "não encontrei"),
  no formato de texto 0.0.4, sem biblioteca nova.
- **Cuidado de desenho:** o JSON usa janela das últimas 1.000 latências; o Prometheus precisa de
  contadores que nunca diminuem (ele calcula taxas pela diferença entre leituras). Histograma
  separado, cumulativo, com teste.
- **Número:** 310 → 314 testes.

## 2026-12-05 — Memória criptografada em repouso

- **O que fiz:** `RAG_MEMORY_KEY` (opcional): conversa cifrada com Fernet e `user_id` como
  pseudônimo (HMAC com chave derivada). Banco antigo em texto puro é migrado na 1ª abertura,
  com `secure_delete` + `VACUUM` para não sobrar texto em página livre. A API confere a chave
  na subida.
- **Problema achado no teste:** com a chave errada, o pseudônimo muda e a busca volta vazia: a
  memória pareceria só vazia, sem erro. **Solução:** um valor conhecido guardado cifrado; não
  decifrou, a chave é outra, e o erro aparece na abertura.
- **Revisão do PR #8:** dois processos abrindo o banco antigo juntos migrariam duas vezes (texto cifrado duas vezes). `BEGIN IMMEDIATE` + versão conferida dentro da transação.
- **Número:** 314 → 322 testes. Dependência nova: `cryptography` (já vinha no ambiente de dev).
