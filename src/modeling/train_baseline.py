"""Fit a class-prior reference only on 2023 grouped development folds."""
import argparse
import math
import statistics
from pathlib import Path

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn import metrics

from src.modeling import modeling_gate as gate
from src.preprocessing import audit_feature_policy as p
from src.preprocessing import audit_ml_readiness as a
from src.preprocessing import build_grouped_splits as g
from src.preprocessing import build_ml_contract as c

require=p.require
THRESHOLD=0.5
REPORTS="reports/analytics/modelagem"
CODE_FILES=("src/modeling/modeling_gate.py","src/modeling/train_baseline.py",
            "tests/test_ml_baseline.py","scripts/validar_etapa09_1_2.ps1")


def reconcile(groups,s):
    outer={row["id_municipio"]:row["fold_externo"] for row in s["atribuicoes"]}
    require(len(outer)==len(s["atribuicoes"]) and set(outer)==set(groups),
            "Mapa de municipios incompleto ou duplicado")
    inner={i:{} for i in range(g.EXTERNAL)}
    for row in s["atribuicoes"]:
        require(set(row["folds_internos"])=={str(i) for i in range(g.EXTERNAL)
                                            if i!=row["fold_externo"]},"Mapa interno divergente")
        for k,v in row["folds_internos"].items():
            inner[int(k)][row["id_municipio"]]=v
    ext,inn=g.audit_nested(groups,outer,inner)
    require(ext==s["folds_externos"] and inn==s["folds_internos"],
            "Contagens dos folds divergentes do relatorio aprovado")
    return outer,inner


def fit_prior(count):
    """A constant synthetic design, 2 rows weighted by exact training counts."""
    require(len(count)==2 and all(type(v) is int and v>0 for v in count),
            "Treino deve conter as duas classes")
    model=DummyClassifier(strategy="prior",random_state=42)
    model.fit(np.zeros((2,1)),np.array([0,1]),sample_weight=np.array(count,dtype=float))
    require(list(model.classes_)==[0,1],"Classes do modelo divergentes")
    prob=float(model.predict_proba(np.zeros((1,1)))[0,1])
    require(0<prob<1 and math.isclose(prob,count[1]/sum(count),rel_tol=1e-12),
            "Prior de treinamento divergente")
    return prob


def evaluate(rows):
    """rows = (n0, n1, P(y=1)). Exact record-weighted confusion/loss/ranking."""
    require(bool(rows),"Validacao vazia")
    for n0,n1,prob in rows:
        require(all(type(n) is int and n>=0 for n in (n0,n1)) and n0+n1>0 and
                math.isfinite(prob) and 0<prob<1,"Contagem ou probabilidade invalida")
    n0=sum(r[0] for r in rows); n1=sum(r[1] for r in rows)
    require(n0>0 and n1>0,"Validacao sem as duas classes")
    y=np.tile([0,1],len(rows))
    w=np.array([(r[0],r[1]) for r in rows],dtype=float).ravel()
    proba=np.repeat([r[2] for r in rows],2)
    # Zero-weight rows are dropped; this also matches an expanded dataset.
    mask=w>0; y,w,proba=y[mask],w[mask],proba[mask]
    pred=(proba>=THRESHOLD).astype(int)
    cm=metrics.confusion_matrix(y,pred,labels=[0,1],sample_weight=w)
    output={
        "log_loss":float(metrics.log_loss(y,proba,labels=[0,1],sample_weight=w)),
        "roc_auc":float(metrics.roc_auc_score(y,proba,sample_weight=w)),
        "average_precision":float(metrics.average_precision_score(y,proba,sample_weight=w)),
        "brier":float(metrics.brier_score_loss(y,proba,sample_weight=w)),
        "balanced_accuracy":float(metrics.balanced_accuracy_score(y,pred,sample_weight=w)),
        "f1":float(metrics.f1_score(y,pred,sample_weight=w,zero_division=0)),
        "recall":float(metrics.recall_score(y,pred,sample_weight=w,zero_division=0)),
        "precision":float(metrics.precision_score(y,pred,sample_weight=w,zero_division=0)),
        "accuracy":float(metrics.accuracy_score(y,pred,sample_weight=w)),
        "matriz_confusao":cm.astype(int).tolist(),
        "prevalencia_observada":n1/(n0+n1),
        "probabilidade_media":float(np.average(proba,weights=w)),
    }
    output["gap_calibracao"]=output["probabilidade_media"]-output["prevalencia_observada"]
    require(all(math.isfinite(v) for k,v in output.items() if k!="matriz_confusao"),"Metrica nao finita")
    require(int(cm.sum())==n0+n1,"Confusao nao reconciliada")
    return output


