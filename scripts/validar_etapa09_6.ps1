$ErrorActionPreference = "Stop"
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python -PathType Leaf)) { throw "Ambiente .venv ausente." }
if ((git branch --show-current) -ne "fase3/09-modelagem-supervisionada") { throw "Branch incorreta." }
git merge-base --is-ancestor 7a3fc7d HEAD
if ($LASTEXITCODE -ne 0) { throw "Etapa 08 nao integrada." }
& $python -m scripts.configurar_ci_etapa09
if ($LASTEXITCODE -ne 0) { throw "CI nao configurado." }
git diff --check
if ($LASTEXITCODE -ne 0) { throw "Diff invalido." }
& $python -m src.modeling.audit_modeling --run-id 60d74b02185e45d792e958871d670158
if ($LASTEXITCODE -ne 0) { throw "Auditoria reprovada." }
git status -sb
Write-Output "ETAPA 09.6: VALIDACAO LOCAL APROVADA | CI REMOTO E MERGE PENDENTES | 2024 BLOQUEADO"
