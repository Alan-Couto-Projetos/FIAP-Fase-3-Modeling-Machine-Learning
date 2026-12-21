"""09.4: Random Forest sem bootstrap, comparacao retrospectiva agrupada em 2023."""
import argparse
import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from threadpoolctl import threadpool_limits

from src.modeling import train_logistic as l
from src.preprocessing.ml_preprocessing_pipeline import make_preprocessor

p, a, b, c, g, f, gate = l.p, l.a, l.b, l.c, l.g, l.f, l.gate
require = p.require
LOGISTIC = b.REPORTS + "/logistica_2023_592884fa4c584c96bed44aac60464865.json"
LOGISTIC_SHA = "cf6f4200e9e67b4130a43e24124675d9a0bfa43151663b56fba009340bcbe950"
GRID = tuple((depth, fraction) for depth in (3, 6, 9) for fraction in (0.005, 0.02))
N_ESTIMATORS = 64
EPS = float(np.finfo(np.float64).eps)
CODE = ("src/modeling/train_random_forest.py", "tests/test_ml_random_forest.py",
        "scripts/validar_etapa09_4.ps1")


def spec(params):
    depth, fraction = params
    return {"max_depth": depth, "min_weight_fraction_leaf": fraction}


def make_model(params):
    require(params in GRID, "Parametros fora da grade")
    return RandomForestClassifier(
        n_estimators=N_ESTIMATORS, criterion="gini", max_features="sqrt",
        bootstrap=False, class_weight=None, min_samples_leaf=1,
        min_samples_split=2, random_state=42, n_jobs=1, **spec(params))


def logistic_receipt(root, baseline):
    r = c.read_pinned(root, LOGISTIC, LOGISTIC_SHA)
    p.approved(r)
    require((r["ano"], r["run_id"], r["estrategia"], r["modelo"], r["alvo"],
             r["classe_positiva"], r["metrica_primaria"], r["limiar_fixo"]) ==
            (2023, p.RUN_ID, "retrospectiva_controlada", "LogisticRegression(L2, lbfgs)",
             "alfabetizado", 1, "log_loss_oof", b.THRESHOLD), "Escopo logistico divergente")
    for flag in ("modelo_final_congelado", "modelo_vencedor_selecionado",
                 "artefato_modelo_persistido", "particao_teste_lida",
                 "teste_2024_autorizado", "uso_prospectivo_autorizado",
                 "disponibilidade_historica_exata_comprovada"):
        require(r[flag] is False, "Politica aberta: "+flag)
    require(r["features_aprovadas"] == [] and r["treino_retrospectivo_autorizado"] is True
            and r["C_somente_sensibilidade"] is True and
            r["configuracao_principal"] == "B_enriquecida", "Politica logistica divergente")
    require(r["baseline_sha256"] == l.BASELINE_SHA and r["baseline_relatorio"] == l.BASELINE
            and r["rastreabilidade"] == baseline["rastreabilidade"], "Cadeia logistica divergente")
    require(r["grade_C"] == list(l.GRID) and r["classificadores_ajustados"] == 240
            and r["preprocessamentos_ajustados"] == 60 and
            set(r["codigo_sha256"]) == set(l.CODE) | set(b.CODE_FILES),
            "Inventario logistico divergente")
    for rel, digest in r["codigo_sha256"].items():
        require(gate.same_text_hash(p.safe_path(root, rel).read_bytes(), digest),
                "Codigo logistico alterado: "+rel)
    return r


