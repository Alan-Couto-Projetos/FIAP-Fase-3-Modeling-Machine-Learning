$ErrorActionPreference = "Stop"
if ((git branch --show-current) -ne "fase3/13-agrupamento-territorial") { throw "Branch incorreta." }
$arquivos = @(
    "docs/agrupamento_territorial_fase3.md",
    "docs/progresso_agrupamento_fase3.md",
    "docs/testes_sinteticos_agrupamento.txt",
    "docs/validacao_etapa13.md",
    "scripts/configurar_ci_etapa13.py",
    "scripts/validar_etapa13.ps1",
    "src/modeling/build_territorial_clusters.py",
    "tests/test_ml_territorial_clusters.py"
)
foreach ($arquivo in $arquivos) {
    if (-not (Test-Path $arquivo -PathType Leaf)) { throw "Arquivo ausente: $arquivo" }
}
$python = ".\.venv\Scripts\python.exe"
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependencias inconsistentes." }
& $python -m src.modeling.build_territorial_clusters
if ($LASTEXITCODE -ne 0) { throw "Etapa 13 reprovada. Preserve artefatos; nao reexecute avaliacao temporal." }
git diff --check
if ($LASTEXITCODE -ne 0) { throw "Diff invalido." }
git status -sb
