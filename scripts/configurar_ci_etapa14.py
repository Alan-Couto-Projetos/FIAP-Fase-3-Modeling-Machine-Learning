"""Append stage 14 suite to the verified workflow."""
from . import configurar_ci_etapa13 as previous
BASE=previous.BASE+previous.STEP
TEST="test_ml_goal_scenarios.py"
STEP=previous.STEP.replace("agrupamento territorial (Etapa 13)","cenarios de metas (Etapa 14)").replace(previous.TEST,TEST)

def patch(text):
    normalized=text.replace("\r\n","\n")
    if normalized==BASE+STEP:
        return text
    if normalized!=BASE:
        raise ValueError("CI anterior divergente; nao sobrescrito")
    return text+STEP.replace("\n","\r\n" if "\r\n" in text else "\n")
