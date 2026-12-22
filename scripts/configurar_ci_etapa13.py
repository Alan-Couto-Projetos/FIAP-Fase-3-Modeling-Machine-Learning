"""Append stage 13 without replacing any historical CI job."""
from . import configurar_ci_etapa12 as previous
BASE = previous.BASE + previous.STEP
TEST = "test_ml_territorial_clusters.py"
STEP = previous.STEP.replace("risco educacional (Etapa 12)", "agrupamento territorial (Etapa 13)").replace(previous.TEST, TEST)

def patch(text):
    normalized = text.replace("\r\n", "\n")
    if normalized == BASE + STEP:
        return text
    if normalized != BASE:
        raise ValueError("CI anterior divergente; nao sobrescrito")
    return text + STEP.replace("\n", "\r\n" if "\r\n" in text else "\n")
