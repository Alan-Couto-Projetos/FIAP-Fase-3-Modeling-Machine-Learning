"""09.5: Gradient Boosting retrospectivo sem subamostragem, CV municipal 2023."""
import argparse
import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from threadpoolctl import threadpool_limits

from src.modeling import train_random_forest as rf

p,a,b,c,g,f,gate,l=rf.p,rf.a,rf.b,rf.c,rf.g,rf.f,rf.gate,rf.l
require=p.require
FOREST=b.REPORTS+"/random_forest_2023_aea01eb5f69b4878ba5aad89490d6c26.json"
FOREST_SHA="e5b8cc3860745fd479ec0b5164695ee36a2afb783a6de6fd70966b5d997bfcad"
GRID=tuple((depth,rate) for depth in (2,3) for rate in (0.05,0.1))
N_ESTIMATORS=64
MIN_WEIGHT=0.005
EPS=rf.EPS
CODE=("src/modeling/train_gradient_boosting.py","tests/test_ml_gradient_boosting.py",
      "scripts/validar_etapa09_5.ps1")


def spec(params):
    depth,rate=params
    return {"max_depth":depth,"learning_rate":rate}


def make_model(params):
    require(params in GRID,"Parametros fora da grade")
    return GradientBoostingClassifier(
        loss="log_loss", n_estimators=N_ESTIMATORS, subsample=1.0,
        criterion="friedman_mse", min_samples_leaf=1, min_samples_split=2,
        min_weight_fraction_leaf=MIN_WEIGHT, max_features=None,
        n_iter_no_change=None, warm_start=False, random_state=42, **spec(params))


def forest_receipt(root,baseline,logistic):
    r=c.read_pinned(root,FOREST,FOREST_SHA)
    p.approved(r)
    require((r["ano"],r["run_id"],r["estrategia"],r["modelo"],r["alvo"],
             r["classe_positiva"],r["metrica_primaria"],r["limiar_fixo"])==
            (2023,p.RUN_ID,"retrospectiva_controlada","RandomForestClassifier(bootstrap=False)",
             "alfabetizado",1,"log_loss_oof",b.THRESHOLD),"Escopo floresta divergente")
    for flag in ("modelo_final_congelado","modelo_vencedor_selecionado",
                 "artefato_modelo_persistido","particao_teste_lida","teste_2024_autorizado",
                 "uso_prospectivo_autorizado","disponibilidade_historica_exata_comprovada"):
        require(r[flag] is False,"Politica aberta: "+flag)
    require(r["features_aprovadas"]==[] and r["treino_retrospectivo_autorizado"] is True
            and r["C_somente_sensibilidade"] is True and r["configuracao_principal"]=="B_enriquecida",
            "Politica floresta divergente")
    require(r["baseline_sha256"]==l.BASELINE_SHA and r["baseline_relatorio"]==l.BASELINE
            and r["logistica_sha256"]==rf.LOGISTIC_SHA and r["logistica_relatorio"]==rf.LOGISTIC
            and r["rastreabilidade"]==baseline["rastreabilidade"]==logistic["rastreabilidade"],
            "Cadeia floresta divergente")
    require(r["grade"]==[rf.spec(v) for v in rf.GRID] and r["bootstrap"] is False
            and r["n_estimators"]==rf.N_ESTIMATORS and r["classificadores_ajustados"]==285
            and r["arvores_ajustadas"]==18240 and r["preprocessamentos_ajustados"]==60
            and set(r["codigo_sha256"])==set(rf.CODE)|set(l.CODE)|set(b.CODE_FILES),
            "Inventario floresta divergente")
    for rel,digest in r["codigo_sha256"].items():
        require(gate.same_text_hash(p.safe_path(root,rel).read_bytes(),digest),
                "Codigo floresta alterado: "+rel)
    return r


def audit_tree_stats(stats,train,validation,params):
    require(stats["arvores"]==rf.N_ESTIMATORS and stats["massa_treino_por_arvore"]==train["registros"]
            and 0<=stats["profundidade_maxima"]<=params[0]
            and math.isfinite(stats["folhas_media"]) and stats["folhas_media"]>=1
            and 0<=stats["probabilidades_extremas_ajustadas"]<=validation["municipios"],
            "Diagnostico floresta divergente")


