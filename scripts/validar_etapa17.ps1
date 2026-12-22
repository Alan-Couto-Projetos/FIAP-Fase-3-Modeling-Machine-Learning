$ErrorActionPreference = "Stop"
if ((git branch --show-current) -ne "fase3/17-documentacao-final") { throw "Branch incorreta." }
$arquivos = @(
    "docs/README_fase3.md",
    "docs/relatorio_tecnico_fase3.md",
    "docs/resultados_fase3.md",
    "docs/reprodutibilidade_fase3.md",
    "docs/matriz_requisitos_fase3.md",
    "docs/progresso_documentacao_fase3.md",
    "docs/testes_sinteticos_documentacao.txt",
    "docs/validacao_etapa17.md",
    "scripts/configurar_ci_etapa17.py",
    "scripts/validar_etapa17.ps1",
    "src/validation/audit_documentation.py",
    "tests/test_project_documentation.py"
)
foreach ($arquivo in $arquivos) {
    if (-not (Test-Path $arquivo -PathType Leaf)) { throw "Arquivo ausente: $arquivo" }
}
$python = ".\.venv\Scripts\python.exe"
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependencias inconsistentes." }
& $python -m src.validation.audit_documentation
if ($LASTEXITCODE -ne 0) { throw "Etapa 17 reprovada; preserve os recibos e nao reexecute inferencia." }
git diff --check
if ($LASTEXITCODE -ne 0) { throw "Diff invalido." }
git status -sb
