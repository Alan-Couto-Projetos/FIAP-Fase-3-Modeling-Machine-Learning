"""09.6: auditoria de recibos OOF 2023; nao executa treino real nem leitura de 2024."""
import argparse
import json
import math
import re
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from scripts import configurar_ci_etapa09 as ci
from src.modeling import train_gradient_boosting as gb

p,a,b,c,g,f,gate,l,rf = gb.p,gb.a,gb.b,gb.c,gb.g,gb.f,gb.gate,gb.l,gb.rf
require, compare = p.require, l.compare_numeric
BOOST = b.REPORTS + "/gradient_boosting_2023_766ee91913a3413ab8774a4b9d329e86.json"
BOOST_SHA = "92de709e31c3626febf018ed632897c6dfb2b0930be104fcf9229922ebff7656"
PINS = {l.BASELINE:l.BASELINE_SHA, rf.LOGISTIC:rf.LOGISTIC_SHA,
        gb.FOREST:gb.FOREST_SHA, BOOST:BOOST_SHA}
TESTS = {**a.TESTS, "test_ml_baseline.py":21, "test_ml_logistic.py":31,
         "test_ml_random_forest.py":28, "test_ml_gradient_boosting.py":22,
         "test_ml_modeling_audit.py":18}
CODE = ("src/modeling/audit_modeling.py", "tests/test_ml_modeling_audit.py",
        "scripts/configurar_ci_etapa09.py", "scripts/validar_etapa09_6.ps1")
METRICS = ("log_loss","roc_auc","average_precision","brier","balanced_accuracy",
           "f1","recall","precision","accuracy")
GRAND = {"municipios":p.M,"registros":p.N,"classe_0":g.CLASSES[0],"classe_1":g.CLASSES[1]}


def finite(v, lo, hi=None):
    require(type(v) in (int,float) and math.isfinite(v) and v>=lo
            and (hi is None or v<=hi),"Metrica invalida")


def audit_metrics(m, counts):
    require(set(m)==set(METRICS)|{"matriz_confusao","prevalencia_observada",
             "probabilidade_media","gap_calibracao"},"Inventario de metricas divergente")
    gb.audit_confusion(m, counts)
    n0,n1=counts["classe_0"],counts["classe_1"]
    n=counts["registros"]
    require(n0>0 and n1>0 and n==n0+n1,"Classes divergentes")
    for name in METRICS:
        finite(m[name],0,None if name=="log_loss" else 1)
    for name in ("prevalencia_observada","probabilidade_media"):
        finite(m[name],0,1)
    finite(m["gap_calibracao"],-1,1)
    (tn,fp),(fn,tp)=m["matriz_confusao"]
    expected={"accuracy":(tn+tp)/n,"precision":tp/(tp+fp) if tp+fp else 0.,
              "recall":tp/n1,"f1":2*tp/(2*tp+fp+fn),
              "balanced_accuracy":(tn/n0+tp/n1)/2,
              "prevalencia_observada":n1/n,
              "gap_calibracao":m["probabilidade_media"]-n1/n}
    for name,value in expected.items(): compare(m[name],float(value))


def audit_municipal(m, counts):
    require(m["municipios"]==counts["municipios"],"Municipios divergentes")
    for name in ("mae_municipios","rmse_municipios","mae_ponderado_registros","rmse_ponderado_registros"):
        finite(m[name],0,1)
    finite(m["erro_medio_municipios"],-1,1)
    require(m["mae_municipios"]<=m["rmse_municipios"]+1e-12
            and m["mae_ponderado_registros"]<=m["rmse_ponderado_registros"]+1e-12
            and abs(m["erro_medio_municipios"])<=m["mae_municipios"]+1e-12,
            "Erros municipais incoerentes")
    for name in ("taxa_observada_quantiles","taxa_prevista_quantiles"):
        q=m[name]
        require(set(q)=={"0","0.25","0.5","0.75","1"},"Quantis divergentes")
        v=[q[k] for k in ("0","0.25","0.5","0.75","1")]
        for z in v: finite(z,0,1)
        require(v==sorted(v),"Quantis nao monotonicos")


