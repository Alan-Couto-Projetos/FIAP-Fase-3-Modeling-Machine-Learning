$ErrorActionPreference = "Stop"
if ((git branch --show-current) -ne "fase3/12-risco-educacional") { throw "Branch incorreta." }
$arquivos = @(
    "docs/risco_educacional_fase3.md",
    "docs/progresso_risco_fase3.md",
    "docs/testes_sinteticos_risco.txt",
    "docs/validacao_etapa12.md",
    "scripts/configurar_ci_etapa12.py",
    "scripts/validar_etapa12.ps1",
    "src/modeling/build_educational_risk.py",
    "tests/test_ml_educational_risk.py"
)
foreach ($arquivo in $arquivos) {
    if (-not (Test-Path $arquivo -PathType Leaf)) { throw "Arquivo ausente: $arquivo" }
    Write-Output "OK: $arquivo"
}
$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python -PathType Leaf)) { throw "Ambiente .venv ausente." }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependencias inconsistentes." }
& $python -m src.modeling.build_educational_risk
if ($LASTEXITCODE -ne 0) { throw "Etapa 12 reprovada. Preserve log e artefatos; nao reexecute avaliacao temporal." }
git diff --check
if ($LASTEXITCODE -ne 0) { throw "Diff invalido." }
git status -sb
