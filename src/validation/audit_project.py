"""Stage 16: pinned receipt audit, without model deserialization or ML data access."""
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

PINS = {'data/bronze_complementar/runs/60d74b02185e45d792e958871d670158/manifest.json': 'e58ae5905fc441424558a5646cb2eba1727c877682dd8f5a8ea4372cba653bf8',
 'data/gold_analitica/ml/runs/60d74b02185e45d792e958871d670158/manifest.json': 'f7af2cf21cce5f853ebf560d49fa11a54be16b4ad90943c2e407f86f6ab86769',
 'reports/analytics/eda/associacoes_2023_79672b30e8c44093b3fb897a520f555c.json': 'd3bdebc9030f94a34b64f3988e018034aea622b00b65f88ad60b98d9035c5396',
 'reports/analytics/eda/auditoria_integrada_2023_14330ac156444e68b1ff4de10c0ecc41.json': '68efac5bbad6bb8addc809bbe54fea434b42e7dc9f503f2351cba89a37c36b4a',
 'reports/analytics/eda/correlacoes_2023_5455c036396d461e965cdf3461da236c.json': '6950263d6873477992d0991e5db911a2faf513e506e696913cc0bd98c0ab646b',
 'reports/analytics/eda/descritiva_2023_11f4228a4b1c44e08336b1c92d6c397c.json': '71e1031c2cee5d2a909417fde7940c43243db81eb4200c760fb078ac72b0ea5b',
 'reports/analytics/eda/perfil_2023_3b4f94396f5a47d59bdfa9d91f617866.json': '160ef835674e575e3a5a0a1badd809479baeb071f548d664449ef46747ee3605',
 'reports/analytics/eda/visualizacoes_2023_06d2a0e6bfb04501917e3455228c485b/manifest.json': '5f4bfd410aef4e0bb689a4c5b545ffa69a64548974bafca39051527e1497855b',
 'reports/analytics/gold_analitica/manifesto_integrado_6d936255c55c4c3abfd716c90c0eb9d3.json': '836c385c2f2ab79f680147e62b059580312f6257d86067ae6d0ab53f3a7be693',
 'reports/analytics/modelagem/agrupamento_territorial_2023_349f9200fcf14d94a522cb1bfec32b00/manifest.json': '5af797e1a1711452bfa5e35ba99784f2943812eb901b99fd1314e92e1b410f18',
 'reports/analytics/modelagem/auditoria_modelagem_2023_5b39c8756a904a6ca02bd0643b4b7033.json': '0af35bc121de803715ddae9210a7f49669330392e0f11f26a06b47027f9bd3ed',
 'reports/analytics/modelagem/auditoria_temporal_2024_4e7751cd11804237957915b136a24164.json': '03e4ac4dad8b3648892f6ef9522f87a98730ab4300e1a5ca7497e4d2da86d75d',
 'reports/analytics/modelagem/avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db/inicio.json': '84dac06fc83e1bd497f60e2ddb49ff146745e3029f51b03c53d3642656bcce53',
 'reports/analytics/modelagem/avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db_recuperacao_01/inicio.json': '985cada1190331d6f7fdafbb97ab41c66dc183e9330a006eef6097a87cc0b906',
 'reports/analytics/modelagem/avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db_recuperacao_02/inicio.json': '4e1a13b188a1115a905b94e42dc0f548eb1a3e92395c58e7e1f7dfbcc9c7dbf0',
 'reports/analytics/modelagem/avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db_recuperacao_02/inicio_inferencia.json': '1c0d28fee887a7831719f63c396221c2b17248b41af09bc44d007a2b0b5d3d7d',
 'reports/analytics/modelagem/avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db_recuperacao_02/manifest.json': 'fabacdc455e93e5390869a90c7ab5620b79681d13bc5825e20e923e7d4c6bc75',
 'reports/analytics/modelagem/avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db_recuperacao_02/validacao_contexto.json': 'e99f528f9c9270f03d271bf477cc8371a121e3842cab6656ca343a4cc10108cf',
 'reports/analytics/modelagem/baseline_2023_7543a642b51048a8bc63cb6749f595e3.json': '72fee1255fb786b757fb33eea71d7a3327128429d1718fa2bf19852f62e93e6c',
 'reports/analytics/modelagem/cenarios_metas_2024_72d34bc2f03046eab96066fb84dec534/manifest.json': '7938583b9bfa1e51f6cd129aa84516f86154108389862daccad3f6780bf30d55',
 'reports/analytics/modelagem/congelamento_2023_076e4efac3c64ead9389b1acf70fa1db/manifest.json': '26adc7f2832fbd4399aa3ea9992fb8b23f20b648b632fb94ed1467f49db488b9',
 'reports/analytics/modelagem/diagnostico_contexto_2024_2810c861f342417092aa079048e91c65.json': '9c816686f31d39d9510b1097aa25b14c63d3216d09f4dd95aa033d24acd82480',
 'reports/analytics/modelagem/diagnostico_derivadas_2024_340ac02984454426b12d2f4c74ed1704.json': 'a27442aebc62acdde5e71c411d94649ddd1ff737569bc08818b2f11abdbac4a0',
 'reports/analytics/modelagem/gradient_boosting_2023_766ee91913a3413ab8774a4b9d329e86.json': '92de709e31c3626febf018ed632897c6dfb2b0930be104fcf9229922ebff7656',
 'reports/analytics/modelagem/interpretabilidade_2023_985f96d855274509b761d4a6050e49eb/manifest.json': '480c0e03e2be08754510790f86681058d88638055405bee59dda21b290700b94',
 'reports/analytics/modelagem/logistica_2023_592884fa4c584c96bed44aac60464865.json': 'cf6f4200e9e67b4130a43e24124675d9a0bfa43151663b56fba009340bcbe950',
 'reports/analytics/modelagem/otimizacao_2023_2df55e1b3e08455095042512e54ca41b.json': '818a877f68d35affc146526b7b96fcf87903e19309e29196cbaac29da841dd94',
 'reports/analytics/modelagem/random_forest_2023_aea01eb5f69b4878ba5aad89490d6c26.json': 'e5b8cc3860745fd479ec0b5164695ee36a2afb783a6de6fd70966b5d997bfcad',
 'reports/analytics/modelagem/risco_educacional_2023_dba383b4c94640f2a88f4a13d19aa35a/manifest.json': '575f7ed3a809652e4e0b864cf387e6b171f823e8f4694941936f896b3cb88b58',
 'reports/analytics/modelagem/visualizacoes_integradas_eb64d75501fa4bc696afb34ba5a139a9/manifest.json': 'aa813febedb562f2098f22d5101253d1ca36c81609a7aeb13b08faddbb0e04aa',
 'reports/analytics/preparacao_ml/autorizacao_retrospectiva_2023_6e1c517aa2734fd683b8ad24c76f2a98.json': 'f6420d629be7781ca5a01e4d20c014d36b786c92c824beddc483db32f34b2abb',
 'reports/analytics/preparacao_ml/contrato_modelagem_53d9b21aed0f492d9c9ab54b9581b715.json': '48080be457f28dcf3da1de3c171c7c8eee6ff34fca4080f2f9cbd392f99b16bf',
 'reports/analytics/preparacao_ml/divisoes_agrupadas_2023_4d65d780949342a2a867c6bb45015c14.json': '16a0a5efe4a45ae5048361dc7125fdac25a067d4e65eb36eece5f20026958e29',
 'reports/analytics/preparacao_ml/engenharia_2023_8d5766ef46e14446bfb54cac8dcc6903.json': '66ef831f0917d511176cff58ec154552f3615e725678eb3e1ef0822feb7f214d',
 'reports/analytics/preparacao_ml/inventario_proveniencia.json': '2da5117271c257ff0c94a6376127ec6986b1bc610f49bbe0fb4ef6a8ceb630ae',
 'reports/analytics/preparacao_ml/matriz_elegibilidade_4615b987ec3e40be8f8380a659da5629.json': '202eb8b5442379b7b0711fc3c9c6a1b5fa3a35b0a152438581ec8fb8ae98c680',
 'reports/analytics/preparacao_ml/preprocessamento_2023_80d1d588a4a54902906af78a8b513035.json': '2e5416b7d0a59c9fed925cdd13d9c81a1ca2c41391685c8b4a8717ae6a3788de'}
