"""Patch do CI Docker real, preservando integralmente os steps historicos."""
from pathlib import Path
import sys

TESTS = ("test_grouped_splits.py", "test_experimental_features.py",
         "test_ml_preprocessing_pipeline.py", "test_ml_readiness.py")
BASELINE = 'name: Testes da engenharia de dados\n\non:\n  push:\n  pull_request:\n  workflow_dispatch:\n\npermissions:\n  contents: read\n\njobs:\n  testes-isolados:\n    runs-on: ubuntu-latest\n\n    timeout-minutes: 20\n\n    steps:\n      - name: Checkout\n        uses: actions/checkout@v5\n\n      - name: Construir imagem\n        run: docker build -t pipeline-testes:ci .\n\n      - name: Validar dependencias\n        run: |\n          docker run --rm --network none \\\n            --entrypoint python \\\n            pipeline-testes:ci \\\n            -m pip check\n\n      - name: Executar testes isolados\n        shell: bash\n        run: |\n          set -euo pipefail\n\n          for teste in \\\n            test_audit_gold.py \\\n            test_complementary_ingestion.py \\\n            test_complementary_silver.py \\\n            test_analytical_context.py \\\n            test_ml_alunos.py \\\n            test_metas_futuras.py \\\n            test_analytical_gold_audit.py \\\n            test_eda_profile.py \\\n            test_eda_descriptive.py \\\n            test_eda_visualization.py \\\n            test_eda_correlation.py \\\n            test_eda_association.py \\\n            test_eda_integrated_audit.py \\\n            test_feature_policy.py \\\n            test_feature_engineering.py \\\n            test_ml_contract.py \\\n            test_bigquery_recovery.py \\\n            test_bronze_recovery.py \\\n            test_gold_consumer_flow.py \\\n            test_gold_historical_equivalence.py \\\n            test_monitoring.py \\\n            test_publish_config.py \\\n            test_quality_gate.py \\\n            test_silver_consumer_flow.py \\\n            test_silver_determinism.py \\\n            test_silver_idempotency.py \\\n            test_silver_reconciliation.py \\\n            test_silver_snapshot.py \\\n            test_streaming_reliability.py\n          do\n            echo "Executando: $teste"\n\n            docker run --rm \\\n              --network none \\\n              --entrypoint python \\\n              pipeline-testes:ci \\\n              -m unittest discover \\\n              -s tests \\\n              -p "$teste" \\\n              -v\n          done\n'
ML_STEPS = '\n      - name: Construir imagem ML (Etapa 08)\n        run: docker build -f Dockerfile.ml -t pipeline-testes-ml:ci .\n\n      - name: Validar dependencias ML\n        run: |\n          docker run --rm --network none \\\n            --entrypoint python \\\n            pipeline-testes-ml:ci \\\n            -m pip check\n\n      - name: Executar testes ML isolados\n        shell: bash\n        run: |\n          set -euo pipefail\n\n          for teste in \\\n            test_grouped_splits.py \\\n            test_experimental_features.py \\\n            test_ml_preprocessing_pipeline.py \\\n            test_ml_readiness.py\n          do\n            echo "Executando: $teste"\n\n            docker run --rm \\\n              --network none \\\n              --entrypoint python \\\n              pipeline-testes-ml:ci \\\n              -m unittest discover \\\n              -s tests \\\n              -p "$teste" \\\n              -v\n          done\n'

def canonical(text):
    # CRLF/LF e espacos ao final de linha nao mudam a estrutura YAML.
    return "\n".join(line.rstrip() for line in text.splitlines()).rstrip("\n")

def patch(text):
    before = canonical(BASELINE)
    complete = canonical(BASELINE + ML_STEPS)
    current = canonical(text)
    if current == complete:
        return text
    if current != before:
        raise ValueError("Workflow diferente do inventario confirmado ou configuracao parcial; revise sem sobrescrever")
    # Manter o workflow recebido, acrescentando apenas os tres steps ML.
    newline = "\r\n" if "\r\n" in text else "\n"
    return text.rstrip("\r\n") + newline + ML_STEPS.replace("\n", newline)

def main():
    path = Path(".github/workflows/tests.yml")
    if not Path("Dockerfile.ml").is_file():
        raise ValueError("Dockerfile.ml ausente")
    # Preservar os finais de linha da copia de trabalho.
    old = path.read_bytes().decode("utf-8-sig")
    new = patch(old)
    if new != old:
        path.write_bytes(new.encode("utf-8"))
    print("CI ETAPA 08: CONFIGURADO | imagem historica preservada | ML isolado (CI remoto pendente)")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("CI BLOQUEADO:", exc)
        sys.exit(1)