def audit_confusion(metrics,counts):
    matrix=metrics["matriz_confusao"]
    require(len(matrix)==2 and all(len(row)==2 for row in matrix) and
            all(type(v) is int and v>=0 for row in matrix for v in row) and
            [sum(row) for row in matrix]==[counts["classe_0"],counts["classe_1"]],
            "Confusao nao reconciliada")
    require(math.isfinite(metrics["log_loss"]) and metrics["log_loss"]>=0,
            "Log loss invalido")


def audit_forest(r,baseline,logistic,splits):
    """Audit receipt totals, exact previous split metadata, selected parameters and losses."""
    results=r["resultados"]
    require([x["configuracao"] for x in results]==list(f.CONFIGS),"Configuracoes floresta divergentes")
    for result in results:
        config=result["configuracao"]
        lr=logistic[config]
        require(result["atributos_propostos"]==f.CONFIGS[config] and
                result["classificadores_ajustados"]==95 and
                result["oof_registros"]==p.N and result["oof_municipios"]==p.M,
                "Cobertura floresta divergente")
        rows=result["folds_externos"]
        require(len(rows)==g.EXTERNAL,"Folds floresta incompletos")
        for i,row in enumerate(rows):
            outer=splits["folds_externos"][i]
            require(row["fold_externo"]==i and row["municipios_em_comum"]==0 and
                    row["treino"]==outer["treino"] and row["validacao"]==outer["validacao"],
                    "Fold externo floresta divergente")
            audit_confusion(row["metricas"],outer["validacao"])
            base_loss=baseline["folds_externos"][i]["metricas"]["log_loss"]
            lr_loss=lr["folds_externos"][i]["metricas"]["log_loss"]
            for tag,loss in (("baseline",base_loss),("logistica",lr_loss)):
                l.compare_numeric(row["log_loss_"+tag],loss)
                l.compare_numeric(row["ganho_log_loss_"+tag],loss-row["metricas"]["log_loss"])
            internal=row["preprocessamentos_internos"]
            search=row["busca_interna"]
            require(len(internal)==g.INTERNAL and
                    [(v["max_depth"],v["min_weight_fraction_leaf"]) for v in search]==list(rf.GRID),
                    "Busca interna floresta divergente")
            for j,audit in enumerate(internal):
                fold=splits["folds_internos"][i]["folds"][j]
                require(audit["fold_interno"]==j and audit["treino"]==fold["treino"]
                        and audit["validacao"]==fold["validacao"]
                        and audit["ajuste_exclusivo_treino"] is True,"Preprocessamento divergente")
            losses={}
            for candidate in search:
                params=(candidate["max_depth"],candidate["min_weight_fraction_leaf"])
                require(len(candidate["folds"])==g.INTERNAL,"Folds internos incompletos")
                weighted=0.
                for j,val in enumerate(candidate["folds"]):
                    n=internal[j]["validacao"]["registros"]
                    require(val["fold_interno"]==j and val["registros_validacao"]==n
                            and math.isfinite(val["log_loss"]) and val["log_loss"]>=0,"Perda interna invalida")
                    audit_tree_stats(val,internal[j]["treino"],internal[j]["validacao"],params)
                    weighted+=val["log_loss"]*n
                l.compare_numeric(candidate["log_loss_oof_interno"],weighted/row["treino"]["registros"])
                losses[params]=candidate["log_loss_oof_interno"]
            params=rf.choose(losses)
            require(row["parametros_selecionados"]==rf.spec(params),"Selecao floresta divergente")
            audit_tree_stats(row["floresta"],row["treino"],row["validacao"],params)
        loss=sum(z["metricas"]["log_loss"]*z["validacao"]["registros"] for z in rows)/p.N
        l.compare_numeric(result["metricas_oof"]["log_loss"],loss)
        audit_confusion(result["metricas_oof"],{"classe_0":g.CLASSES[0],"classe_1":g.CLASSES[1]})
        require(np.array_equal(result["metricas_oof"]["matriz_confusao"],
                               np.sum([z["metricas"]["matriz_confusao"] for z in rows],axis=0)),
                "Confusao OOF divergente")
        for tag,report in (("baseline",baseline),("logistica",lr)):
            ref=report["metricas_oof"]["log_loss"]
            l.compare_numeric(result["log_loss_"+tag],ref)
            l.compare_numeric(result["ganho_log_loss_"+tag+"_oof"],ref-loss)
    return {x["configuracao"]:x for x in results}