def audit_logistic(r, baseline, splits):
    """Reconcile the pinned receipt only; never refit logistic or read predictions."""
    results = r["resultados"]
    require([x["configuracao"] for x in results] == list(f.CONFIGS),
            "Configuracoes logisticas divergentes")
    for result in results:
        config = result["configuracao"]
        require(result["atributos_propostos"] == f.CONFIGS[config] and
                result["classificadores_ajustados"] == 80 and
                result["oof_registros"] == p.N and result["oof_municipios"] == p.M,
                "Cobertura logistica divergente")
        rows = result["folds_externos"]
        require(len(rows) == g.EXTERNAL, "Folds logisticos incompletos")
        for i, row in enumerate(rows):
            fold = splits["folds_externos"][i]
            require(row["fold_externo"] == i and row["municipios_em_comum"] == 0
                    and row["treino"] == fold["treino"] and row["validacao"] == fold["validacao"],
                    "Fold externo logistico divergente")
            base_loss = baseline["folds_externos"][i]["metricas"]["log_loss"]
            l.compare_numeric(row["log_loss_baseline"], base_loss)
            l.compare_numeric(row["ganho_log_loss"], base_loss-row["metricas"]["log_loss"])
            internal = row["preprocessamentos_internos"]
            search = row["busca_interna"]
            require(len(internal) == g.INTERNAL and [z["C"] for z in search] == list(l.GRID),
                    "Grade ou folds internos logisticos divergentes")
            for j, audit in enumerate(internal):
                expected = splits["folds_internos"][i]["folds"][j]
                require(audit["fold_interno"] == j and audit["treino"] == expected["treino"]
                        and audit["validacao"] == expected["validacao"] and
                        audit["ajuste_exclusivo_treino"] is True, "Preprocessamento interno divergente")
            for candidate in search:
                require(len(candidate["folds"]) == g.INTERNAL, "Busca interna incompleta")
                weighted = 0.
                for j, val in enumerate(candidate["folds"]):
                    n = internal[j]["validacao"]["registros"]
                    require(val["fold_interno"] == j and val["registros_validacao"] == n
                            and math.isfinite(val["log_loss"]) and val["log_loss"] >= 0,
                            "Perda interna logistica invalida")
                    weighted += val["log_loss"]*n
                l.compare_numeric(candidate["log_loss_oof_interno"], weighted/row["treino"]["registros"])
            require(row["C_selecionado"] == l.select_c({z["C"]:z["log_loss_oof_interno"] for z in search}),
                    "Selecao logistica divergente")
        loss = sum(x["metricas"]["log_loss"]*x["validacao"]["registros"] for x in rows)/p.N
        l.compare_numeric(result["metricas_oof"]["log_loss"], loss)
        l.compare_numeric(result["log_loss_baseline"], baseline["metricas_oof"]["log_loss"])
        l.compare_numeric(result["ganho_log_loss_oof"], baseline["metricas_oof"]["log_loss"]-loss)
    return {x["configuracao"]: x for x in results}


def preprocess(x, groups, train, validation, config):
    require(config in f.CONFIGS, "Configuracao desconhecida")
    require(bool(train) and bool(validation) and not train & validation and
            (train|validation) <= set(groups) and x.index.is_unique and
            set(x.index)==set(groups), "Grupos divergentes ou sobrepostos")
    cols = f.CONFIGS[config]
    require(x.columns.is_unique and set(cols) <= set(x.columns), "Atributos divergentes")
    tr, va = sorted(train), sorted(validation)
    for key in tr+va:
        v=groups[key]
        require(len(v)==2 and all(type(n) is int and n>=0 for n in v) and sum(v)>0,
                "Frequencia invalida")
    counts=np.array([groups[k] for k in tr],dtype=np.float64)
    require((counts.sum(axis=0)>0).all() and min(g.totals({k:groups[k] for k in va}))>0,
            "Classe ausente")
    xt, xv = x.loc[tr,cols], x.loc[va,cols]
    require(np.isfinite(xt.to_numpy(dtype=float)).all() and
            np.isfinite(xv.to_numpy(dtype=float)).all(), "Nulos ou infinitos bloqueados")
    transformer=make_preprocessor(config,scale=False)
    zt=transformer.fit_transform(xt)
    zv=transformer.transform(xv)
    require(zt.shape[1]>0 and np.isfinite(zt).all() and np.isfinite(zv).all(),
            "Transformacao invalida")
    fitted=transformer.named_steps["numeric"].named_transformers_["values"]
    keep=fitted.named_steps["constant"].get_support()
    audit={"atributos_mantidos":[col for col,yes in zip(cols,keep) if yes],
           "atributos_constantes_removidos":[col for col,yes in zip(cols,keep) if not yes],
           "ajuste_exclusivo_treino":True, "escala":False,"imputacao_necessaria":False,
           "treino":g.counts(groups,train), "validacao":g.counts(groups,validation)}
    return zt,zv,counts,va,audit


