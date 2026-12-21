param([switch]$Autorizar2024)
$ErrorActionPreference = "Stop"
if ((git branch --show-current) -ne "fase3/10-otimizacao-avaliacao") { throw "Branch incorreta." }
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python -PathType Leaf)) { throw "Ambiente .venv ausente." }
if ($Autorizar2024) {
    & $python -m src.modeling.evaluate_holdout --autorizar-2024 AUTORIZO_AVALIACAO_RETROSPECTIVA_2024
} else {
    & $python -m unittest discover -s tests -p "test_ml_holdout.py" -v
    if ($LASTEXITCODE -ne 0) { throw "Testes reprovados." }
    & $python -m src.modeling.evaluate_holdout
}
if ($LASTEXITCODE -ne 0) { throw "Etapa 10.3 reprovada. Nao repita avaliacao real automaticamente." }
git status -sb
