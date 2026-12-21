$ErrorActionPreference = "Stop"
if ((git branch --show-current) -ne "fase3/10-otimizacao-avaliacao") { throw "Branch incorreta." }
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python -PathType Leaf)) { throw "Ambiente .venv ausente." }
& $python -m unittest discover -s tests -p "test_ml_holdout*.py" -v
if ($LASTEXITCODE -ne 0) { throw "Testes reprovados." }
& $python -m src.modeling.recover_holdout_final --autorizar-recuperacao AUTORIZO_RECUPERACAO_CONSOLIDADA_2024
if ($LASTEXITCODE -ne 0) { throw "Recuperacao reprovada. Preserve todas as tentativas; nao repita." }
git status -sb
