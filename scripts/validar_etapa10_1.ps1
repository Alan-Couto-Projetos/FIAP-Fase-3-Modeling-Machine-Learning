$ErrorActionPreference = 'Stop'
$python = '.\.venv\Scripts\python.exe'
if ((git branch --show-current) -ne 'fase3/10-otimizacao-avaliacao') { throw 'Branch incorreta.' }
& $python -m unittest discover -s tests -p test_ml_optimization.py -v
if ($LASTEXITCODE -ne 0) { throw 'Testes reprovados.' }
& $python -m src.modeling.optimize_forest
if ($LASTEXITCODE -ne 0) { throw 'Otimizacao reprovada.' }
git diff --check
if ($LASTEXITCODE -ne 0) { throw 'Diff invalido.' }
git status -sb
