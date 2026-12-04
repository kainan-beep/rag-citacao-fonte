"""Roda o conjunto de avaliação: pergunta ao tutor, chama o juiz e resume os resultados.

Duas réguas, de propósito:
- notas do juiz (LLM): fidelidade, acerto e citação, de 1 a 5;
- métrica objetiva, sem LLM: a referência esperada está entre as citações? E, nas
  perguntas fora do material, o tutor disse "não sei"?
Se as duas discordarem muito, desconfie do juiz.
"""

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from src.eval.judge import JudgeScore
from src.lc.chain import NOT_FOUND, TutorAnswer

CRITERIA = ("fidelity", "correctness", "citation")


@dataclass
class EvalRow:
    id: int
    subject: str
    question: str
    expected_reference: str | None
    answer: str
    citations: list[str]
    citation_hit: bool | None  # None para perguntas sem referência esperada
    said_not_found: bool
    score: dict  # notas do juiz


def load_questions(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def evaluate(
    items: list[dict],
    answer_fn: Callable[[str], TutorAnswer],
    judge_fn: Callable[[dict, str, str], JudgeScore],
    pause: float = 0.0,
    on_progress: Callable[[int, int], None] | None = None,
    checkpoint: Path | None = None,
) -> list[EvalRow]:
    """Avalia as perguntas. Com `checkpoint`, cada resultado é gravado assim que fica
    pronto, e uma nova execução pula o que já foi feito: uma queda na pergunta 25 não
    joga fora as 24 anteriores (nem a cota de API gasta com elas)."""
    done = load_checkpoint(checkpoint) if checkpoint else {}
    rows = []
    for n, item in enumerate(items, start=1):
        if item["id"] in done:
            rows.append(done[item["id"]])
            continue
        result = answer_fn(item["question"])
        score = judge_fn(item, result.answer, result.context)
        refs = [c["reference"] for c in result.citations]
        expected = item["expected_reference"]
        rows.append(
            EvalRow(
                id=item["id"],
                subject=item["subject"],
                question=item["question"],
                expected_reference=expected,
                answer=result.answer,
                citations=refs,
                citation_hit=(expected in refs) if expected else None,
                said_not_found=NOT_FOUND in result.answer,
                score=score.model_dump(),
            )
        )
        if checkpoint:
            with checkpoint.open("a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(rows[-1]), ensure_ascii=False) + "\n")
        if on_progress:
            on_progress(n, len(items))
        if pause:
            time.sleep(pause)  # cota grátis tem limite de requisições por minuto
    return rows


def load_checkpoint(path: Path) -> dict[int, EvalRow]:
    if not path.exists():
        return {}
    rows = [EvalRow(**json.loads(line)) for line in path.read_text("utf-8").splitlines() if line]
    return {r.id: r for r in rows}


def _avg(values: list[float]) -> float:
    return round(sum(values) / len(values), 2) if values else 0.0


def summarize(rows: list[EvalRow]) -> dict:
    with_ref = [r for r in rows if r.expected_reference]
    off_topic = [r for r in rows if not r.expected_reference]
    subjects = sorted({r.subject for r in rows})
    worst = sorted(rows, key=lambda r: (sum(r.score[c] for c in CRITERIA), r.id))[:5]
    return {
        "questions": len(rows),
        "judge_avg": {c: _avg([r.score[c] for r in rows]) for c in CRITERIA},
        "judge_avg_by_subject": {
            s: {c: _avg([r.score[c] for r in rows if r.subject == s]) for c in CRITERIA}
            for s in subjects
        },
        "citation_hit_rate": _avg([1.0 if r.citation_hit else 0.0 for r in with_ref]),
        "not_found_accuracy": _avg([1.0 if r.said_not_found else 0.0 for r in off_topic]),
        "false_not_found": sum(1 for r in with_ref if r.said_not_found),
        "worst_ids": [r.id for r in worst],
    }


def file_fingerprint(*paths: Path) -> str:
    """Hash curto dos prompts: identifica com qual versão do prompt o eval rodou."""
    h = hashlib.sha256()
    for p in paths:
        h.update(p.read_bytes())
    return h.hexdigest()[:8]


def render_markdown(summary: dict, rows: list[EvalRow], meta: dict) -> str:
    by_id = {r.id: r for r in rows}
    lines = [
        "# Relatório de avaliação",
        "",
        f"- Data: {meta['date']} · modelo: `{meta['chat_model']}` · juiz: `{meta['judge_model']}`"
        f" · embedding: `{meta.get('embed_model', 'gemini-embedding-001')}`",
        f"- Versão dos prompts (hash): `{meta['prompts_hash']}` · "
        f"perguntas: {summary['questions']}",
        "",
        "## Notas do juiz (1 a 5)",
        "",
        "| Matéria | Fidelidade | Acerto | Citação |",
        "|---|---|---|---|",
    ]
    avg = summary["judge_avg"]
    lines.append(
        f"| **Geral** | **{avg['fidelity']}** | **{avg['correctness']}** | **{avg['citation']}** |"
    )
    for subject, s in summary["judge_avg_by_subject"].items():
        lines.append(f"| {subject} | {s['fidelity']} | {s['correctness']} | {s['citation']} |")
    lines += [
        "",
        "## Métricas objetivas (sem LLM)",
        "",
        f"- Referência esperada entre as citações: **{summary['citation_hit_rate']:.0%}**",
        f'- Perguntas fora do material respondidas com "não sei": '
        f"**{summary['not_found_accuracy']:.0%}**",
        f'- "Não sei" indevido (a resposta estava no material): **{summary["false_not_found"]}**',
        "",
        "## 5 piores respostas",
        "",
    ]
    for i in summary["worst_ids"]:
        r = by_id[i]
        s = r.score
        lines += [
            f"### #{r.id} — {r.question}",
            f"- Notas: fidelidade {s['fidelity']}, acerto {s['correctness']}, "
            f"citação {s['citation']}",
            f"- Esperado: `{r.expected_reference}` · citado: {r.citations or 'nada'}",
            f"- Juiz: {s['justification']}",
            f"- Resposta: {r.answer.strip()[:400]}",
            "",
        ]
    return "\n".join(lines)


def save(rows: list[EvalRow], summary: dict, meta: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"eval-{meta['date'].replace(':', '').replace(' ', '-')}.json"
    data = {"meta": meta, "summary": summary, "rows": [asdict(r) for r in rows]}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
