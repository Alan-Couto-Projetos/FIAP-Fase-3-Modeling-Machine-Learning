"""Add only the stage-12 synthetic test suite."""
from . import configurar_ci_etapa11 as previous
BASE=previous.BASE+previous.STEP
TEST="test_ml_educational_risk.py"
STEP=previous.STEP.replace("interpretabilidade (Etapa 11)","risco educacional (Etapa 12)").replace(previous.TEST,TEST)

def patch(text):
    normalized=text.replace("\r\n","\n")
    if normalized==BASE+STEP:
        return text
    if normalized!=BASE:
        raise ValueError("CI anterior divergente; nao sobrescrito")
    return text+STEP.replace("\n","\r\n" if "\r\n" in text else "\n")