def municipal_errors(rows):
    """Each row is a validation municipality exactly once in its evaluation."""
    obs=np.array([n1/(n0+n1) for n0,n1,_ in rows])
    pred=np.array([prob for _,_,prob in rows])
    w=np.array([n0+n1 for n0,n1,_ in rows],dtype=float)
    err=pred-obs
    return {"municipios":len(rows),"mae_municipios":float(np.mean(abs(err))),
            "rmse_municipios":float(np.sqrt(np.mean(err**2))),
            "mae_ponderado_registros":float(np.average(abs(err),weights=w)),
            "rmse_ponderado_registros":float(np.sqrt(np.average(err**2,weights=w))),
            "erro_medio_municipios":float(np.mean(err)),
            "taxa_observada_quantiles":{str(q):float(np.quantile(obs,q)) for q in (0,.25,.5,.75,1)},
            "taxa_prevista_quantiles":{str(q):float(np.quantile(pred,q)) for q in (0,.25,.5,.75,1)}}


def fold_result(groups,tr,va,fold,inner=None):
    require(bool(tr) and bool(va) and not (tr&va) and (tr|va)<=set(groups),
            "Sobreposicao ou grupo desconhecido")
    train=g.counts(groups,tr); validation=g.counts(groups,va)
    prior=fit_prior((train["classe_0"],train["classe_1"]))
    rows=[(*groups[k],prior) for k in sorted(va)]
    result={"fold_externo":fold,"fold_interno":inner,"treino":train,"validacao":validation,
            "municipios_em_comum":0,"probabilidade_prior_treino":prior,
            "metricas":evaluate(rows),"erros_municipais":municipal_errors(rows)}
    require(math.isclose(result["metricas"]["roc_auc"],.5,abs_tol=1e-12),
            "AUC de um prior constante deve ser 0,5")
    return result,rows


def score(groups,s):
    outer,inner=reconcile(groups,s)
    keys=set(groups); folds=[]; internals=[]; oof=[]; covered=set()
    for i in range(g.EXTERNAL):
        va={m for m in keys if outer[m]==i}; tr=keys-va
        require(not va&covered,"Validacao externa duplicada")
        result,rows=fold_result(groups,tr,va,i)
        folds.append(result); oof.extend(rows); covered.update(va)
        for j in range(g.INTERNAL):
            iv={m for m in tr if inner[i][m]==j}; it=tr-iv
            require(not ((it|iv)&va),"Holdout externo acessado no fold interno")
            result,_=fold_result(groups,it,iv,i,j)
            internals.append(result)
    require(covered==keys and len(oof)==len(keys) and sum(r[0]+r[1] for r in oof)
            ==sum(sum(v) for v in groups.values()),"OOF nao reconciliado")
    pooled=evaluate(oof)
    weighted=sum(r["metricas"]["log_loss"]*r["validacao"]["registros"] for r in folds)
    require(math.isclose(weighted/sum(sum(v) for v in groups.values()),pooled["log_loss"],
                         rel_tol=1e-12),"Log loss OOF divergente")
    names=("log_loss","roc_auc","average_precision","brier","balanced_accuracy","f1","recall","precision","accuracy")
    summary={name:{"media":statistics.mean(r["metricas"][name] for r in folds),
                   "desvio_padrao_amostral":statistics.stdev(r["metricas"][name] for r in folds)}
             for name in names}
    return {"folds_externos":folds,"folds_internos_referencia":internals,
            "metricas_oof":pooled,"resumo_folds_externos":summary,
            "erros_municipais_oof":municipal_errors(oof),
            "oof_registros":sum(r[0]+r[1] for r in oof),"oof_municipios":len(oof),
            "metrica_primaria":"log_loss_oof","roc_auc_oof_aviso":
            "Priors variam entre folds; AUC agrupada pode diferir de 0.5. Comparar tambem AUC por fold."}


