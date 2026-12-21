"""Append the interpretation test suite, preserving both existing Docker jobs."""
from . import configurar_ci_etapa10 as previous

BASE = previous.BASE + previous.STEP
TEST = "test_ml_interpretability.py"
STEP = previous.STEP.replace("avaliacao temporal (Etapa 10)", "interpretabilidade (Etapa 11)").replace(
    " \\\n".join("            " + t for t in previous.TESTS), "            " + TEST)


def patch(text):
    normalized = text.replace("\r\n", "\n")
    if normalized == BASE + STEP:
        return text
    if normalized != BASE:
        raise ValueError("CI anterior divergente; nao sobrescrito")
    return text + STEP.replace("\n", "\r\n" if "\r\n" in text else "\n")
