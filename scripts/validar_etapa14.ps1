$ErrorActionPreference = "Stop"
if ((git branch --show-current) -ne "fase3/14-cenarios-metas") { throw "Branch incorreta." }
$arquivos = @(
    "docs/cenarios_metas_fase3.md",
    "docs/progresso_metas_fase3.md",
    "docs/testes_sinteticos_metas.txt",
    "docs/validacao_etapa14.md",
    "scripts/configurar_ci_etapa14.py",
    "scripts/validar_etapa14.ps1",
    "src/modeling/build_goal_scenarios.py",
    "tests/test_ml_goal_scenarios.py"
)
foreach ($arquivo in $arquivos) {
    if (-not (Test-Path $arquivo -PathType Leaf)) { throw "Arquivo ausente: $arquivo" }
}
$python = ".\.venv\Scripts\python.exe"
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependencias inconsistentes." }
& $python -m src.modeling.build_goal_scenarios
if ($LASTEXITCODE -ne 0) { throw "Etapa 14 reprovada. Preserve artefatos; nao reexecute avaliacao temporal." }
git diff --check
if ($LASTEXITCODE -ne 0) { throw "Diff invalido." }
git status -sb
