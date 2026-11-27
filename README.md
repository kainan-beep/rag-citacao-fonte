# Tutor de Estudos com RAG

> Tutor com IA para quem estuda para concurso: responde sobre o seu material de estudo, de qualquer matéria, sempre citando a fonte, e se atualiza sozinho quando o material muda.

🚧 **Em construção** — acompanhe a jornada em [docs/journey.md](docs/journey.md) e o plano em [docs/plan.md](docs/plan.md).

## O problema
Quem estuda para concurso acumula PDFs, leis, resumos e aulas de várias matérias, e perde tempo procurando onde está cada coisa. O material muda (leis são alteradas, resumos são reescritos). Um chatbot comum inventa a resposta e não diz de onde tirou.

## A solução
- RAG sobre o material do aluno, com citação obrigatória da fonte (artigo, seção ou página).
- Indexação incremental com hash: só reprocessa o que mudou.
- Agentes especialistas: explicador, gerador de questões e corretor.

## Como rodar (dev)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pre-commit install
pytest
```

## Transparência
Desenvolvido com auxílio de LLM, com outputs testados.

---

*English version will be added in stage 7.*
