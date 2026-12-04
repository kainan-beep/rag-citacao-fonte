# 0003 — Trocar o Chroma pelo sqlite-vec para eliminar vulnerabilidades

- **Data:** 2026-11-27
- **Status:** aceita e aplicada

## Contexto
O `pip-audit` apontou 4 vulnerabilidades no `chromadb 1.5.9` (PYSEC-2026-311, -3813, -3814,
-3815), **sem versão corrigida**. Elas afetam o Chroma como servidor HTTP (injeção de código
via `trust_remote_code` e falhas de autorização entre tenants). O CI ficou vermelho desde a
etapa 1 por causa disso.

## Decisão
Trocar o banco vetorial por **sqlite-vec** (extensão do SQLite, embutida, sem servidor).
- A troca ficou restrita a `src/retrieval/store.py`: a interface (`upsert`, `search`,
  `delete`, `count`) não mudou, então nenhum outro módulo precisou ser alterado.
- Distância de cosseno, igual ao Chroma: o limite de "não sei" (0,35) continuou valendo.
- Resultado: `pip-audit` sem vulnerabilidades, **sem nenhum `--ignore-vuln`**.

## Alternativas consideradas
| Opção | Por que não |
|---|---|
| Ignorar os 4 IDs (o risco não se aplica ao modo embutido) | O aluno pediu para eliminar, não para conviver; ignore exige revisão eterna |
| Voltar o chromadb para < 0.4.17 (fora das versões afetadas) | Versão de 2023, sem suporte, provavelmente com outros problemas |
| LanceDB / FAISS (também sem vulnerabilidades no pip-audit) | Funcionariam; sqlite-vec é menor, tem menos dependências e usa o SQLite que o projeto já usa no registro |

## Consequências
- Menos dependências instaladas (o chromadb trazia dezenas): menor superfície de ataque.
- A extensão precisa de `enable_load_extension`, disponível no Python oficial.
- A Etapa 3 (LangChain) vai usar a integração SQLiteVec no lugar da do Chroma.
- **Lição:** isolar o banco atrás de uma interface pequena transformou uma troca de
  tecnologia em mudança de um arquivo só.
