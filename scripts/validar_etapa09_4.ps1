$ErrorActionPreference = "Stop"
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python -PathType Leaf)) { throw "Ambiente .venv ausente." }
if ((git branch --show-current) -ne "fase3/09-modelagem-supervisionada") { throw "Branch incorreta." }
git merge-base --is-ancestor 7a3fc7d HEAD
if ($LASTEXITCODE -ne 0) { throw "Etapa 08 nao integrada." }
& $python -m unittest discover -s tests -p "test_ml_random_forest.py" -v
if ($LASTEXITCODE -ne 0) { throw "Testes da floresta reprovados." }
& $python -m src.modeling.train_random_forest --run-id 60d74b02185e45d792e958871d670158
if ($LASTEXITCODE -ne 0) { throw "Random Forest reprovada." }
git diff --check
if ($LASTEXITCODE -ne 0) { throw "Diff invalido." }
git status -sb
Write-Output "ETAPA 09.4: VALIDACAO LOCAL APROVADA | HOLDOUT 2024 BLOQUEADO"
