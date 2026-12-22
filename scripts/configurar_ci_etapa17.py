"""Acrescenta somente o teste documental ao CI existente."""
from . import configurar_ci_etapa16 as previous
BASE = previous.BASE + previous.STEP
TEST = "test_project_documentation.py"
STEP = previous.STEP.replace("validacao integrada (Etapa 16)", "documentacao final (Etapa 17)").replace(previous.TEST, TEST)

def patch(text):
    normalized = text.replace("\r\n", "\n")
    if normalized == BASE + STEP:
        return text
    if normalized != BASE:
        raise ValueError("CI anterior divergente; nao sobrescrito")
    return text + STEP.replace("\n", "\r\n" if "\r\n" in text else "\n")