def fit_predict(xt, xv, counts, params):
    require(xt.ndim==xv.ndim==2 and len(xt)>0 and len(xv)>0 and
            xt.shape[1]==xv.shape[1]>0 and counts.shape==(len(xt),2) and
            np.isfinite(xt).all() and np.isfinite(xv).all() and
            np.isfinite(counts).all() and (counts>=0).all() and
            np.equal(counts,np.floor(counts)).all() and (counts.sum(axis=1)>0).all() and
            (counts.sum(axis=0)>0).all(), "Matriz ou frequencias invalidas")
    labels=np.tile([0,1],len(xt))
    weights=counts.ravel()
    design=np.repeat(xt,2,axis=0)
    mask=weights>0
    model=make_model(params)
    # No sampling of compact class rows: exact full training weights for each tree.
    with threadpool_limits(limits=1):
        model.fit(design[mask],labels[mask],sample_weight=weights[mask])
        raw=model.predict_proba(xv)[:,1]
    require(list(model.classes_)==[0,1] and len(model.estimators_)==N_ESTIMATORS and
            np.isfinite(raw).all() and ((raw>=0)&(raw<=1)).all(), "Floresta invalida")
    total_weight=float(weights.sum())
    for tree in model.estimators_:
        require(math.isclose(float(tree.tree_.weighted_n_node_samples[0]),total_weight,rel_tol=1e-12),
                "Arvore nao utiliza massa total de treino")
        require(tree.get_depth()<=params[0], "Profundidade excedida")
        leaves=tree.tree_.children_left==-1
        require((tree.tree_.weighted_n_node_samples[leaves]>=total_weight*params[1]-1e-8).all(),
                "Massa minima de folha nao respeitada")
    probs=np.clip(raw,EPS,1-EPS)
    stats={"arvores":len(model.estimators_),"profundidade_maxima":max(t.get_depth() for t in model.estimators_),
           "folhas_media":float(np.mean([t.get_n_leaves() for t in model.estimators_])),
           "massa_treino_por_arvore":int(total_weight),
           "probabilidades_extremas_ajustadas":int(np.count_nonzero(raw!=probs))}
    return probs,stats


def log_loss(rows):
    require(bool(rows) and all(type(n0) is int and type(n1) is int and
                n0>=0 and n1>=0 and n0+n1>0 and math.isfinite(prob) and 0<prob<1
                for n0,n1,prob in rows), "Linhas de avaliacao invalidas")
    n=sum(n0+n1 for n0,n1,_ in rows)
    require(min(sum(row[i] for row in rows) for i in (0,1))>0, "Classe ausente na avaliacao")
    return -math.fsum(n0*math.log1p(-prob)+n1*math.log(prob) for n0,n1,prob in rows)/n


def choose(losses):
    require(set(losses)==set(GRID) and all(math.isfinite(v) and v>=0 for v in losses.values()),
            "Grade ou perdas invalidas")
    # Exact tie only: favor lower depth then larger minimum leaf mass.
    return min(GRID,key=lambda v:(losses[v],v[0],-v[1]))


