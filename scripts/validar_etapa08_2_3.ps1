$ErrorActionPreference = 'Stop'
if ((git branch --show-current) -ne 'fase3/08-preprocessamento-ml') { throw 'Branch incorreta' }
git check-ignore -q -- reports/analytics/preparacao_ml/preprocessamento_2023_verificacao.json
if ($LASTEXITCODE -ne 0) { throw 'Relatorios nao ignorados' }
python -c "import sklearn, pyarrow; print('scikit-learn:', sklearn.__version__)"
if ($LASTEXITCODE -ne 0) { throw 'Dependencias ausentes: consulte docs/pipeline_preprocessamento_ml.md' }
python -m unittest discover -s tests -p test_experimental_features.py -v
if ($LASTEXITCODE -ne 0) { throw 'Testes 08.2 falharam' }
python -m unittest discover -s tests -p test_ml_preprocessing_pipeline.py -v
if ($LASTEXITCODE -ne 0) { throw 'Testes 08.3 falharam' }
python -m src.preprocessing.ml_preprocessing_pipeline
if ($LASTEXITCODE -ne 0) { throw 'Auditoria real falhou' }
