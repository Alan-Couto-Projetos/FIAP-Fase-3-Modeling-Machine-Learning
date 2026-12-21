$ErrorActionPreference = 'Stop'
if ((git branch --show-current) -ne 'fase3/10-otimizacao-avaliacao') { throw 'Branch incorreta.' }
& '.\.venv\Scripts\python.exe' -m unittest discover -s tests -p test_ml_freeze.py -v
if ($LASTEXITCODE -ne 0) { throw 'Testes reprovados.' }
& '.\.venv\Scripts\python.exe' -m src.modeling.freeze_forest
if ($LASTEXITCODE -ne 0) { throw 'Congelamento reprovado.' }
git status -sb