def experiment(x,groups,outer,inner,config,baseline,logistic):
    keys=set(groups); covered=set(); oof=[]; external=[]
    require(set(outer)==keys and set(inner)==set(range(g.EXTERNAL)), "Mapa divergente")
    for i in range(g.EXTERNAL):
        va={k for k in keys if outer[k]==i}; tr=keys-va
        require(not covered&va and set(inner[i])==tr and
                all(j in range(g.INTERNAL) for j in inner[i].values()), "Mapa interno divergente")
        candidates={v:[] for v in GRID}
        details={v:[] for v in GRID}
        audits=[]; seen=set()
        for j in range(g.INTERNAL):
            iv={k for k in tr if inner[i][k]==j}; it=tr-iv
            require(not (it|iv)&va and not iv&seen, "Vazamento interno")
            xt,xv,counts,order,audit=preprocess(x,groups,it,iv,config)
            audits.append({"fold_interno":j,**audit})
            for v in GRID:
                probs,stats=fit_predict(xt,xv,counts,v)
                rows=l.predicted_rows(groups,order,probs)
                candidates[v].extend(rows)
                details[v].append({"fold_interno":j,"log_loss":log_loss(rows),
                                   "registros_validacao":sum(r[0]+r[1] for r in rows),**stats})
            seen.update(iv)
        require(seen==tr, "OOF interno incompleto")
        losses={v:log_loss(rows) for v,rows in candidates.items()}
        for v in GRID:
            expected=sum(z["log_loss"]*z["registros_validacao"] for z in details[v])/g.counts(groups,tr)["registros"]
            require(math.isclose(losses[v],expected,rel_tol=1e-12,abs_tol=1e-12),"Perda interna divergente")
        selected=choose(losses)
        xt,xv,counts,order,audit=preprocess(x,groups,tr,va,config)
        probs,stats=fit_predict(xt,xv,counts,selected)
        rows=l.predicted_rows(groups,order,probs)
        metrics=b.evaluate(rows)
        base_loss=baseline["folds_externos"][i]["metricas"]["log_loss"]
        lr_loss=logistic["folds_externos"][i]["metricas"]["log_loss"]
        external.append({"fold_externo":i,"treino":audit["treino"],"validacao":audit["validacao"],
              "municipios_em_comum":0,"parametros_selecionados":spec(selected),"floresta":stats,
              "busca_interna":[{**spec(v),"log_loss_oof_interno":losses[v],"folds":details[v]} for v in GRID],
              "preprocessamentos_internos":audits,"preprocessamento_externo":audit,
              "metricas":metrics,"erros_municipais":b.municipal_errors(rows),
              "log_loss_baseline":base_loss,"ganho_log_loss_baseline":base_loss-metrics["log_loss"],
              "log_loss_logistica":lr_loss,"ganho_log_loss_logistica":lr_loss-metrics["log_loss"]})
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
    bl=baseline["metricas_oof"]["log_loss"]; lr=logistic["metricas_oof"]["log_loss"]
    return {"configuracao":config,"atributos_propostos":f.CONFIGS[config],
            "folds_externos":external,"metricas_oof":pooled,"resumo_folds_externos":summary,
            "erros_municipais_oof":b.municipal_errors(oof),"oof_municipios":len(oof),"oof_registros":total,
            "log_loss_baseline":bl,"ganho_log_loss_baseline_oof":bl-pooled["log_loss"],
            "log_loss_logistica":lr,"ganho_log_loss_logistica_oof":lr-pooled["log_loss"],
            "classificadores_ajustados":g.EXTERNAL*(g.INTERNAL*len(GRID)+1)}


def fingerprint(root):
    return {**l.fingerprint(root),**{rel:p.sha256(p.safe_path(root,rel)) for rel in CODE}}