def fit_predict(xt,xv,counts,params):
    require(xt.ndim==xv.ndim==2 and len(xt)>0 and len(xv)>0 and
            xt.shape[1]==xv.shape[1]>0 and counts.shape==(len(xt),2) and
            np.isfinite(xt).all() and np.isfinite(xv).all() and
            np.isfinite(counts).all() and (counts>=0).all() and
            np.equal(counts,np.floor(counts)).all() and (counts.sum(axis=1)>0).all() and
            (counts.sum(axis=0)>0).all(),"Matriz ou frequencias invalidas")
    labels=np.tile([0,1],len(xt)); weights=counts.ravel()
    design=np.repeat(xt,2,axis=0); mask=weights>0
    model=make_model(params)
    with threadpool_limits(limits=1):
        model.fit(design[mask],labels[mask],sample_weight=weights[mask])
        raw=model.predict_proba(xv)[:,1]
    require(list(model.classes_)==[0,1] and model.n_estimators_==N_ESTIMATORS
            and model.estimators_.shape==(N_ESTIMATORS,1)
            and np.isfinite(model.train_score_).all() and np.isfinite(raw).all()
            and ((raw>=0)&(raw<=1)).all(),"Boosting invalido")
    mass=float(weights.sum())
    expected_prior=float(counts[:,1].sum()/mass)
    prior=float(model.init_.class_prior_[1])
    require(math.isclose(prior,expected_prior,rel_tol=1e-12),"Prior ponderado divergente")
    trees=list(model.estimators_[:,0])
    for tree in trees:
        require(math.isclose(float(tree.tree_.weighted_n_node_samples[0]),mass,rel_tol=1e-12),
                "Arvore nao utiliza massa integral de treino")
        require(tree.get_depth()<=params[0],"Profundidade excedida")
        leaves=tree.tree_.children_left==-1
        require((tree.tree_.weighted_n_node_samples[leaves]>=mass*MIN_WEIGHT-1e-8).all(),
                "Massa minima de folha nao respeitada")
    probs=np.clip(raw,EPS,1-EPS)
    return probs,{"arvores":len(trees),"profundidade_maxima":max(z.get_depth() for z in trees),
                  "folhas_media":float(np.mean([z.get_n_leaves() for z in trees])),
                  "massa_treino_por_arvore":int(mass),"prior_treino":prior,
                  "probabilidades_extremas_ajustadas":int(np.count_nonzero(raw!=probs))}


def choose(losses):
    require(set(losses)==set(GRID) and all(math.isfinite(v) and v>=0 for v in losses.values()),
            "Grade ou perdas invalidas")
    return min(GRID,key=lambda v:(losses[v],v[0],v[1]))