def audit_pool(result, splits):
    rows=result["folds_externos"]
    require(len(rows)==5 and result["oof_registros"]==p.N and result["oof_municipios"]==p.M,
            "Cobertura OOF divergente")
    for i,row in enumerate(rows):
        expected=splits["folds_externos"][i]
        require(row["fold_externo"]==i and row["municipios_em_comum"]==0
                and row["treino"]==expected["treino"] and row["validacao"]==expected["validacao"],
                "Fold externo divergente")
        audit_metrics(row["metricas"], row["validacao"])
        audit_municipal(row["erros_municipais"], row["validacao"])
    for key in GRAND:
        require(sum(x["validacao"][key] for x in rows)==GRAND[key],"Cobertura externa divergente")
    total=result["metricas_oof"]; errors=result["erros_municipais_oof"]
    audit_metrics(total,GRAND); audit_municipal(errors,GRAND)
    require(total["matriz_confusao"]==[[sum(x["metricas"]["matriz_confusao"][i][j]
        for x in rows) for j in range(2)] for i in range(2)],"Confusao OOF divergente")
    for name in ("log_loss","brier","probabilidade_media"):
        compare(total[name],sum(x["metricas"][name]*x["validacao"]["registros"] for x in rows)/p.N)
    for name in ("mae_municipios","rmse_municipios","mae_ponderado_registros",
                 "rmse_ponderado_registros","erro_medio_municipios"):
        mass="registros" if "ponderado" in name else "municipios"
        power=2 if name.startswith("rmse") else 1
        val=sum(x["erros_municipais"][name]**power*x["validacao"][mass] for x in rows)/GRAND[mass]
        compare(errors[name],val**(1/power))
    compare(result["resumo_folds_externos"],{name:{"media":statistics.mean(x["metricas"][name] for x in rows),
        "desvio_padrao_amostral":statistics.stdev(x["metricas"][name] for x in rows)} for name in METRICS})


def audit_baseline(result,splits):
    audit_pool(result,splits)
    inn=result["folds_internos_referencia"]
    require(len(inn)==15,"Baseline interno incompleto")
    rows=[]
    for i,outer in enumerate(result["folds_externos"]):
        require(outer["fold_interno"] is None,"Fold externo baseline invalido")
        for j,row in enumerate([outer]+inn[i*3:i*3+3]):
            expected=splits["folds_externos"][i] if j==0 else splits["folds_internos"][i]["folds"][j-1]
            require((row["fold_externo"],row["fold_interno"])==(i,None if j==0 else j-1)
                    and row["municipios_em_comum"]==0 and row["treino"]==expected["treino"]
                    and row["validacao"]==expected["validacao"],"Fold baseline divergente")
            tr,va=row["treino"],row["validacao"]
            prior=tr["classe_1"]/tr["registros"]
            compare(row["probabilidade_prior_treino"],prior)
            agg=(va["classe_0"],va["classe_1"],prior)
            compare(row["metricas"],b.evaluate([agg]))
            audit_municipal(row["erros_municipais"],va)
            if j==0: rows.append(agg)
    compare(result["metricas_oof"],b.evaluate(rows))


