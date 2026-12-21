"""Closure by receipt reconciliation only; no holdout read, model load or fit."""
import hashlib
import math
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from scripts import configurar_ci_etapa10 as ci
from src.modeling import recover_holdout_final as q, audit_modeling as previous

h,p,a,c,r = q.h,q.p,q.a,q.c,q.r
require = p.require
DEST = q.DEST
REPORT = DEST+"/manifest.json"
CONTEXT = DEST+"/validacao_contexto.json"
INFERENCE = DEST+"/inicio_inferencia.json"
START = DEST+"/inicio.json"
FINAL_CODE = "src/modeling/recover_holdout_final.py"
PINS = {REPORT:"fabacdc455e93e5390869a90c7ab5620b79681d13bc5825e20e923e7d4c6bc75",
        CONTEXT:"e99f528f9c9270f03d271bf477cc8371a121e3842cab6656ca343a4cc10108cf",
        INFERENCE:"1c0d28fee887a7831719f63c396221c2b17248b41af09bc44d007a2b0b5d3d7d",
        r.FIRST:r.FIRST_SHA,r.DIAG:r.DIAG_SHA,q.SECOND:q.SECOND_SHA,q.DIAG2:q.DIAG2_SHA}
EVIDENCE = {k:v for k,v in PINS.items() if k not in (REPORT,CONTEXT,INFERENCE)}
TESTS = {**previous.TESTS, **dict(zip(ci.TESTS,(5,3,16,16,14,12)))}
CODE = (FINAL_CODE,r.ORIGINAL_CODE,q.REC_CODE,"src/modeling/freeze_forest.py",
        "src/modeling/optimize_forest.py","src/modeling/audit_temporal.py",
        "scripts/configurar_ci_etapa10.py","scripts/validar_etapa10_4.ps1",
        *("tests/"+t for t in ci.TESTS))


def equal(x,y):
    require(type(x) in (int,float) and math.isfinite(x) and
            math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-12),"Metrica divergente")


def matrix(cm, classes):
    require(isinstance(cm,list) and len(cm)==2 and
            all(isinstance(row,list) and len(row)==2 and
                all(type(n) is int and n>=0 for n in row) for row in cm),
            "Matriz invalida")
    require(tuple(map(sum,cm))==tuple(classes),"Classes divergentes")
    (tn,fp),(fn,tp)=cm
    return tn,fp,fn,tp


def metrics(obj, classes):
    m=obj["metricas_limiar_050"]
    for k in ("roc_auc","average_precision","brier","balanced_accuracy","f1",
              "recall","precision","accuracy","prevalencia_observada","probabilidade_media"):
        require(type(m[k]) in (int,float) and math.isfinite(m[k]) and 0<=m[k]<=1,
                "Metrica fora do dominio: "+k)
    require(math.isfinite(m["log_loss"]) and m["log_loss"]>=0,"Log loss invalido")
    n0,n1=classes; n=n0+n1
    tn,fp,fn,tp=matrix(m["matriz_confusao"],classes)
    equal(m["balanced_accuracy"],(tn/n0+tp/n1)/2)
    equal(m["accuracy"],(tn+tp)/n)
    equal(m["precision"],tp/(tp+fp) if tp+fp else 0)
    equal(m["recall"],tp/n1)
    equal(m["f1"],2*tp/(2*tp+fp+fn))
    equal(m["prevalencia_observada"],n1/n)
    equal(m["gap_calibracao"],m["probabilidade_media"]-n1/n)
    v=obj["limiar_congelado_060"]; equal(v["threshold"],h.THRESHOLD)
    t,f,_,u=matrix(v["matriz_confusao"],classes)
    require(t>=tn and u<=tp,"Limiar nao monotono")
    equal(v["balanced_accuracy"],(t/n0+u/n1)/2)
    e=obj["erros_municipais"]
    require(e["municipios"]==r.M,"Cobertura municipal divergente")
    for mae,rmse in (("mae_municipios","rmse_municipios"),
                     ("mae_ponderado_registros","rmse_ponderado_registros")):
        require(0<=e[mae]<=e[rmse]<=1,"Erro municipal invalido")
    require(abs(e["erro_medio_municipios"])<=e["mae_municipios"],"Vies municipal invalido")
    for k in ("taxa_observada_quantiles","taxa_prevista_quantiles"):
        d=e[k]; require(set(d)=={"0","0.25","0.5","0.75","1"},"Quantis divergentes")
        v=[d[k] for k in ("0","0.25","0.5","0.75","1")]
        require(v==sorted(v) and all(0<=x<=1 for x in v),"Quantis invalidos")
    return m