REPORTS = "reports/analytics/modelagem/"
VIZ = REPORTS+"visualizacoes_integradas_eb64d75501fa4bc696afb34ba5a139a9/"
AUTH = "reports/analytics/preparacao_ml/autorizacao_retrospectiva_2023_6e1c517aa2734fd683b8ad24c76f2a98.json"
EDA = "reports/analytics/eda/auditoria_integrada_2023_14330ac156444e68b1ff4de10c0ecc41.json"
CONTRACT = "reports/analytics/preparacao_ml/contrato_modelagem_53d9b21aed0f492d9c9ab54b9581b715.json"
SPLITS = "reports/analytics/preparacao_ml/divisoes_agrupadas_2023_4d65d780949342a2a867c6bb45015c14.json"
MODEL_AUDIT = REPORTS+"auditoria_modelagem_2023_5b39c8756a904a6ca02bd0643b4b7033.json"
OPT = REPORTS+"otimizacao_2023_2df55e1b3e08455095042512e54ca41b.json"
FREEZE = REPORTS+"congelamento_2023_076e4efac3c64ead9389b1acf70fa1db/manifest.json"
HOLDOUT = REPORTS+"avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db_recuperacao_02/manifest.json"
MODEL = REPORTS+"congelamento_2023_076e4efac3c64ead9389b1acf70fa1db/modelo.joblib"
RUN_ID = "60d74b02185e45d792e958871d670158"
TEST = "test_project_integrated_audit.py"
N_TESTS = 20
CODE = ("src/validation/audit_project.py","scripts/configurar_ci_etapa16.py","scripts/validar_etapa16.ps1","tests/"+TEST)
MODELS = {
    "baseline":REPORTS+"baseline_2023_7543a642b51048a8bc63cb6749f595e3.json",
    "logistica":REPORTS+"logistica_2023_592884fa4c584c96bed44aac60464865.json",
    "random_forest":REPORTS+"random_forest_2023_aea01eb5f69b4878ba5aad89490d6c26.json",
    "gradient_boosting":REPORTS+"gradient_boosting_2023_766ee91913a3413ab8774a4b9d329e86.json",
}
def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def sha(path):
    with Path(path).open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def verify_map(read_hash, inventory):
    for rel,d in inventory.items():
        require(re.fullmatch("[0-9a-f]{64}",d) is not None,"Hash invalido")
        require(read_hash(rel)==d,"Hash divergente: "+rel)