def audit_boost_policy(r,baseline,logistic,forest):
    p.approved(r)
    require((r["run_id"],r["ano"],r["modelo"],r["estrategia"],r["alvo"],
             r["classe_positiva"],r["limiar_fixo"],r["metrica_primaria"])==
            (p.RUN_ID,2023,"GradientBoostingClassifier(subsample=1.0)",
             "retrospectiva_controlada","alfabetizado",1,b.THRESHOLD,"log_loss_oof"),"Escopo boosting divergente")
    for key in ("modelo_final_congelado","modelo_vencedor_selecionado","artefato_modelo_persistido",
                "particao_teste_lida","teste_2024_autorizado","uso_prospectivo_autorizado",
                "disponibilidade_historica_exata_comprovada"):
        require(r[key] is False,"Politica aberta: "+key)
    require(r["features_aprovadas"]==[] and r["treino_retrospectivo_autorizado"] is True
            and r["configuracao_principal"]=="B_enriquecida" and r["C_somente_sensibilidade"] is True,
            "Politica boosting divergente")
    for tag,path,digest in (("baseline",l.BASELINE,l.BASELINE_SHA),("logistica",rf.LOGISTIC,rf.LOGISTIC_SHA),
                            ("random_forest",gb.FOREST,gb.FOREST_SHA)):
        require(r[tag+"_sha256"]==digest and r[tag+"_relatorio"]==path,"Cadeia boosting divergente")
    require(r["rastreabilidade"]==baseline["rastreabilidade"]==logistic["rastreabilidade"]==forest["rastreabilidade"],
            "Rastreabilidade boosting divergente")
    for key,value in {"grade":[gb.spec(v) for v in gb.GRID],"n_estimators":64,"subsample":1.0,
            "early_stopping":False,"max_features":None,"loss":"log_loss","criterion":"friedman_mse",
            "min_weight_fraction_leaf":gb.MIN_WEIGHT,"seed":42,"min_samples_leaf":1,"min_samples_split":2,
            "epsilon_probabilidade":gb.EPS,"classificadores_ajustados":195,"arvores_ajustadas":12480,
            "preprocessamentos_ajustados":60}.items(): compare(r[key],value)


def audit_preprocess(audit, fold, config, scale):
    require(audit["treino"]==fold["treino"] and audit["validacao"]==fold["validacao"]
            and audit["ajuste_exclusivo_treino"] is True and audit["escala"] is scale
            and audit["imputacao_necessaria"] is False,"Preprocessamento divergente")
    keep,drop=audit["atributos_mantidos"],audit["atributos_constantes_removidos"]
    cols=f.CONFIGS[config]
    require(bool(keep) and len(keep)+len(drop)==len(cols) and not set(keep)&set(drop)
            and keep==[x for x in cols if x in keep] and drop==[x for x in cols if x in drop],
            "Inventario de atributos divergente")


def audit_boost_stats(stats,tr,va,params):
    require(stats["arvores"]==gb.N_ESTIMATORS and stats["massa_treino_por_arvore"]==tr["registros"]
            and type(stats["profundidade_maxima"]) is int and 0<=stats["profundidade_maxima"]<=params[0]
            and type(stats["probabilidades_extremas_ajustadas"]) is int
            and 0<=stats["probabilidades_extremas_ajustadas"]<=va["municipios"],"Diagnostico boosting divergente")
    finite(stats["folhas_media"],1,2**params[0])
    compare(stats["prior_treino"],tr["classe_1"]/tr["registros"])


