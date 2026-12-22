$ErrorActionPreference = "Stop"
if ((git branch --show-current) -ne "fase3/16-validacao-integrada") { throw "Branch incorreta." }
$arquivos = @(
    "docs/validacao_integrada_fase3.md",
    "docs/progresso_validacao_integrada_fase3.md",
    "docs/testes_sinteticos_validacao_integrada.txt",
    "docs/validacao_etapa16.md",
    "scripts/configurar_ci_etapa16.py",
    "scripts/validar_etapa16.ps1",
    "src/validation/audit_project.py",
    "tests/test_project_integrated_audit.py"
)
foreach ($arquivo in $arquivos) {
    if (-not (Test-Path $arquivo -PathType Leaf)) { throw "Arquivo ausente: $arquivo" }
}
$python = ".\.venv\Scripts\python.exe"
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependencias inconsistentes." }
& $python -m src.validation.audit_project
if ($LASTEXITCODE -ne 0) { throw "Etapa 16 reprovada. Preserve artefatos; nao reexecute avaliacao temporal." }
git diff --check
if ($LASTEXITCODE -ne 0) { throw "Diff invalido." }
git status -sb