def run(root):
    root=Path(root).resolve()
    a.cmd(root,"git","check-ignore","-q","--",b.REPORTS+"/random_forest_2023_verificacao.json")
    before,contract=gate.verify(root)
    code=fingerprint(root)
    baseline=l.baseline_receipt(root,before)
    logistic=logistic_receipt(root,baseline)
    require(contract["configuracoes_candidatas"]==f.CONFIGS==c.configurations() and
            contract["hipotese_principal"]=="B_enriquecida" and
            contract["avaliacao_proposta"]["metrica_primaria"]=="log_loss","Contrato divergente")
    splits=c.read_pinned(root,a.SPLIT,a.SPLIT_SHA)
    a.validate_split(splits,contract)
    reference=audit_logistic(logistic,baseline,splits)
    # All gate/report checks precede access to the one explicitly allowed file.
    groups,x=l.prepare_context(l.read_context(root))
    outer,inner=b.reconcile(groups,splits)
    l.reconcile_baseline(baseline,groups,outer,inner)
    results=[experiment(x,groups,outer,inner,config,baseline,reference[config]) for config in f.CONFIGS]
    require(fingerprint(root)==code and gate.verify(root)==(before,contract) and
            p.sha256(p.safe_path(root,l.BASELINE))==l.BASELINE_SHA and
            p.sha256(p.safe_path(root,LOGISTIC))==LOGISTIC_SHA,"Entradas ou codigo alterados")
    fits=sum(v["classificadores_ajustados"] for v in results)
    return {"status":"ok","run_id":p.RUN_ID,"ano":2023,"estrategia":"retrospectiva_controlada",
            "modelo":"RandomForestClassifier(bootstrap=False)","alvo":"alfabetizado","classe_positiva":1,
            "limiar_fixo":b.THRESHOLD,"metrica_primaria":"log_loss_oof","grade":[spec(v) for v in GRID],
            "n_estimators":N_ESTIMATORS,"bootstrap":False,"max_features":"sqrt","criterion":"gini",
            "class_weight":None,"seed":42,"min_samples_leaf":1,"min_samples_split":2,
            "epsilon_probabilidade":EPS,"pesos":"frequencias_exatas_sem_bootstrap_sem_balanceamento",
            "preprocessamento":"sem_imputacao_snapshot_completo; variancia_zero; sem_escala",
            "configuracao_principal":"B_enriquecida","C_somente_sensibilidade":True,
            "resultados":results,"classificadores_ajustados":fits,"arvores_ajustadas":fits*N_ESTIMATORS,
            "preprocessamentos_ajustados":len(results)*g.EXTERNAL*(g.INTERNAL+1),
            "modelo_final_congelado":False,"modelo_vencedor_selecionado":False,
            "artefato_modelo_persistido":False,"particao_teste_lida":False,"teste_2024_autorizado":False,
            "uso_prospectivo_autorizado":False,"disponibilidade_historica_exata_comprovada":False,
            "features_aprovadas":[],"treino_retrospectivo_autorizado":True,
            "baseline_sha256":l.BASELINE_SHA,"baseline_relatorio":l.BASELINE,
            "logistica_sha256":LOGISTIC_SHA,"logistica_relatorio":LOGISTIC,
            "codigo_sha256":code,"rastreabilidade":before,"falhas":[]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True,choices=[p.RUN_ID])
    parser.parse_args()
    try:
        root=Path.cwd().resolve()
        report=run(root)
        report["data_utc"]=datetime.now(timezone.utc).isoformat()
        folder=p.safe_path(root,b.REPORTS); folder.mkdir(parents=True,exist_ok=True)
        path=folder/f"random_forest_2023_{uuid4().hex}.json"
        payload=json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+"\n"
        with path.open("x",encoding="utf-8") as out:
            out.write(payload)
        for result in report["resultados"]:
            print(f"{result['configuracao']}: log_loss OOF={result['metricas_oof']['log_loss']:.8f} | "
                  f"ganho baseline={result['ganho_log_loss_baseline_oof']:.8f} | "
                  f"ganho logistica={result['ganho_log_loss_logistica_oof']:.8f}")
        print(f"FLORESTA: APROVADA | {report['classificadores_ajustados']} florestas | 2024 bloqueado")
        print("RELATORIO:",path)
        return 0
    except (Exception,KeyboardInterrupt) as exc:
        print("FLORESTA: BLOQUEADA:",exc)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