def audit_boost(r,baseline,lr,fr,splits):
    results=r["resultados"]
    require([x["configuracao"] for x in results]==list(f.CONFIGS),"Configuracoes boosting divergentes")
    for result in results:
        config=result["configuracao"]
        require(result["atributos_propostos"]==f.CONFIGS[config] and result["classificadores_ajustados"]==65,
                "Inventario boosting divergente")
        refs={"baseline":baseline,"logistica":lr[config],"random_forest":fr[config]}
        audit_pool(result,splits)
        for i,row in enumerate(result["folds_externos"]):
            outer=splits["folds_externos"][i]
            audit_preprocess(row["preprocessamento_externo"],outer,config,False)
            internal,search=row["preprocessamentos_internos"],row["busca_interna"]
            require(len(internal)==3 and [(v["max_depth"],v["learning_rate"]) for v in search]==list(gb.GRID),
                    "Grade boosting divergente")
            for j,z in enumerate(internal):
                require(z["fold_interno"]==j,"Fold interno divergente")
                audit_preprocess(z,splits["folds_internos"][i]["folds"][j],config,False)
            losses={}
            for candidate in search:
                params=(candidate["max_depth"],candidate["learning_rate"])
                require(len(candidate["folds"])==3,"Busca interna incompleta")
                weighted=0.
                for j,val in enumerate(candidate["folds"]):
                    tr,va=internal[j]["treino"],internal[j]["validacao"]
                    require(val["fold_interno"]==j and val["registros_validacao"]==va["registros"],"Fold interno divergente")
                    finite(val["log_loss"],0)
                    audit_boost_stats(val,tr,va,params)
                    weighted+=val["log_loss"]*va["registros"]
                compare(candidate["log_loss_oof_interno"],weighted/outer["treino"]["registros"])
                losses[params]=candidate["log_loss_oof_interno"]
            selected=gb.choose(losses)
            require(row["parametros_selecionados"]==gb.spec(selected),"Selecao boosting divergente")
            audit_boost_stats(row["boosting"],outer["treino"],outer["validacao"],selected)
            for tag,ref in refs.items():
                loss=ref["folds_externos"][i]["metricas"]["log_loss"]
                compare(row["log_loss_"+tag],loss)
                compare(row["ganho_log_loss_"+tag],loss-row["metricas"]["log_loss"])
        for tag,ref in refs.items():
            loss=ref["metricas_oof"]["log_loss"]
            compare(result["log_loss_"+tag],loss)
            compare(result["ganho_log_loss_"+tag+"_oof"],loss-result["metricas_oof"]["log_loss"])
    return {x["configuracao"]:x for x in results}


def compare_all(base,logistic,forest,boost,splits):
    audit_baseline(base,splits)
    lr=rf.audit_logistic(logistic,base,splits)
    fr=gb.audit_forest(forest,base,lr,splits)
    audit_boost_policy(boost,base,logistic,forest)
    gr=audit_boost(boost,base,lr,fr,splits)
    rows=[]
    loss0=base["metricas_oof"]["log_loss"]
    for model,configs in (("baseline",{"sem_preditores":base}),("logistica",lr),("random_forest",fr),("gradient_boosting",gr)):
        for config,result in configs.items():
            audit_pool(result,splits)
            metrics=result["metricas_oof"]
            rows.append({"modelo":model,"configuracao":config,"metricas_oof":metrics,
                         "resumo_folds_externos":result["resumo_folds_externos"],
                         "erros_municipais_oof":result["erros_municipais_oof"],
                         "perdas_folds":[z["metricas"]["log_loss"] for z in result["folds_externos"]],
                         "ganho_log_loss_baseline":loss0-metrics["log_loss"]})
    principal=sorted([r for r in rows if r["configuracao"] in ("B_enriquecida","sem_preditores")],
                     key=lambda r:(r["metricas_oof"]["log_loss"],r["modelo"]))
    return rows,[{"modelo":r["modelo"],"log_loss_oof":r["metricas_oof"]["log_loss"]} for r in principal]


def fingerprint(root):
    return {**gb.fingerprint(root),**{k:p.sha256(p.safe_path(root,k)) for k in CODE}}


def regression(root,log):
    with log.open("x",encoding="utf-8") as out:
        for test,n in TESTS.items():
            r=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",test,"-v"],
                             cwd=root,capture_output=True,text=True,errors="replace")
            content=r.stdout+"\n"+r.stderr
            out.write("\n===== "+test+" =====\n"+content); out.flush()
            require(r.returncode==0 and re.search(rf"(?m)^Ran {n} tests? in ",content)
                    and content.rstrip().endswith("\nOK"),"Regressao reprovada: "+test)
            print(f"APROVADO: {test} | {n}",flush=True)
    return {"modulos":len(TESTS),"testes":sum(TESTS.values()),"log":log.relative_to(root).as_posix(),
            "sha256":p.sha256(log)}