def validate_report(obj):
    require(obj["status"]=="ok" and obj["falhas"]==[] and
            (obj["ano"],obj["ano_treino"],obj["run_id"],obj["configuracao"],
             obj["estrategia"],obj["metrica_primaria"])==
            (2024,2023,p.RUN_ID,h.CONFIG,"retrospectiva_controlada","log_loss"),"Escopo divergente")
    require((obj["registros"],obj["municipios"],obj["classe_0"],obj["classe_1"])==
            (sum(h.CLASSES),r.M,*h.CLASSES),"Cobertura divergente")
    require(obj["teste_2024_autorizado"] is True and obj["particao_teste_lida"] is True
            and obj["uso_prospectivo_autorizado"] is False,"Politica divergente")
    require(all(type(obj[k]) is int and obj[k]==0 for k in
                ("modelos_ajustados","preprocessamentos_ajustados","calibradores_ajustados"))
            and obj["arquivos_operacionais_preservados"]==29,"Reajuste ou integridade divergente")
    require((obj["modelo_sha256"],obj["congelamento_sha256"],obj["holdout_sha256"])==
            (h.MODEL_SHA,h.MANIFEST_SHA,r.HOLDOUT_SHA),"Proveniencia divergente")
    equal(obj["prior_2023"],h.PRIOR); equal(obj["limiar"],h.THRESHOLD)
    recovery=obj["recuperacao"]
    require(recovery["evidencias_sha256"]==EVIDENCE and recovery["ano_referencia_pib"]==2021
            and recovery["municipios_excecao"]==1 and recovery["registros_afetados"]==q.N
            and recovery["atributos_derivados_excecao"]==list(q.DER)
            and recovery["valores_modificados"]==recovery["municipios_excluidos"]==0
            and recovery["formula_alterada"] is False and recovery["metricas_anteriores_reportadas"] is False
            and recovery["origem_economica_conferida"] is True,"Excecao divergente")
    require(obj["nulos_municipais"]==dict.fromkeys(q.f.CONFIGS[h.CONFIG],0),"Features divergentes")
    m=metrics(obj["modelo"],h.CLASSES); base=metrics(obj["baseline"],h.CLASSES)
    prev=h.CLASSES[1]/sum(h.CLASSES)
    for k,v in {"roc_auc":.5,"average_precision":prev,"probabilidade_media":h.PRIOR,
                "log_loss":-prev*math.log(h.PRIOR)-(1-prev)*math.log1p(-h.PRIOR),
                "brier":prev*(1-h.PRIOR)**2+(1-prev)*h.PRIOR**2}.items():
        equal(base[k],v)
    equal(obj["ganho_log_loss"],base["log_loss"]-m["log_loss"])
    require(obj["modelo"]["erros_municipais"]["taxa_observada_quantiles"]==
            obj["baseline"]["erros_municipais"]["taxa_observada_quantiles"],"Taxas observadas divergentes")


def validate_markers(obj,ctx,inf,start):
    require(ctx=={"status":"ok","municipios":r.M,"registros":sum(h.CLASSES),
                 "origem_economica_conferida":True,"registros_excecao":q.N,
                 "valores_modificados":0,"formula_alterada":False,"inferencia_iniciada":False},
            "Validacao de contexto divergente")
    require(start["autorizacao_explicita_declarada"] is True and
            start["evidencias_sha256"]==EVIDENCE,"Inicio divergente")
    for record in (inf,start):
        require(record["modelo_sha256"]==h.MODEL_SHA and record["holdout_sha256"]==r.HOLDOUT_SHA,
                "Marcador de inferencia divergente")
    dates=[datetime.fromisoformat(v) for v in (start["inicio_utc"],inf["inicio_utc"],obj["fim_utc"])]
    require(all(v.utcoffset() is not None for v in dates) and dates[0]<=dates[1]<dates[2],
            "Cronologia divergente")


def regression(root,log):
    with log.open("x",encoding="utf-8") as out:
        for name,n in TESTS.items():
            result=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",name,"-v"],
                                  cwd=root,capture_output=True,text=True,errors="replace")
            txt=result.stdout+"\n"+result.stderr
            out.write("\n===== "+name+" =====\n"+txt); out.flush()
            require(result.returncode==0 and re.search(rf"(?m)^Ran {n} tests? in ",txt)
                    and txt.rstrip().endswith("\nOK"),"Regressao reprovada: "+name)
            print(f"APROVADO: {name} | {n}",flush=True)
    return {"modulos":len(TESTS),"testes":sum(TESTS.values()),
            "log":log.relative_to(root).as_posix(),"sha256":p.sha256(log)}


