"""Append stage 16 suite to the verified workflow."""
from . import configurar_ci_etapa15 as previous
BASE=previous.BASE+previous.STEP
TEST="test_project_integrated_audit.py"
STEP=previous.STEP.replace("visualizacoes (Etapa 15)","validacao integrada (Etapa 16)").replace(previous.TEST,TEST)

def patch(text):
    normalized=text.replace("\r\n","\n")
    if normalized==BASE+STEP:
        return text
    if normalized!=BASE:
        raise ValueError("CI anterior divergente; nao sobrescrito")
    return text+STEP.replace("\n","\r\n" if "\r\n" in text else "\n")
