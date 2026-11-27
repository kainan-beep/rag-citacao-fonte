# Tutor de Concursos com RAG

> Tutor de concursos com IA que responde citando a lei, e se atualiza sozinho quando a lei muda.

🚧 **Em construção** — acompanhe a jornada em [docs/journey.md](docs/journey.md) e o plano em [docs/plan.md](docs/plan.md).

## O problema
Quem estuda para concurso perde tempo procurando artigos, e as leis mudam. Um chatbot comum inventa a resposta.

## A solução
- RAG com citação obrigatória do artigo.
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