def add_inventory(target, source):
    for rel,d in source.items():
        require(rel not in target or target[rel]==d,"Conflito de hashes: "+rel)
        target[rel]=d

def approved(m):
    require(m["status"]=="ok" and m["falhas"]==[] and m["run_id"]==RUN_ID,"Recibo invalido")

def flag(m,k,v):
    require(m[k] is v,"Politica divergente: "+k)

def close(a,b):
    require(type(a) in (int,float) and type(b) in (int,float) and math.isfinite(a) and math.isfinite(b)
            and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-12),"Metrica divergente")

def validate_viz(m):
    approved(m)
    require(m["secoes"]==m["relatorios_validados"]==5 and m["testes_novos"]==20
            and m["testes_anteriores_verificados"]==506 and m["testes_acumulados_esperados"]==526
            and m["arquivos_operacionais_preservados"]==29 and m["modelos_reajustados"]==0,"Recibo 15 divergente")
    for k in ("particao_teste_ml_relida","parquet_lido","inferencia_ml_executada","uso_prospectivo_autorizado","regressao_completa_reexecutada"):
        flag(m,k,False)
    flag(m,"ci_configurado",True)
    require(set(m["artefatos_sha256"])=={"index.html","indicadores.json"},"Saidas 15 divergentes")

def validate_holdout(h,f,t):
    approved(h); approved(t)
    require(h["ano"]==2024 and h["ano_treino"]==2023 and h["registros"]==1851852 and h["municipios"]==5517
            and h["classe_0"]==744733 and h["classe_1"]==1107119,"Cobertura temporal divergente")
    for k in ("modelos_ajustados","preprocessamentos_ajustados","calibradores_ajustados"):
        require(type(h[k]) is int and h[k]==0,"Reajuste detectado")
    flag(h,"particao_teste_lida",True);flag(h,"teste_2024_autorizado",True);flag(h,"uso_prospectivo_autorizado",False)
    flag(f,"modelo_final_congelado",True);flag(f,"particao_teste_lida",False);flag(f,"uso_prospectivo_autorizado",False)
    require(f["status"]=="ok" and f["ano"]==2023 and f["registros"]==1502809 and f["municipios"]==4871
            and f["configuracao"]==h["configuracao"]=="B_enriquecida" and f["limiar"]==h["limiar"]==.6
            and h["congelamento_sha256"]==PINS[FREEZE] and f["otimizacao_sha256"]==PINS[OPT]
            and f["modelo_relativo"]==MODEL and f["modelo_sha256"]==h["modelo_sha256"]
            and t["entradas_sha256"][MODEL]==f["modelo_sha256"]
            and t["holdout_sha256_metadados"]==h["holdout_sha256"],"Modelo/protocolo divergente")
    require(t["modelo"]==h["modelo"] and t["baseline"]==h["baseline"] and t["recuperacao"]==h["recuperacao"],"Recibo temporal divergente")
    close(t["ganho_log_loss"],h["ganho_log_loss"])
    close(h["ganho_log_loss"],h["baseline"]["metricas_limiar_050"]["log_loss"]-h["modelo"]["metricas_limiar_050"]["log_loss"])

