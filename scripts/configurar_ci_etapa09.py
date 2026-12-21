"""Acrescenta testes sinteticos de modelagem ao CI ML existente."""
from pathlib import Path
from . import configurar_ci_etapa08 as ci08

TESTS = ("test_ml_baseline.py", "test_ml_logistic.py",
         "test_ml_random_forest.py", "test_ml_gradient_boosting.py",
         "test_ml_modeling_audit.py")
BASE = ci08.BASELINE + ci08.ML_STEPS
STEP = (
    '\n      - name: Executar testes de modelagem (Etapa 09)\n'
    '        shell: bash\n'
    '        run: |\n'
    '          set -euo pipefail\n\n'
    '          for teste in \\\n'
    + ' \\\n'.join('            ' + t for t in TESTS) + '\n'
    '          do\n'
    '            echo "Executando: $teste"\n\n'
    '            docker run --rm \\\n'
    '              --network none \\\n'
    '              --entrypoint python \\\n'
    '              pipeline-testes-ml:ci \\\n'
    '              -m unittest discover \\\n'
    '              -s tests \\\n'
    '              -p "$teste" \\\n'
    '              -v\n'
    '          done\n'
)
def patch(text):
    normalized = text.replace("\r\n", "\n")
    if normalized == BASE + STEP:
        return text
    if normalized != BASE:
        raise ValueError("Workflow fora do CI aprovado da Etapa 08; nao sobrescrito.")
    newline = "\r\n" if "\r\n" in text else "\n"
    return text + STEP.replace("\n", newline)

def main():
    path = Path(".github/workflows/tests.yml")
    if not Path("Dockerfile.ml").is_file():
        raise ValueError("Dockerfile.ml ausente.")
    before = path.read_bytes().decode("utf-8")
    after = patch(before)
    if before != after:
        path.write_bytes(after.encode("utf-8"))
    print("CI ETAPA 09: CONFIGURADO | etapas anteriores preservadas | CI remoto pendente")

if __name__ == "__main__":
    main()