def experiment(x,groups,outer,inner,config,baseline,logistic,forest):
    keys=set(groups); covered=set(); oof=[]; external=[]
    require(set(outer)==keys and set(inner)==set(range(g.EXTERNAL)),"Mapa divergente")
    references={"baseline":baseline,"logistica":logistic,"random_forest":forest}
    for i in range(g.EXTERNAL):
        va={k for k in keys if outer[k]==i}; tr=keys-va
        require(not covered&va and set(inner[i])==tr and
                all(j in range(g.INTERNAL) for j in inner[i].values()),"Mapa interno divergente")
        candidates={v:[] for v in GRID}; details={v:[] for v in GRID}
        audits=[]; seen=set()
        for j in range(g.INTERNAL):
            iv={k for k in tr if inner[i][k]==j}; it=tr-iv
            require(not ((it|iv)&va) and not iv&seen,"Vazamento interno")
            xt,xv,counts,order,audit=rf.preprocess(x,groups,it,iv,config)
            audits.append({"fold_interno":j,**audit})
            for v in GRID:
                probs,stats=fit_predict(xt,xv,counts,v)
                rows=l.predicted_rows(groups,order,probs)
                candidates[v].extend(rows)
                details[v].append({"fold_interno":j,"log_loss":rf.log_loss(rows),
                                   "registros_validacao":sum(r[0]+r[1] for r in rows),**stats})
            seen.update(iv)
        require(seen==tr,"OOF interno incompleto")
        losses={v:rf.log_loss(rows) for v,rows in candidates.items()}
        for v in GRID:
            expected=sum(z["log_loss"]*z["registros_validacao"] for z in details[v])/g.counts(groups,tr)["registros"]
            require(math.isclose(losses[v],expected,rel_tol=1e-12,abs_tol=1e-12),"Perda interna divergente")
        selected=choose(losses)
        xt,xv,counts,order,audit=rf.preprocess(x,groups,tr,va,config)
        probs,stats=fit_predict(xt,xv,counts,selected)
        rows=l.predicted_rows(groups,order,probs); metrics=b.evaluate(rows)
        comparisons={}
        for tag,ref in references.items():
            loss=ref["folds_externos"][i]["metricas"]["log_loss"]
            comparisons.update({"log_loss_"+tag:loss,"ganho_log_loss_"+tag:loss-metrics["log_loss"]})
        external.append({"fold_externo":i,"treino":audit["treino"],"validacao":audit["validacao"],
              "municipios_em_comum":0,"parametros_selecionados":spec(selected),"boosting":stats,
              "busca_interna":[{**spec(v),"log_loss_oof_interno":losses[v],"folds":details[v]} for v in GRID],
              "preprocessamentos_internos":audits,"preprocessamento_externo":audit,
              "metricas":metrics,"erros_municipais":b.municipal_errors(rows),**comparisons})
        oof.extend(rows); covered.update(va)
        print(f"{config} | fold {i}: log_loss={metrics['log_loss']:.8f} | {spec(selected)}",flush=True)
    total=sum(sum(v) for v in groups.values())
    require(covered==keys and len(oof)==len(keys) and sum(r[0]+r[1] for r in oof)==total
            and tuple(sum(row[j] for row in oof) for j in (0,1))==g.totals(groups),"OOF divergente")
    pooled=b.evaluate(oof)
    require(math.isclose(pooled["log_loss"],sum(z["metricas"]["log_loss"]*z["validacao"]["registros"]
                     for z in external)/total,rel_tol=1e-12),"Log loss OOF divergente")
    names=("log_loss","roc_auc","average_precision","brier","balanced_accuracy","f1","recall","precision","accuracy")
    summary={name:{"media":statistics.mean(r["metricas"][name] for r in external),
                   "desvio_padrao_amostral":statistics.stdev(r["metricas"][name] for r in external)}
             for name in names}
    comparisons={}
    for tag,ref in references.items():
        loss=ref["metricas_oof"]["log_loss"]
        comparisons.update({"log_loss_"+tag:loss,"ganho_log_loss_"+tag+"_oof":loss-pooled["log_loss"]})
    return {"configuracao":config,"atributos_propostos":f.CONFIGS[config],
            "folds_externos":external,"metricas_oof":pooled,"resumo_folds_externos":summary,
            "erros_municipais_oof":b.municipal_errors(oof),"oof_municipios":len(oof),"oof_registros":total,
            "classificadores_ajustados":g.EXTERNAL*(g.INTERNAL*len(GRID)+1),**comparisons}


def fingerprint(root):
    return {**rf.fingerprint(root),**{rel:p.sha256(p.safe_path(root,rel)) for rel in CODE}}