def validate_development(d):
    a,e,c,s,m,o=(d[k] for k in (AUTH,EDA,CONTRACT,SPLITS,MODEL_AUDIT,OPT))
    for rec in (a,e,c,s,m): approved(rec)
    for rec in (a,e,c,s,m,o):
        flag(rec,"particao_teste_lida",False)
    require(o["status"]=="ok" and o["ano"]==2023 and o["configuracao"]=="B_enriquecida"
            and o["auditoria_sha256"]==PINS[MODEL_AUDIT],"Otimizacao divergente")
    for rec in (a,c,s,m,o): flag(rec,"uso_prospectivo_autorizado",False)
    flag(a,"treino_autorizado",True);flag(c,"treino_autorizado",False)
    require(a["registros"]==e["registros_aluno_ano"]==c["registros_desenvolvimento"]==s["registros_desenvolvimento"]==m["registros"]==1502809
            and a["municipios"]==e["municipios_representados"]==c["municipios_desenvolvimento"]==s["municipios_desenvolvimento"]==m["municipios"]==4871,
            "Cobertura desenvolvimento divergente")
    require(e["classe_0"]==s["classe_0"]==m["classe_0"]==625382 and e["classe_1"]==s["classe_1"]==m["classe_1"]==877427,"Classes divergentes")
    require(a["folds_externos"]==5 and a["folds_internos"]==15 and m["folds_externos"]==5 and m["folds_internos"]==15,"Divisoes divergentes")
    require(a["regressao"]["testes"]==238 and m["regressao"]["testes"]==358 and m["relatorios_validados"]==4
            and m["relatorios_sha256"]=={p:PINS[p] for p in MODELS.values()},"Auditoria modelagem divergente")
    losses={}
    for name,rel in MODELS.items():
        r=d[rel];approved(r);flag(r,"particao_teste_lida",False);flag(r,"uso_prospectivo_autorizado",False)
        require(r["rastreabilidade"]["autorizacao_sha256"]==PINS[AUTH],"Autorizacao divergente")
        if name=="baseline": v=r
        else:
            require(r["baseline_sha256"]==PINS[MODELS["baseline"]],"Baseline divergente")
            selection=[x for x in r["resultados"] if x["configuracao"]=="B_enriquecida"]
            require(len(selection)==1,"Configuracao principal divergente");v=selection[0]
        require(v["oof_registros"]==1502809 and v["oof_municipios"]==4871,"Cobertura OOF divergente")
        losses[name]=v["metricas_oof"]["log_loss"]
        require(math.isfinite(losses[name]) and losses[name]>=0,"Log loss invalido")
    require(min(losses,key=losses.get)=="random_forest","Ordenacao preliminar divergente")
    return losses

