# Reprodutibilidade e reprodução segura

## Ambiente e estrutura

Python 3.11, ambiente local isolado .venv e dependências fixadas pelos
requirements históricos e requirements-ml.txt (scikit-learn 1.8.0,
SciPy 1.17.1, joblib 1.6.0, threadpoolctl 3.8.0 e cloudpickle 3.1.3).
Dockerfile histórico e Dockerfile.ml separam os ambientes de CI.
Os módulos analíticos estão em src/analysis, src/preprocessing, src/modeling,
src/visualization e src/validation; os testes em tests; procedimentos em scripts
e docs. A avaliação temporal encontra-se em src/modeling, não em um diretório
src/evaluation dedicado. Scripts substituem notebooks para reprodução controlada.
Resultados HTML/CSV/JSON locais ficam sob reports/ ignorado pelo Git.

## Sequência de validação sem reprocessamento

Na raiz do projeto com os artefatos locais originais, depois de sincronizar
main e criar a branch da Etapa 17:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa17.ps1"
```

O auditor usa recibos 16, 11 e avaliação temporal, síntese e log originais
fixados por SHA256. Confere os 29 hashes históricos (leitura de bytes somente),
o README, documentos, links, inventário, CI e novos testes. Não abre Parquet
ML de 2023/2024, não carrega o binário do modelo nem consulta BigQuery.

O teste documental isolado pode ser executado sem dados reais:

```powershell
& ".\.venv\Scripts\python.exe" -m unittest discover -s tests -p "test_project_documentation.py" -v
```

Alternativa Docker, a partir da raiz, se for necessário reproduzir o ambiente
do CI (a construção pode exigir acesso à rede para dependências):
```powershell
docker build -t pipeline-testes:ci .
docker build -f Dockerfile.ml -t pipeline-testes-ml:ci .
docker run --rm --network none --entrypoint python pipeline-testes-ml:ci -m unittest discover -s tests -p test_project_documentation.py -v
```

## Artefatos originais necessários

- Snapshot 60d74b02185e45d792e958871d670158 e inventário de hashes operacionais
  da Fase 2, na máquina de origem.
- reports/analytics/eda e reports/analytics/preparacao_ml: evidências da EDA,
  política, contrato, divisões e gate de autorização.
- reports/analytics/modelagem: baseline, modelos, otimização, congelamento
  (inclui modelo.joblib), recibos de avaliação temporal e recuperações, risco,
  clusters, cenários, dashboard e auditoria.
- Para a validação documental: pasta
  validacao_integrada_fase3_f9737e65caf440a999276e6828aaae3b com manifesto,
  sintese_validada.json e regressao.txt; manifestos originais de
  interpretabilidade e avaliação temporal, e os 29 históricos.

Abra o index.html da pasta visualizacoes_integradas_eb64d75501fa4bc696afb34ba5a139a9
para inspecionar o dashboard já produzido. Não é necessário gerar novamente.

## Reprodução integral versus auditoria

O repositório contém scripts da cadeia histórica, porém uma reprodução integral
em máquina limpa depende de dados e credenciais autorizadas, snapshots exatos,
recibos, ambiente e capacidade de processamento. Ingestões, autorização
retrospectiva e abertura de holdout têm controles específicos; não são comandos
de execução indiscriminada. Não repetir os scripts de inferência 2024, não
apagar recibos de tentativas e não alterar os artefatos. Se os originais forem
perdidos, reportar falta de evidência e restaurar apenas cópias autenticadas.
Um novo snapshot constitui outro experimento, não reprodução exata do original.
