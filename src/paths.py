"""Caminhos do projeto, num lugar só (estrutura de pastas no padrão do template da FIAP).

assets/data/       material indexado (assets/data/private/ fica fora do Git)
config/prompts/    prompts versionados
config/eval/       perguntas com gabarito, casos do roteador, notas humanas
document/results/  resultado de cada rodada (eval, PoC, calibração, roteador)
assets/            relatório do eval e imagens
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = ROOT / "config" / "prompts"

# relativos à pasta de trabalho: os testes rodam numa cópia temporária do projeto
DATA_DIR = Path("assets/data")
EVAL_DIR = Path("config/eval")
RESULTS_DIR = Path("document/results")
REPORT_PATH = Path("assets/eval-report.md")
