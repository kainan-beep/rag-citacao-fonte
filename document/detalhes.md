# Detalhes do RAG

Aprofundamento do [README](../README.md): cada seção aqui é independente.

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

Limite honesto: o hash detecta mudança; não protege contra quem consegue alterar assets/data/.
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
- **Sempre atualizado:** com o monitor ligado, editar um artigo atualiza o banco em segundos, e a próxima pergunta já usa o texto novo. Lei alterada não continua sendo citada na versão antiga ([teste](../tests/test_incremental.py#L57)).
- **Sem "fantasmas":** o que foi apagado do material sai do banco. Sem isso, o RAG continuaria citando uma regra que você removeu ([teste](../tests/test_incremental.py#L72)).
- **Sem vetores misturados:** trocar o modelo de embedding força a reindexação. Vetores de modelos diferentes não se comparam, e misturá-los pioraria a busca **sem nenhuma mensagem de erro** ([teste](../tests/test_incremental.py#L132)).
- **Sem duplicatas:** o ID de cada pedaço é estável (`arquivo::Art. 5º`), então reindexar substitui em vez de copiar. Duplicatas ocupariam as 3 vagas da busca com o mesmo texto ([teste](../tests/test_incremental.py#L105)).

### 🛡️ Segurança e integridade dos dados
- **Falha sem dado errado:** o banco vetorial é gravado **antes** do registro. Se cair no meio, o registro continua com o estado antigo e a próxima execução refaz o trabalho. Na ordem inversa, o registro diria "já atualizado" para um texto velho, para sempre ([teste](../tests/test_incremental.py#L92)).
- **Idempotente:** rodar uma vez ou dez vezes dá o mesmo resultado ([teste](../tests/test_incremental.py#L105)).
- **Autorrecuperação:** se o banco de vetores (`vectors-local.db`) for apagado, o sistema percebe que o registro lembra de vetores que não existem e reconstrói ([teste](../tests/test_incremental.py#L180)).
- **Arquivo ilegível não apaga nada:** um arquivo que não dá para ler (PDF corrompido, texto em outra codificação) é reportado e pulado; os pedaços dele que já estavam indexados ficam onde estão ([teste 1](../tests/test_incremental.py#L152), [teste 2](../tests/test_incremental.py#L206)).
- **Rastreabilidade:** o registro guarda quando cada pedaço foi indexado, de qual versão e com qual modelo.
- **Hash forte:** SHA-256. A chance de dois textos diferentes darem o mesmo hash é desprezível, menor que a de um meteoro cair no seu PC durante a indexação. (A Indexing API do LangChain usa SHA-1 por padrão, que o próprio LangChain avisa não ser resistente a colisões.)

> **Limite honesto:** aqui o hash serve para **detectar mudança**, não para proteger contra ataque. Quem consegue alterar os arquivos de `assets/data/` consegue alterar o que o RAG responde. A proteção contra conteúdo malicioso nos trechos está no prompt (trechos são dados, não ordens).

### 😌 Qualidade de vida de quem mantém
- **Pode rodar sem medo:** "indexar de novo" nunca custa caro nem estraga nada ([teste](../tests/test_incremental.py#L48)).
- **Log que explica o que aconteceu:** `1 atualizados, 17 ignorados, 0 removidos` diz exatamente o que mudou.
- **Monitor de pasta:** salvou o arquivo, está indexado. Ninguém precisa lembrar de rodar um comando ([teste](../tests/test_watcher.py#L23)).

</details>

## Por que não se troca o modelo de embedding à toa

Cada modelo de embedding cria o seu próprio **espaço vetorial**, uma espécie de mapa de significados. No mapa do Gemini, "crase" cai num lugar; no do `multilingual-e5-large`, cai em outro, e nem o tamanho bate (3072 números contra 1024). Medir a distância entre um vetor de um mapa e um vetor do outro dá um resultado sem sentido.

Por isso **a pergunta precisa ser vetorizada pelo mesmo modelo que indexou os documentos**. Se os dois forem diferentes, o sistema não dá erro: ele devolve trechos errados com toda a confiança. É uma **perda silenciosa**, o pior tipo de falha num RAG.

Como o projeto se protege:
- O modelo faz parte da impressão digital de cada pedaço: trocou o modelo, tudo é reindexado ([teste](../tests/test_incremental.py#L132)). A API `index()` do LangChain, no modo padrão, não percebe a troca ([teste](../tests/test_langchain_indexing_api.py#L56)).
- **Embedding local por padrão** (fastembed + `multilingual-e5-large`): o texto não sai da máquina na indexação, o que permite usar material com direito autoral em `assets/data/private/`. O Gemini continua disponível com `EMBED_PROVIDER=gemini`. Cada provedor tem o seu banco (`vectors.db` e `vectors-local.db`), então os dois espaços nunca se misturam ([teste](../tests/test_embeddings.py#L33)).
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
- **Como o projeto garante isso:** o limite é **por modelo**. O comando `python -m src.cli calibrate` mede a distância das 27 perguntas do material e de 13 perguntas fora do tema e grava o ponto do meio ([resultado](results/threshold-intfloat_multilingual-e5-large.json)). Um modelo sem limite medido **falha na hora**, com uma mensagem dizendo para calibrar ([teste](../tests/test_embeddings.py#L56)), e um teste reproduz o caso do bolo de cenoura ([teste](../tests/test_embeddings.py#L74)).
- **Limite honesto:** com o modelo local, a margem entre os dois grupos é estreita (0,182 contra 0,187). Mais perguntas de calibração dariam mais segurança; está nas limitações.

## De onde vem cada número

Todo número deste README pode ser reproduzido ou conferido:

| Número | O que é | Como conferir |
|---|---|---|
| **28 pedaços** | Todo o material de exemplo: 14 da lei (Arts. 1º–4º e 6º + 9 partes do Art. 5º), 5 seções do resumo, 6 parágrafos da aula, 3 páginas do PDF | `python -m src.cli index` → `sync: ... 28 ignorados` |
| **0 embeddings** ao reindexar | Nada mudou, então nada vai para a API | mesmo log acima; [teste](../tests/test_incremental.py#L48) |
| **4 requisições** numa reindexação completa (com o Gemini) | Uma por arquivo; cada requisição leva até 50 pedaços | [`llm_client.py`](../src/llm_client.py) (`embed_documents`) |
| **1 atualizado, 17 ignorados** | Edição da seção Crase com o monitor ligado, em 2026-11-27, quando o material tinha 18 pedaços | [jornada, etapa 2](journey.md) |
| **0,35** (limite do "não sei" do Gemini) | Calibrado com o Gemini: trecho relevante a 0,20–0,28; fora do tema a 0,39–0,43 | [jornada, etapa 1](journey.md) |
| **0,184** (limite do "não sei" do modelo local) | Meio do caminho entre 0,182 (pior pergunta do material) e 0,187 (melhor de fora) | `python -m src.cli calibrate` → [resultado](results/threshold-intfloat_multilingual-e5-large.json) |
| **US$ 0,96**, **0,78 s**, **3,2 s** | Custo de 1.000 perguntas, p50 e p95 da PoC | `python -m src.cli poc` → [resultado](results/poc-2026-12-04.json) |
| **13.464 e 74 caracteres** | O maior (Art. 5º inteiro) e o menor pedaço, antes da correção | [limitações, item 3](rag-limitations.md) |
| Acerto **4,53 → 4,80 → 4,73 → 4,67**; citação certa **89% → 96%**; "não sei" indevido **3 → 1 → 2** | Rodadas do eval de 30 perguntas: antes e depois de dividir o Art. 5º (Gemini), depois da troca para o embedding local, , depois de renomear "tutor" para "RAG" no prompt e depois de tirar o domínio dos prompts (acerto 4,67, fidelidade 5,0) | [`document/results/`](results) (JSON de cada rodada) e [relatório](../assets/eval-report.md) |
| **0 vulnerabilidades** | `pip-audit` nas dependências, sem nenhum ignore | CI do GitHub em todo commit |
| **4 CVEs** do Chroma | Motivo da troca pelo sqlite-vec | [decisão 0003](decisions/0003-chromadb-server-vulns.md) |
| **1.000 requisições/dia** (Groq) | Limite lido nos cabeçalhos da API nesta conta | [decisão 0004](decisions/0004-groq-for-eval.md) |
| **75% / 79%** de concordância | Notas do juiz comparadas com as de uma pessoa em 8 respostas | [`config/eval/human_scores.jsonl`](../config/eval/human_scores.jsonl) e [detalhes](other/judge-agreement.md) |
| **241 testes**, **86%** de cobertura | Rodam com LLM e embedding falsos, sem rede | `pytest` |

## A jornada, etapa por etapa

1. **RAG simples, sem framework.** Cortei a lei por artigo, não por tamanho, para a citação ser exata. O modelo padrão do Gemini já não aceitava usuários novos; virou configuração no `.env`. Calibrei o "não sei" com distâncias reais: relevante a 0,20–0,28, fora do tema a 0,39–0,43, limite em 0,35.
2. **Indexação incremental.** Hash por pedaço e registro em SQLite: reindexar sem mudanças custa 0 embeddings. O `pip-audit` achou 4 vulnerabilidades sem correção no Chroma: troquei pelo sqlite-vec, e só um arquivo de código mudou. Uma revisão de pontos fracos corrigiu 6 falhas silenciosas, entre elas trocar o modelo de embedding sem reindexar.
3. **LangChain + PDFs.** Antes de usar a integração pronta, li o código instalado: o pacote estava em descontinuação e não tinha `delete()`. Usei só o núcleo e comparei a minha indexação com a Indexing API **rodando o `index()` de verdade em testes**.
4. **LLM-as-a-Judge.** A cota grátis do Gemini (20 por dia) não cobria o eval: o juiz foi para a Groq, com um modelo de outra família. O eval achou o problema que eu tinha só suspeitado: o Art. 5º, gigante, ficava "diluído". Dividi por incisos e a citação certa subiu de **89% para 96%**. Conferi o juiz à mão: **75%** de concordância em 8 respostas.
5. **Memória.** O RAG lembra os erros e abre a sessão oferecendo revisão. A pergunta de continuação ("e qual é a pena?") falhava na busca; reescrevê-la com o histórico levou o trecho certo do 3º para o 1º lugar.
6. **Roteador + agentes.** Explicador, gerador de questões e corretor, com toda saída do LLM validada. Responder "B" a uma questão não passa pelo LLM. Uma revisão com frases difíceis achou 4 bugs de contexto ("faz outra" sem assunto, resposta com justificativa não corrigida, entre outros); com o contexto da conversa, o roteador foi a **20 de 20**.
7. **API.** Contratos Pydantic, erros com código estável e o gabarito guardado no servidor. Os testes acharam um bug de desenho: a correção não registrava o erro na memória certa quando o cliente não repetia o `user_id`.
8. **Embedding local.** Para usar material com direito autoral sem enviá-lo a uma API, o embedding passou a rodar na máquina. A troca mostrou na prática que tudo que depende do modelo precisa acompanhá-lo, inclusive o limite do "não sei"; recalibrar virou o comando `calibrate`. O custo da PoC caiu de US$ 1,20 para US$ 0,96 por 1.000 perguntas.

Os detalhes, com números de antes e depois, estão em [document/journey.md](journey.md).

## Decisões técnicas

Além das escolhas em [Por que essas escolhas](../README.md#por-que-essas-escolhas):

- **Banco vetorial atrás de uma interface pequena:** trocar o Chroma pelo sqlite-vec mexeu em um arquivo de código só (`store.py`).
- **Indexação própria em vez da Indexing API do LangChain:** comparei as duas com [testes que rodam o `index()` de verdade](../tests/test_langchain_indexing_api.py). Ver [langchain-comparison.md](other/langchain-comparison.md).
- **Roteador explícito em vez de agente autônomo:** o fluxo é sempre "uma decisão e um especialista"; um roteador é mais barato, previsível e testável do que deixar o LLM escolher ferramentas livremente.
- **Trechos recuperados são dados, não ordens:** proteção contra prompt injection ([teste](../tests/test_lc_chain.py#L71)).

## Melhoria: o LLM numa nuvem corporativa (Azure OpenAI ou AWS Bedrock)

**Onde o projeto está hoje:** o embedding roda na máquina, então o material não sai dela na indexação. Mas, a cada pergunta, os 3 trechos encontrados vão no prompt para o LLM, que hoje é o Gemini ou a Groq, em planos gratuitos de API pública. Para um portfólio, serve. Para uma empresa com dados de clientes ou da equipe, não.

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
- **"Global" barateia, mas espalha:** a implantação global do Azure pode processar em qualquer geografia. Para dado pessoal de clientes ou da equipe, preferir a regional.
- **Promessa de marketing não é contrato:** o que vale são os termos assinados. A tabela acima resume a documentação, não substitui o jurídico.

**Como seria no código:** o projeto já tem a interface `LLMClient` ([decisão 0004](decisions/0004-groq-for-eval.md) trocou o juiz de provedor sem mexer no resto). Depois de trocar, rodar de novo o eval de 30 perguntas e a PoC, porque trocar o modelo pode mudar qualidade, custo e latência.

### Pesquisa: como ligar o AWS Bedrock (não implementado; consultado em 2026-12-05)

**Achado principal:** o Bedrock tem um endpoint **compatível com o formato da OpenAI** (`/chat/completions`), em `https://bedrock-runtime.{região}.amazonaws.com/openai/v1`, com autenticação por chave no cabeçalho `Authorization: Bearer` ([fonte](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-chat-completions.html)). É o mesmo formato e o mesmo cabeçalho que o `ChatCompletionsClient` ([src/openai_compat.py](../src/openai_compat.py)) já usa para a OpenAI. Então o Bedrock provavelmente entraria como **mais uma linha** em `client_from_env`, sem `boto3` e sem assinatura SigV4, que eram o motivo de ter ficado de fora.

```text
  RAG_PROVIDER=bedrock
        │
        ▼
  ChatCompletionsClient (o mesmo da OpenAI e da Azure)
        │  POST /openai/v1/chat/completions
        │  Authorization: Bearer <chave do Bedrock>
        ▼
  bedrock-runtime.<região>.amazonaws.com  →  modelo escolhido (ex.: gpt-oss-120b)
```

**Passo a passo (o que alguém com conta AWS faria):**
1. Criar a conta AWS (exige cartão).
2. No console do Bedrock, em **API keys**, gerar uma chave. A de **curto prazo** dura até 12 h e a AWS a recomenda para produção; a de **longo prazo** a AWS recomenda só para explorar ([fonte](https://docs.aws.amazon.com/bedrock/latest/userguide/api-keys.html)).
3. Escolher o modelo e a região. Muitos modelos já vêm liberados; os de terceiros assinam sozinhos na 1ª chamada (pode levar até 15 min), e alguns modelos da Anthropic pedem um formulário de uso antes ([fonte](https://docs.aws.amazon.com/bedrock/latest/userguide/model-access.html)).
4. No código: incluir `bedrock` em `client_from_env`, com URL e modelo vindos do `.env`, e teste com transporte falso, como os de OpenAI e Azure.
5. Rodar de novo o eval e a PoC com o modelo novo.

**Custo:** cobrança por token (preço por 1 milhão de tokens de entrada e de saída, varia por modelo e região) ([fonte](https://aws.amazon.com/bedrock/pricing/)). Conta nova ganha até US$ 200 em créditos por 6 meses, e o Bedrock aparece no plano grátis; a página não diz com todas as letras que os créditos cobrem o uso do Bedrock ([fonte](https://aws.amazon.com/free/)). Conferir antes de usar.

**Vantagens em relação ao que o projeto usa hoje (Gemini e Groq grátis):**
- os dados ficam na conta da empresa, com contrato, região escolhida e retenção configurável (tabela acima);
- vários fabricantes de modelo atrás de uma conta só: trocar de modelo é trocar um nome no `.env`;
- a cobrança e as permissões entram no mesmo lugar do resto da nuvem da empresa (IAM, faturamento).

**Desvantagens:** exige conta com cartão e custa por uso; nem todo modelo está em toda região; o endpoint `bedrock-runtime` não lista modelos (`GET /models`) ([fonte](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-chat-completions.html)).

**Por que não foi implementado:** sem conta AWS, não daria para testar a chamada real. Fica registrado como próximo passo.

## A API em detalhe: segurança, limites e métricas

Resumo no [README](../README.md#api); aqui, cada garantia com o seu teste.

- **O gabarito não sai do servidor:** `/quiz` só devolve o enunciado; a resposta certa aparece em `/grade`, e cada questão é corrigida uma vez ([teste](../tests/test_api.py#L67)).
- **Entrada inválida → 422** dizendo o campo e o motivo ([teste](../tests/test_api.py#L61)).
- **Chave de API:** com `RAG_API_KEYS` no `.env`, `/ask`, `/quiz` e `/grade` exigem o cabeçalho `X-API-Key` (chave ausente ou errada → 401, com a mesma mensagem; comparação em tempo constante) ([teste](../tests/test_api.py#L182)). Sem chave configurada, o `serve` se recusa a subir fora de `127.0.0.1` ([teste](../tests/test_cli.py#L149)). `/health` fica aberto para o healthcheck.
- **HTTPS fora da máquina:** em host exposto, o `serve` também exige HTTPS, com `--ssl-certfile`/`--ssl-keyfile` ou `--behind-tls-proxy` quando um proxy faz o HTTPS. Sem isso a chave trafegaria em texto ([teste](../tests/test_cli.py#L173)).
- **Limite por chave:** 30 requisições por minuto por chave (`RAG_RATE_LIMIT`, ex.: `100/h`). Passou disso → 429 com `Retry-After`; uma chave vazada não esgota a cota do LLM dos outros clientes ([teste](../tests/test_api.py#L203)).
- **Demo pública** (`RAG_PUBLIC_DEMO=1`, [decisão 0008](decisions/0008-public-demo.md)): aberta sem chave, com 5 perguntas/min por IP ([teste](../tests/test_api.py#L288)), IP lido do último item do `X-Forwarded-For`, que é o que o proxy acrescenta ([teste](../tests/test_api.py#L297)), teto de 200 perguntas/dia no total, depois 503 `demo_paused` até 00:00 UTC ([teste](../tests/test_api.py#L308)), e memória desligada para visitantes ([teste](../tests/test_api.py#L320)). Passo a passo: [deploy/huggingface/publish.md](../deploy/huggingface/publish.md).
- **Métricas (`GET /metrics`):** por endpoint, quantas requisições, quais status, latência p50/p95/máx das últimas 1.000 e, no `/ask`, a taxa de "não encontrei" ([teste](../tests/test_metrics.py#L25)). O erro 500 também conta ([teste](../tests/test_metrics.py#L50)); URL desconhecida não, senão robô varrendo caminhos faria a memória crescer ([teste](../tests/test_metrics.py#L43)). Cada requisição vira uma linha de log com rota, status e tempo.
- **Prometheus (`GET /metrics/prometheus`):** contadores e histograma cumulativos no formato que o Prometheus coleta, sem biblioteca nova ([teste](../tests/test_metrics.py#L65)). O [Prometheus](https://prometheus.io/docs/introduction/overview/) é uma ferramenta gratuita de monitoramento: lê esse endpoint de tempos em tempos e guarda os números ao longo do tempo, para responder "a API ficou lenta ontem às 15h?", montar gráficos (no Grafana, por exemplo) e criar alertas. Ele não faz parte do projeto; a API só deixa os dados prontos.
- **Falha do LLM não derruba a API:** saída inválida → 502 `llm_invalid_output`; cota esgotada → 503 `llm_quota_exceeded`; erro inesperado → 500, com o traceback no log ([teste](../tests/test_api.py#L113)).

## Docker: o mesmo ambiente no PC, no CI e no servidor

**O problema que o Docker resolve:** o projeto roda no meu Windows com Python 3.13, mas o servidor costuma ser Linux, com outra versão do Python e outras bibliotecas do sistema. O `sqlite-vec` e o `fastembed` usam código nativo (compilado para cada sistema), então "funciona na minha máquina" não garante que funcione no servidor.

**O que é um container:** uma caixa com tudo que o programa precisa (sistema, Python, bibliotecas e código), descrita num arquivo, o [`Dockerfile`](../Dockerfile). Quem tem Docker roda a mesma caixa, em qualquer máquina.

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
- **Prova no CI:** a cada commit, o GitHub constrói a imagem num Linux limpo e confere que as dependências carregam ([`ci.yml`](../.github/workflows/ci.yml), job `docker`). Se uma atualização quebrar no Linux, o erro aparece antes de chegar ao servidor.
- **Implantação repetível:** subir uma versão nova é trocar a imagem; voltar atrás é usar a imagem anterior.

**Como a imagem foi pensada:**

| Escolha | Por quê | Prova |
|---|---|---|
| Sem `.env` e sem `assets/data/private/` na imagem | Imagem pode ser compartilhada; segredo e material com direito autoral não | [`.dockerignore`](../.dockerignore) e [teste](../tests/test_docker.py#L13) |
| Usuário sem privilégio (`rag`), não root | Se alguém explorar a API, não manda no container | [teste](../tests/test_docker.py#L19) e CI (`whoami`) |
| Modelo de embedding (2,2 GB) num volume, fora da imagem | A imagem fica pequena e o modelo baixa uma vez só | `FASTEMBED_CACHE_PATH=/cache` no [`Dockerfile`](../Dockerfile) |
| Dependências instaladas antes do código | Mudar o código não reinstala tudo (cache de camadas): build mais rápido | ordem dos `COPY` no [`Dockerfile`](../Dockerfile) |
| API em `0.0.0.0` só dentro do container; `-p 127.0.0.1:8000:8000` fora | Defesa em camadas: além da chave de API (`RAG_API_KEYS`, exigida para subir em `0.0.0.0`), o acesso fica só nesta máquina; para a rede, um proxy HTTPS na frente (o container sobe com `--behind-tls-proxy`) | [teste](../tests/test_cli.py#L149) da recusa sem chave |

```powershell
docker build -t rag-api .
docker run --env-file .env -p 127.0.0.1:8000:8000 -v rag-model:/cache rag-api
```

Antes, coloque `RAG_API_KEYS` no `.env` (o container sobe em `0.0.0.0` e recusa subir sem chave). Na primeira vez, o container baixa o modelo para o volume `rag-model`, indexa `assets/data/` e sobe a API em `http://127.0.0.1:8000/docs`.

