"""Read-only consumption of the pinned 2023 retrospective authorization."""
import hashlib
from pathlib import Path

from src.preprocessing import audit_feature_policy as p
from src.preprocessing import audit_ml_readiness as a
from src.preprocessing import build_ml_contract as c
from scripts import configurar_ci_etapa08 as ci08

AUTH = f"{p.REPORTS}/autorizacao_retrospectiva_2023_6e1c517aa2734fd683b8ad24c76f2a98.json"
AUTH_SHA = "f6420d629be7781ca5a01e4d20c014d36b786c92c824beddc483db32f34b2abb"
MERGE = "7a3fc7da981d16fe5d4a7ede7f6828d50d918ef7"
CI_URL = "https://github.com/Alan-Couto-Projetos/FIAP-Fase-3-Modeling-Machine-Learning/actions/runs/50792686478"
REG_LOG = f"{p.REPORTS}/regressao_etapa08_44d7d81b0f334bd8ac5b2817e0fd27cc.txt"
REG_SHA = "e86cde97bafa40f2ad54f065a013f488ed2bbfe1edf8188d95bedbace13ff291"
WORKFLOW = ".github/workflows/tests.yml"
CODE_PATHS = {"src/preprocessing/"+n for n in a.SOURCE_PINS} | {
    "src/preprocessing/audit_ml_readiness.py", "scripts/configurar_ci_etapa08.py",
    "scripts/validar_etapa08_4_5.ps1", "requirements-ml.txt",
    "requirements-lock.txt", "requirements.txt", "Dockerfile", "Dockerfile.ml",
    WORKFLOW,
} | {"tests/"+n for n in a.TESTS}
require = p.require


def validate_authorization(r):
    p.approved(r)
    require(r["treino_autorizado"] is True and r["escopo_autorizacao"]=="somente_experimentos_2023",
            "Treinamento sem autorizacao retrospectiva")
    require((r["ano"],r["run_id"],r["estrategia"])==(2023,p.RUN_ID,"retrospectiva_controlada"),
            "Escopo temporal divergente")
    for key in ("particao_teste_lida","teste_2024_autorizado","uso_prospectivo_autorizado",
                "disponibilidade_historica_exata_comprovada"):
        require(r[key] is False,"Politica aberta: "+key)
    require(r["features_aprovadas"]==[] and r["configuracoes_experimentais"]==c.configurations()
            and r["configuracao_principal"]=="B_enriquecida" and r["C_somente_sensibilidade"] is True,
            "Configuracoes experimentais divergentes")
    require((r["registros"],r["municipios"],r["folds_externos"],r["folds_internos"],
             r["arquivos_operacionais_preservados"],r["classificadores_treinados"])==
             (p.N,p.M,5,15,29,0),"Cardinalidade ou estado divergente")
    require(r["exige_ajuste_apenas_treino_e_transformacao_validacao"] is True,
            "Politica de ajuste divergente")
    require(r["confirmacao_ci"]=={"commit_main":MERGE,"url_ci":CI_URL,
            "ci_aprovado_declarado_pelo_usuario":True,"ci_verificado_remotamente":False},
            "Evidencia declarada do CI divergente")
    require(r["regressao"]=={"modulos":20,"testes":238,"log":REG_LOG,"sha256":REG_SHA},
            "Regressao divergente")
    require(set(r["codigo_sha256"])==CODE_PATHS,"Inventario de codigo divergente")
    require(len(r["operacionais_sha256"])==29,"Inventario operacional divergente")


def same_text_hash(raw, expected):
    """Accept checkout CRLF/LF equivalence only, not other byte changes."""
    if hashlib.sha256(raw).hexdigest()==expected:
        return True
    lf=raw.replace(b"\r\n",b"\n")
    return expected in {hashlib.sha256(lf).hexdigest(),
                        hashlib.sha256(lf.replace(b"\n",b"\r\n")).hexdigest()}


def verify_stage08_code(root,r):
    result={}
    for rel in sorted(CODE_PATHS):
        raw=p.safe_path(root,rel).read_bytes()
        if rel==WORKFLOW:
            # Future additive CI steps may follow the unchanged stage-08 steps.
            approved=(ci08.BASELINE+ci08.ML_STEPS).encode("utf-8")
            require(same_text_hash(approved,r["codigo_sha256"][rel]),"Workflow base divergente")
            actual=raw.replace(b"\r\n",b"\n")
            require(actual==approved or actual.startswith(approved+b"\n"),
                    "Workflow historico ou ML alterado")
        else:
            require(same_text_hash(raw,r["codigo_sha256"][rel]),"Codigo anterior alterado: "+rel)
        result[rel]=hashlib.sha256(raw).hexdigest()
    return result


def verify(root):
    root=Path(root).resolve()
    # No training or parquet query before the exact immutable gate is checked.
    r=c.read_pinned(root,AUTH,AUTH_SHA)
    validate_authorization(r)
    a.cmd(root,"git","merge-base","--is-ancestor",MERGE,"HEAD")
    env=a.environment(root)
    require(env==r["ambiente"],"Ambiente diverge da autorizacao")
    code=verify_stage08_code(root,r)
    entries,hist,contract=a.prior(root)
    require(entries==r["entradas_sha256"] and hist==r["operacionais_sha256"],
            "Entradas ou operacionais divergem da autorizacao")
    require(p.sha256(p.safe_path(root,REG_LOG))==REG_SHA,"Log da regressao alterado")
    return {"autorizacao_sha256":AUTH_SHA,"entradas_sha256":entries,
            "operacionais_sha256":hist,"codigo_stage08_sha256":code,
            "ambiente":env,"commit_autorizacao":MERGE,"url_ci_declarada":CI_URL,
            "ci_verificado_remotamente":False},contract