def run(root):
    root=Path(root).resolve()
    workflow=p.safe_path(root,h.gate.WORKFLOW)
    before=workflow.read_bytes()
    require(before.decode("utf-8").replace("\r\n","\n")==ci.BASE,
            "CI deve estar no estado integrado 09; nao repita encerramento aprovado")
    after=ci.patch(before.decode("utf-8")).encode("utf-8")
    frozen,trace,digest=h.preflight(root) # metadata only, no holdout
    require(digest==r.HOLDOUT_SHA,"Hash do holdout nos metadados diverge")
    docs={k:c.read_pinned(root,k,v) for k,v in PINS.items()}
    obj=docs[REPORT]
    validate_report(obj)
    import json
    start_path=p.safe_path(root,START)
    start_hash=p.sha256(start_path)
    validate_markers(obj,docs[CONTEXT],docs[INFERENCE],json.loads(start_path.read_text(encoding="utf-8")))
    for path in (h.ATTEMPT,r.RECOVERY):
        require(not p.safe_path(root,path+"/manifest.json").exists(),"Avaliacao concorrente")
    r.validate_first(docs[r.FIRST]); r.validate_diagnostic(docs[r.DIAG])
    q.validate_second(docs[q.SECOND]); q.validate_diagnostic(docs[q.DIAG2])
    source_digest=r.source_metadata(c.read_pinned(root,p.BRONZE,p.PINNED[p.BRONZE]))
    require(obj["recuperacao"]["bronze_pib_sha256"]==source_digest and
            p.sha256(p.safe_path(root,r.SOURCE))==source_digest,"Bronze divergente")
    for path,d in ((FINAL_CODE,obj["codigo_sha256"]),(r.ORIGINAL_CODE,r.ORIGINAL_SHA),(q.REC_CODE,q.REC_SHA)):
        require(h.gate.same_text_hash(p.safe_path(root,path).read_bytes(),d),"Codigo alterado: "+path)
    code={k:p.sha256(p.safe_path(root,k)) for k in CODE}
    attempt=uuid4().hex
    report=p.safe_path(root,h.b.REPORTS+"/auditoria_temporal_2024_"+attempt+".json")
    log=p.safe_path(root,h.b.REPORTS+"/regressao_etapa10_"+attempt+".txt")
    for path in (report,log):
        a.cmd(root,"git","check-ignore","-q","--",path.relative_to(root).as_posix())
    reg=regression(root,log)
    require(h.preflight(root)==(frozen,trace,digest) and workflow.read_bytes()==before
            and all(p.sha256(p.safe_path(root,k))==v for k,v in {**PINS,**code,START:start_hash,r.SOURCE:source_digest}.items()),
            "Entradas ou codigo alterados")
    workflow.write_bytes(after)
    result={"status":"ok","run_id":p.RUN_ID,"ano_treino":2023,"ano_teste":2024,
            "escopo":"auditoria_de_recibos_sem_recalculo_de_predicoes",
            "particao_teste_avaliada_anteriormente":True,"particao_teste_relida_nesta_auditoria":False,
            "holdout_sha256_metadados":digest,"modelos_reais_ajustados":0,"inferencia_real_executada":False,
            "uso_prospectivo_autorizado":False,"registros":obj["registros"],"municipios":obj["municipios"],
            "arquivos_operacionais_preservados":len(trace["operacionais_sha256"]),
            "entradas_sha256":{**PINS,START:start_hash,h.MANIFEST:h.MANIFEST_SHA,h.MODEL:h.MODEL_SHA,r.SOURCE:source_digest},
            "codigo_sha256":code,"workflow_sha256_anterior":hashlib.sha256(before).hexdigest(),
            "workflow_sha256":hashlib.sha256(after).hexdigest(),"ci_configurado":True,
            "ci_remoto_confirmado":False,"merge_confirmado":False,"regressao":reg,
            "modelo":obj["modelo"],"baseline":obj["baseline"],"ganho_log_loss":obj["ganho_log_loss"],
            "recuperacao":obj["recuperacao"],"falhas":[]}
    h.write_json(report,result)
    print("ETAPA 10: AUDITORIA APROVADA | SEM NOVA INFERENCIA")
    print("RELATORIO:",report); print("LOG:",log)
    return result


if __name__=="__main__":
    run(Path.cwd())
