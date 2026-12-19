$ErrorActionPreference = "Stop"

function Conferir([string]$Mensagem) {
    if ($LASTEXITCODE -ne 0) { throw $Mensagem }
}

if ((git branch --show-current) -ne "fase3/07-preparacao-ml") {
    throw "Branch incorreta."
}
git merge-base --is-ancestor 5b60c4b HEAD
Conferir "Etapa 06 nao integrada."

$runId = "60d74b02185e45d792e958871d670158"
foreach ($path in @("reports/analytics/preparacao_ml/matriz_elegibilidade_verificacao.json",
                    "reports/analytics/preparacao_ml/engenharia_2023_verificacao.json")) {
    git check-ignore -q -- $path
    Conferir "Relatorio nao protegido pelo Git: $path"
}

python -m py_compile src/preprocessing/audit_feature_policy.py src/preprocessing/engineer_features.py tests/test_feature_policy.py tests/test_feature_engineering.py
Conferir "Sintaxe reprovada."
python -m unittest discover -s tests -p "test_feature*.py"
Conferir "Testes reprovados."

$saida = @(python -m src.preprocessing.audit_feature_policy --run-id $runId)
Conferir "Politica temporal reprovada."
$saida | Write-Output
$linha = @($saida | Where-Object { $_ -like "RELATORIO: *" })
if ($linha.Count -ne 1) { throw "Relatorio de politica nao identificado." }
$matriz = $linha[0].Substring("RELATORIO: ".Length)
if (-not (Test-Path $matriz -PathType Leaf)) { throw "Matriz ausente." }

python -m src.preprocessing.engineer_features --run-id $runId --policy-report "$matriz"
Conferir "Engenharia de atributos reprovada."
git status -sb
Conferir "Falha no git status."
Write-Output "ETAPAS 07.2 E 07.3: VALIDACAO LOCAL APROVADA"