def fingerprint(root):
    return {rel:p.sha256(p.safe_path(root,rel)) for rel in CODE_FILES}


def run(root):
    root=Path(root).resolve()
    a.cmd(root,"git","check-ignore","-q","--",REPORTS+"/baseline_2023_verificacao.json")
    before,contract=gate.verify(root)
    code=fingerprint(root)
    require(contract["avaliacao_proposta"]["classificador_referencia"]=="prior_da_classe_no_treino"
            and contract["avaliacao_proposta"]["metrica_primaria"]=="log_loss",
            "Baseline fora do contrato")
    splits=c.read_pinned(root,a.SPLIT,a.SPLIT_SHA)
    a.validate_split(splits,contract)
    source=p.safe_path(root,p.TRAIN)
    require(p.sha256(source)==p.TRAIN_HASH,"Parquet de desenvolvimento alterado")
    # Exact 2023 file and only ano, id_municipio, alfabetizado projected by SQL.
    groups=g.validate_groups(g.read_groups(source))
    results=score(groups,splits)
    require(fingerprint(root)==code and gate.verify(root)==(before,contract),
            "Entradas ou codigo alterados durante a execucao")
    return {**results,"status":"ok","run_id":p.RUN_ID,"ano":2023,
            "estrategia":"retrospectiva_controlada","modelo":"DummyClassifier(strategy=prior)",
            "alvo":"alfabetizado","classe_positiva":1,"limiar_fixo":THRESHOLD,
            "features_utilizadas":[],"preprocessamento":"nao_aplicavel_sem_preditores",
            "hiperparametros_otimizados":False,"classificadores_ajustados":20,
            "modelo_final_congelado":False,"particao_teste_lida":False,
            "teste_2024_autorizado":False,"uso_prospectivo_autorizado":False,
            "treino_retrospectivo_autorizado":True,"artefato_modelo_persistido":False,
            "codigo_baseline_sha256":code,"rastreabilidade":before,"falhas":[]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True,choices=[p.RUN_ID])
    args=parser.parse_args()
    try:
        root=Path.cwd().resolve(); result=run(root)
        # Reports only; no per-student predictions, model files, or Gold changes.
        from datetime import datetime, timezone
        from uuid import uuid4
        import json
        folder=p.safe_path(root,REPORTS); folder.mkdir(parents=True,exist_ok=True)
        path=folder/f"baseline_2023_{uuid4().hex}.json"
        result["data_utc"]=datetime.now(timezone.utc).isoformat()
        with path.open("x",encoding="utf-8") as out:
            json.dump(result,out,indent=2,ensure_ascii=False,allow_nan=False); out.write("\n")
        for row in result["folds_externos"]:
            print(f"FOLD {row['fold_externo']}: prior={row['probabilidade_prior_treino']:.6f} | log_loss={row['metricas']['log_loss']:.8f}")
        print("BASELINE: APROVADO | 5 externos | 15 internos | 2024 bloqueado")
        print("LOG LOSS OOF:",result["metricas_oof"]["log_loss"])
        print("RELATORIO:",path)
        return 0
    except (Exception,KeyboardInterrupt) as exc:
        print("BASELINE: BLOQUEADO:",exc)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
