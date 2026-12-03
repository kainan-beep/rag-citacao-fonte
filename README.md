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

```mermaid
flowchart LR
    subgraph P["① PREPARAR — quando o material muda"]
        direction LR
        P1["📄 Material<br/>lei, resumo, aula, PDF"] --> P2["✂️ Corta em pedaços<br/>por artigo ou seção"] --> P3["🔢 Transforma em vetor<br/>só o que mudou"] --> DB[("🗄️ Banco<br/>vetorial")]
    end
    subgraph R["② RESPONDER — quando o aluno pergunta"]
        direction LR
        R1["❓ Pergunta"] --> R2["🔎 Busca os 3 pedaços<br/>mais parecidos"] --> R3["🤖 Gemini responde<br/>só com esses pedaços"] --> R4["✅ Resposta<br/>+ citação"]
    end
    DB -. "consulta" .-> R2
```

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
