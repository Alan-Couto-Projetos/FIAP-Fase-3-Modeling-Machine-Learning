$ErrorActionPreference = "Stop"
if ((git branch --show-current) -ne "fase3/10-otimizacao-avaliacao") { throw "Branch incorreta." }
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python -PathType Leaf)) { throw "Ambiente .venv ausente." }
& $python -m unittest discover -s tests -p "test_ml_holdout*.py" -v
if ($LASTEXITCODE -ne 0) { throw "Testes reprovados." }
& $python -m src.modeling.recover_holdout --autorizar-recuperacao AUTORIZO_RECUPERACAO_RETROSPECTIVA_2024
if ($LASTEXITCODE -ne 0) { throw "Recuperacao reprovada. Preserve todas as tentativas e nao repita automaticamente." }
git status -sb
