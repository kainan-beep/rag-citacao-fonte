# 0002 — Escopo: material de estudo multi-matéria, não só lei

- **Data:** 2026-11-27
- **Status:** aceita (substitui o escopo "só legislação" do plano original)

## Contexto
O plano original respondia só sobre legislação, citando o artigo. Era fácil de avaliar e
livre de direito autoral, mas nichado: a empresa-alvo trabalha com um acervo grande de PDFs
e transcrições de aula de **todas** as matérias de concurso.

## Decisão
O RAG responde sobre o **material de estudo do aluno**, de qualquer matéria, sempre
citando a fonte (arquivo + artigo/seção/página).
- Um chunker por tipo de documento (lei: por artigo; resumo: por título; PDF: por página).
- Metadados genéricos: `source`, `subject`, `doc_type`, `reference`, `version_date`, `content_hash`.
- Dados de demonstração só livres: lei, textos sintéticos escritos para o projeto, licença aberta com atribuição.
  Material com direito autoral fica em `assets/data/private/`, fora do Git.

## Alternativas
- **Só lei:** avaliação mais objetiva, mas pouco abrangente.
- **Qualquer matéria sem estrutura (chunk por tamanho fixo):** mais simples, mas perde a
  citação precisa, que é o diferencial do projeto.

## Consequências
- A etapa 1 já começa com dois chunkers (lei e resumo).
- O eval passa a ter notas por matéria, o que mostra onde o RAG vai pior.
- A avaliação de "citação correta" fica menos objetiva fora da lei. Mitigação: o gabarito
  traz a `reference` esperada (artigo ou título da seção).
