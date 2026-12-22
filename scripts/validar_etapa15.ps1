$ErrorActionPreference = "Stop"
if ((git branch --show-current) -ne "fase3/15-visualizacoes") { throw "Branch incorreta." }
$arquivos = @(
    "docs/visualizacoes_integradas_fase3.md",
    "docs/progresso_visualizacoes_fase3.md",
    "docs/testes_sinteticos_visualizacoes.txt",
    "docs/validacao_etapa15.md",
    "scripts/configurar_ci_etapa15.py",
    "scripts/validar_etapa15.ps1",
    "src/visualization/build_educational_dashboard.py",
    "tests/test_ml_visualization.py"
)
foreach ($arquivo in $arquivos) {
    if (-not (Test-Path $arquivo -PathType Leaf)) { throw "Arquivo ausente: $arquivo" }
}
$python = ".\.venv\Scripts\python.exe"
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependencias inconsistentes." }
& $python -m src.visualization.build_educational_dashboard
if ($LASTEXITCODE -ne 0) { throw "Etapa 15 reprovada. Preserve artefatos; nao reexecute avaliacao temporal." }
git diff --check
if ($LASTEXITCODE -ne 0) { throw "Diff invalido." }
git status -sb
