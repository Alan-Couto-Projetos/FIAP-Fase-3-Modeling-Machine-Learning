$ErrorActionPreference = "Stop"
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python -PathType Leaf)) { throw "Ambiente .venv ausente." }
if ((git branch --show-current) -ne "fase3/08-preprocessamento-ml") { throw "Branch incorreta." }
git merge-base --is-ancestor 92a7641 HEAD
if ($LASTEXITCODE -ne 0) { throw "Etapa 07 nao integrada." }
& $python "scripts/configurar_ci_etapa08.py"
if ($LASTEXITCODE -ne 0) { throw "CI nao configurado." }
& $python -m src.preprocessing.audit_ml_readiness --run-id 60d74b02185e45d792e958871d670158
if ($LASTEXITCODE -ne 0) { throw "Auditoria Etapa 08 reprovada." }
git diff --check
if ($LASTEXITCODE -ne 0) { throw "Diff invalido." }
git status -sb
Write-Output "ETAPAS 08.4 E 08.5: VALIDACAO LOCAL APROVADA; TREINO BLOQUEADO ATE CI E MERGE"
