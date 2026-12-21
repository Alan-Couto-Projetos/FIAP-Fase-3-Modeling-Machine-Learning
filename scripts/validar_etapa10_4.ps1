$ErrorActionPreference = "Stop"
if ((git branch --show-current) -ne "fase3/10-otimizacao-avaliacao") { throw "Branch incorreta." }
git merge-base --is-ancestor 73d2946 HEAD
if ($LASTEXITCODE -ne 0) { throw "Etapa 09 nao integrada." }
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python -PathType Leaf)) { throw "Ambiente .venv ausente." }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependencias inconsistentes." }
& $python -m src.modeling.audit_temporal
if ($LASTEXITCODE -ne 0) { throw "Auditoria reprovada. Nao repita inferencia real." }
git diff --check
if ($LASTEXITCODE -ne 0) { throw "Diff invalido." }
git status -sb
Write-Output "ETAPA 10.4: VALIDACAO LOCAL APROVADA | CI E MERGE PENDENTES"