def run(root):
    root=Path(root).resolve()
    a.cmd(root,"git","check-ignore","-q","--",b.REPORTS+"/gradient_boosting_2023_verificacao.json")
    before,contract=gate.verify(root)
    code=fingerprint(root)
    baseline=l.baseline_receipt(root,before)
    logistic=rf.logistic_receipt(root,baseline)
    forest=forest_receipt(root,baseline,logistic)
    require(contract["configuracoes_candidatas"]==f.CONFIGS==c.configurations() and
            contract["hipotese_principal"]=="B_enriquecida" and
            contract["avaliacao_proposta"]["metrica_primaria"]=="log_loss","Contrato divergente")
    splits=c.read_pinned(root,a.SPLIT,a.SPLIT_SHA)
    a.validate_split(splits,contract)
    lr=rf.audit_logistic(logistic,baseline,splits)
    fr=audit_forest(forest,baseline,lr,splits)
    # All pinned receipts and policies checked before reading development data.
    groups,x=l.prepare_context(l.read_context(root))
    outer,inner=b.reconcile(groups,splits)
    l.reconcile_baseline(baseline,groups,outer,inner)
    results=[experiment(x,groups,outer,inner,config,baseline,lr[config],fr[config]) for config in f.CONFIGS]
    require(fingerprint(root)==code and gate.verify(root)==(before,contract) and
            p.sha256(p.safe_path(root,l.BASELINE))==l.BASELINE_SHA and
            p.sha256(p.safe_path(root,rf.LOGISTIC))==rf.LOGISTIC_SHA and
            p.sha256(p.safe_path(root,FOREST))==FOREST_SHA,"Entradas ou codigo alterados")
    fits=sum(v["classificadores_ajustados"] for v in results)
    return {"status":"ok","run_id":p.RUN_ID,"ano":2023,"estrategia":"retrospectiva_controlada",
            "modelo":"GradientBoostingClassifier(subsample=1.0)","alvo":"alfabetizado","classe_positiva":1,
            "limiar_fixo":b.THRESHOLD,"metrica_primaria":"log_loss_oof","grade":[spec(v) for v in GRID],
            "n_estimators":N_ESTIMATORS,"subsample":1.0,"early_stopping":False,"max_features":None,
            "loss":"log_loss","criterion":"friedman_mse","min_weight_fraction_leaf":MIN_WEIGHT,
            "seed":42,"min_samples_leaf":1,"min_samples_split":2,"epsilon_probabilidade":EPS,
            "pesos":"frequencias_exatas_sem_subamostragem_sem_balanceamento",
            "preprocessamento":"sem_imputacao_snapshot_completo; variancia_zero; sem_escala",
            "configuracao_principal":"B_enriquecida","C_somente_sensibilidade":True,
            "resultados":results,"classificadores_ajustados":fits,"arvores_ajustadas":fits*N_ESTIMATORS,
            "preprocessamentos_ajustados":len(results)*g.EXTERNAL*(g.INTERNAL+1),
            "modelo_final_congelado":False,"modelo_vencedor_selecionado":False,
            "artefato_modelo_persistido":False,"particao_teste_lida":False,"teste_2024_autorizado":False,
            "uso_prospectivo_autorizado":False,"disponibilidade_historica_exata_comprovada":False,
            "features_aprovadas":[],"treino_retrospectivo_autorizado":True,
            "baseline_sha256":l.BASELINE_SHA,"baseline_relatorio":l.BASELINE,
            "logistica_sha256":rf.LOGISTIC_SHA,"logistica_relatorio":rf.LOGISTIC,
            "random_forest_sha256":FOREST_SHA,"random_forest_relatorio":FOREST,
            "codigo_sha256":code,"rastreabilidade":before,"falhas":[]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True,choices=[p.RUN_ID])
    parser.parse_args()
    try:
        root=Path.cwd().resolve(); report=run(root)
        report["data_utc"]=datetime.now(timezone.utc).isoformat()
        folder=p.safe_path(root,b.REPORTS); folder.mkdir(parents=True,exist_ok=True)
        path=folder/f"gradient_boosting_2023_{uuid4().hex}.json"
        payload=json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+"\n"
        with path.open("x",encoding="utf-8") as out:
            out.write(payload)
        for result in report["resultados"]:
            print(f"{result['configuracao']}: log_loss OOF={result['metricas_oof']['log_loss']:.8f} | "
                  f"ganho baseline={result['ganho_log_loss_baseline_oof']:.8f} | "
                  f"ganho floresta={result['ganho_log_loss_random_forest_oof']:.8f}")
        print(f"BOOSTING: APROVADO | {report['classificadores_ajustados']} modelos | 2024 bloqueado")
        print("RELATORIO:",path)
        return 0
    except (Exception,KeyboardInterrupt) as exc:
        print("BOOSTING: BLOQUEADO:",exc)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
