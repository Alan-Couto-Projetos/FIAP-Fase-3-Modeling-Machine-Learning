$ErrorActionPreference = "Stop"
if ((git branch --show-current) -ne "fase3/11-interpretabilidade") { throw "Branch incorreta." }
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python -PathType Leaf)) { throw "Ambiente .venv ausente." }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependencias inconsistentes." }
& $python -m src.modeling.interpret_forest
if ($LASTEXITCODE -ne 0) { throw "Etapa 11 reprovada. Preserve o log, nao reexecute a avaliacao temporal." }
git diff --check
if ($LASTEXITCODE -ne 0) { throw "Diff invalido." }
git status -sb