def run(root):
    root=Path(root).resolve()
    before,contract=gate.verify(root)
    require(p.safe_path(root,gate.WORKFLOW).read_text(encoding="utf-8")==ci.BASE+ci.STEP,
            "CI Etapa 09 nao configurado")
    code=fingerprint(root)
    baseline=l.baseline_receipt(root,before)
    logistic=rf.logistic_receipt(root,baseline)
    forest=gb.forest_receipt(root,baseline,logistic)
    boost=c.read_pinned(root,BOOST,BOOST_SHA)
    require(set(boost["codigo_sha256"])==set(gb.CODE)|set(rf.CODE)|set(l.CODE)|set(b.CODE_FILES),
            "Inventario de codigo boosting divergente")
    for rel,digest in boost["codigo_sha256"].items():
        require(gate.same_text_hash(p.safe_path(root,rel).read_bytes(),digest),"Codigo alterado: "+rel)
    splits=c.read_pinned(root,a.SPLIT,a.SPLIT_SHA)
    a.validate_split(splits,contract)
    rows,ranking=compare_all(baseline,logistic,forest,boost,splits)
    attempt=uuid4().hex
    report=p.safe_path(root,b.REPORTS+f"/auditoria_modelagem_2023_{attempt}.json")
    log=p.safe_path(root,b.REPORTS+f"/regressao_etapa09_{attempt}.txt")
    for path in (report,log):
        a.cmd(root,"git","check-ignore","-q","--",path.relative_to(root).as_posix())
    reg=regression(root,log)
    require(gate.verify(root)==(before,contract) and fingerprint(root)==code
            and all(p.sha256(p.safe_path(root,k))==v for k,v in PINS.items()),"Entradas ou codigo alterados")
    result={"status":"ok","run_id":p.RUN_ID,"ano":2023,"estrategia":"retrospectiva_controlada",
            "escopo":"reconciliacao_de_recibos_sem_recalcular_predicoes_ou_retreinar",
            "registros":p.N,"municipios":p.M,"classe_0":g.CLASSES[0],"classe_1":g.CLASSES[1],
            "relatorios_validados":4,"configuracoes_experimentais_avaliadas":9,"folds_externos":5,
            "folds_internos":15,"classificadores_ajustados_anteriormente":740,"arvores_ajustadas_anteriormente":30720,
            "preprocessamentos_ajustados_anteriormente":180,"modelos_reais_treinados_nesta_auditoria":0,
            "comparacoes":rows,"ordenacao_preliminar_configuracao_B_e_baseline":ranking,
            "metrica_primaria":"log_loss_oof","configuracao_principal":"B_enriquecida","C_somente_sensibilidade":True,
            "modelo_vencedor_selecionado":False,"modelo_final_congelado":False,"artefato_modelo_persistido":False,
            "treino_retrospectivo_autorizado":True,"particao_teste_lida":False,"teste_2024_autorizado":False,
            "uso_prospectivo_autorizado":False,"disponibilidade_historica_exata_comprovada":False,
            "features_aprovadas":[],"arquivos_operacionais_preservados":29,"ci_configurado":True,
            "ci_etapa09_verificado_remotamente":False,"regressao":reg,"relatorios_sha256":PINS,
            "rastreabilidade":before,"codigo_sha256":code,"falhas":[],
            "data_utc":datetime.now(timezone.utc).isoformat()}
    with report.open("x",encoding="utf-8") as out: json.dump(result,out,indent=2,ensure_ascii=True,allow_nan=False)
    for row in ranking: print(f'{row["modelo"]}: {row["log_loss_oof"]:.8f}')
    print(f"ETAPA 09: AUDITORIA APROVADA | {reg['testes']} testes | 2024 bloqueado")
    print("RELATORIO:",report)
    print("LOG:",log)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True,choices=[p.RUN_ID])
    parser.parse_args()
    run(Path.cwd())

if __name__=="__main__":
    main()
