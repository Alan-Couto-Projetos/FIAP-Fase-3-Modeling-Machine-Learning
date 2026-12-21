"""Append only the approved synthetic temporal tests to the existing ML job."""
from . import configurar_ci_etapa09 as previous

TESTS = ("test_ml_optimization.py", "test_ml_freeze.py", "test_ml_holdout.py",
         "test_ml_holdout_recovery.py", "test_ml_holdout_final.py", "test_ml_temporal_audit.py")
BASE = previous.BASE + previous.STEP
STEP = previous.STEP.replace("modelagem (Etapa 09)", "avaliacao temporal (Etapa 10)").replace(
    " \\\n".join("            " + t for t in previous.TESTS),
    " \\\n".join("            " + t for t in TESTS))


def patch(text):
    normalized = text.replace("\r\n", "\n")
    if normalized == BASE + STEP:
        return text
    if normalized != BASE:
        raise ValueError("CI anterior divergente; nao sobrescrito")
    return text + STEP.replace("\n", "\r\n" if "\r\n" in text else "\n")
