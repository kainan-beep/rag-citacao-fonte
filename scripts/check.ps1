# Portão de qualidade: mesma ordem do CI. Para no primeiro erro.
$ErrorActionPreference = "Stop"
$steps = @(
  "ruff check .",
  "ruff format --check .",
  "pip-audit -r requirements.txt",
  "bandit -r src -q",
  "pytest"
)
foreach ($s in $steps) {
  Write-Host "==> $s" -ForegroundColor Cyan
  Invoke-Expression $s
  if ($LASTEXITCODE -ne 0) { Write-Host "FALHOU: $s" -ForegroundColor Red; exit 1 }
}
Write-Host "Tudo verde." -ForegroundColor Green