def reconcile(d, indicators, page):
    from src.visualization import build_educational_dashboard as viz
    v=d[VIZ+"manifest.json"];validate_viz(v)
    prev={k:d[rel] for k,(rel,_) in viz.PINS.items()}
    require(v["entradas_sha256"]=={rel:h for rel,h in viz.PINS.values()},"Cadeia 15 divergente")
    data=viz.build(prev)
    require(indicators==data and page==viz.render(data),"Dashboard nao reproduzido")
    validate_holdout(d[HOLDOUT],d[FREEZE],prev["10"])
    losses=validate_development(d)
    return {"oof_2023_log_loss_B_e_baseline":losses,
            "otimizacao_2023":{"bruto_log_loss":d[OPT]["bruto_oof"]["log_loss"],"calibrado_log_loss":d[OPT]["calibrado_oof"]["log_loss"]},
            "temporal_2024":data["avaliacao_temporal"],"risco_2023":data["risco_2023"]["total"],
            "clusters_2023":data["clusters_2023"]["perfis"],"cenarios_2030":data["cenarios"][-1],
            "limitacoes":["disponibilidade temporal historica exata nao comprovada","uso prospectivo nao autorizado",
                         "avaliacao 2024 com recuperacao contextual documentada","risco e clusters in-sample",
                         "cenarios condicionais, nao previsoes","populacoes e redes distintas"]}

def run(root):
    from src.modeling import build_educational_risk as risk
    from src.visualization import build_educational_dashboard as viz
    from scripts import configurar_ci_etapa16 as ci
    root=Path(root).resolve()
    path=lambda rel:risk.p.safe_path(root,rel)
    def git(*args): return subprocess.check_output(["git",*args],cwd=root)
    def snapshot():
        for target in ("HEAD","origin/main"):git("merge-base","--is-ancestor","62fd956",target)
        git("merge-base","--is-ancestor","origin/main","HEAD")
        docs={k:risk.c.read_pinned(root,k,h) for k,h in PINS.items()}
        v=docs[VIZ+"manifest.json"];validate_viz(v)
        workflow=path(risk.gate.WORKFLOW).read_bytes()
        require(workflow.decode().replace("\r\n","\n")==ci.BASE and risk.gate.same_text_hash(workflow,v["workflow_sha256"]),"CI 15 divergente")
        artifacts=dict(v["artefatos_anteriores_sha256"])
        add_inventory(artifacts,{VIZ+k:h for k,h in v["artefatos_sha256"].items()})
        add_inventory(artifacts,{VIZ+"regressao.txt":v["regressao_nova_sha256"],MODEL:docs[FREEZE]["modelo_sha256"]})
        for k in (AUTH,MODEL_AUDIT):
            reg=docs[k]["regressao"];add_inventory(artifacts,{reg["log"]:reg["sha256"]})
        # EDA HTML explicitly pinned by earlier receipt; no data scanning.
        for rel,h in docs[EDA]["entradas_sha256"].items():
            if rel.endswith(".html"):add_inventory(artifacts,{rel:h})
        require(all(rel.startswith("reports/") and not rel.endswith(".parquet") for rel in artifacts),"Artefato fora do escopo")
        verify_map(lambda rel:sha(path(rel)),artifacts)
        # Old workflow hashes describe older CI versions; current workflow validated above.
        checked=set()
        for m in docs.values():
            inventory=m.get("codigo_sha256",{})
            if isinstance(inventory,dict):
                inventory={k:h for k,h in inventory.items() if k!=risk.gate.WORKFLOW}
                risk.check_code(root,inventory);checked.update(inventory)
        hist=risk.p.historical_fingerprint(root)
        require(hist==docs[AUTH]["operacionais_sha256"] and len(hist)==29,"Historico divergente")
        result=reconcile(docs,json.loads(path(VIZ+"indicadores.json").read_text(encoding="utf-8")),path(VIZ+"index.html").read_text(encoding="utf-8"))
        return docs,workflow,artifacts,hist,result,sorted(checked)
    docs,workflow,artifacts,hist,result,checked=snapshot()
    code={k:sha(path(k)) for k in CODE}
    folder=path(REPORTS+"validacao_integrada_fase3_"+uuid4().hex)
    for name in ("manifest.json","sintese_validada.json","regressao.txt"):
        git("check-ignore","-q","--",(folder/name).relative_to(root).as_posix())
    folder.mkdir(exist_ok=False)
    (folder/"sintese_validada.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    r=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",TEST,"-v"],cwd=root,capture_output=True,text=True,errors="replace")
    txt=r.stdout+"\n"+r.stderr; (folder/"regressao.txt").write_text(txt,encoding="utf-8")
    require(r.returncode==0 and re.search(rf"(?m)^Ran {N_TESTS} tests? in ",txt) and txt.rstrip().endswith("\nOK"),"Testes novos reprovados")
    require(snapshot()==(docs,workflow,artifacts,hist,result,checked) and all(sha(path(k))==h for k,h in code.items()),"Invariancia divergente")
    after=ci.patch(workflow.decode()).encode();path(risk.gate.WORKFLOW).write_bytes(after)
    risk.h.write_json(folder/"manifest.json",{"status":"ok","falhas":[],"run_id":RUN_ID,"escopo":"auditoria_integrada_de_recibos_e_artefatos_sem_reprocessamento",
        "entradas_sha256":PINS,"artefatos_anteriores_sha256":artifacts,"recibos_json_validados":len(PINS),
        "arquivos_codigo_anteriores_verificados":checked,"arquivos_operacionais_preservados":len(hist),
        "operacionais_sha256":hist,"codigo_sha256":code,"dashboard_reproduzido":True,
        "modelo_sha256":docs[FREEZE]["modelo_sha256"],"modelo_deserializado":False,"particao_teste_ml_relida":False,
        "parquet_ml_lido":False,"modelos_reajustados":0,"inferencia_ml_executada":False,"uso_prospectivo_autorizado":False,
        "testes_novos":N_TESTS,"testes_anteriores_verificados":526,"testes_acumulados_esperados":526+N_TESTS,
        "regressao_completa_reexecutada":False,"ci_configurado":True,"ci_remoto_confirmado":False,"merge_confirmado":False,
        "workflow_sha256":hashlib.sha256(after).hexdigest(),"regressao_nova_sha256":sha(folder/"regressao.txt"),
        "artefatos_sha256":{"sintese_validada.json":sha(folder/"sintese_validada.json")}})
    print("ETAPA 16: APROVADA |",len(PINS),"recibos |",N_TESTS,"novos testes | sem reprocessamento")
    for label,name in (("RELATORIO","manifest.json"),("SINTESE","sintese_validada.json"),("LOG","regressao.txt")):print(label+":",folder/name)

if __name__=="__main__":run(Path.cwd())
