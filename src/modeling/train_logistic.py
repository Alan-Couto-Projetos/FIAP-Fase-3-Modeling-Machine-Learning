"""09.3: regressao logistica retrospectiva, validação aninhada municipal 2023."""
import argparse
import json
import math
import statistics
import warnings
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from src.modeling import modeling_gate as gate
from src.modeling import train_baseline as b
from src.preprocessing import audit_feature_policy as p
from src.preprocessing import audit_ml_readiness as a
from src.preprocessing import build_grouped_splits as g
from src.preprocessing import build_ml_contract as c
from src.preprocessing import build_experimental_features as f

require = p.require
BASELINE = b.REPORTS + "/baseline_2023_7543a642b51048a8bc63cb6749f595e3.json"
BASELINE_SHA = "72fee1255fb786b757fb33eea71d7a3327128429d1718fa2bf19852f62e93e6c"
GRID = (0.0001, 0.001, 0.01, 0.1, 1.0)
MAX_ITER = 2000
TOL = 1e-8
CODE = ("src/modeling/train_logistic.py", "tests/test_ml_logistic.py",
        "scripts/validar_etapa09_3.ps1")


def query():
    # The names come solely from the approved static contract.
    require(f.CONFIGS == c.configurations(), "Configuracoes divergentes")
    fields = [term for col in f.BASE
              for term in (f'MIN("{col}")', f'MAX("{col}")', f'COUNT("{col}")')]
    return ("SELECT ano, id_municipio, COUNT(*), "
            "COUNT(*) FILTER (WHERE alfabetizado = 0), "
            "COUNT(*) FILTER (WHERE alfabetizado = 1), " + ", ".join(fields) +
            " FROM read_parquet(?, hive_partitioning=false) GROUP BY ano, id_municipio")


def read_context(root):
    source = p.safe_path(root, p.TRAIN)
    require(p.sha256(source) == p.TRAIN_HASH, "Parquet de desenvolvimento alterado")
    import duckdb
    con = duckdb.connect(":memory:")
    try:
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        return con.execute(query(), [str(source)]).fetchall()
    finally:
        con.close()


def prepare_context(rows, expected_classes=g.CLASSES, expected_m=p.M):
    groups = g.validate_groups([r[:5] for r in rows], expected_classes, expected_m)
    context = []
    for row in rows:
        year, key, n, n0, n1 = row[:5]
        require(len(row) == 5 + 3*len(f.BASE), "Projecao inesperada")
        record = {"ano": year, "id_municipio": key, "alfabetizado": int(n1 > 0)}
        for i, col in enumerate(f.BASE):
            lo, hi, valid = row[5+3*i:8+3*i]
            require(type(valid) is int and valid == n and lo is not None and
                    math.isfinite(lo) and math.isfinite(hi) and lo == hi,
                    "Contexto municipal nulo, nao finito ou divergente: " + col)
            if col.startswith("cand_pct_"):
                require(0 <= lo <= 100, "Percentual fora do dominio: " + col)
            record[col] = lo
        context.append(record)
    frame = pd.DataFrame(context, columns=f.KEYS+f.BASE).sort_values("id_municipio").reset_index(drop=True)
    # Representative label satisfies only the old builder's schema check.
    # The builder computes the original deterministic ratios; no labels in X.
    x = f.build(frame)
    x.index = frame.id_municipio
    require(list(x.columns) == f.CONFIGS["C_sensibilidade"] and
            set(x.index) == set(groups) and np.isfinite(x.to_numpy()).all(),
            "Candidatos/derivadas incompletos ou nao finitos")
    return groups, x


def compare_numeric(actual, expected):
    """Exact structure and near-equal floating-point aggregates."""
    if isinstance(expected, dict):
        require(isinstance(actual, dict) and set(actual) == set(expected), "Estrutura divergente")
        for key in expected:
            compare_numeric(actual[key], expected[key])
    elif isinstance(expected, list):
        require(isinstance(actual, list) and len(actual) == len(expected), "Lista divergente")
        for av, ev in zip(actual, expected):
            compare_numeric(av, ev)
    elif isinstance(expected, float):
        require(type(actual) in (float, int) and math.isfinite(actual) and
                math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-12),
                "Valor numerico divergente")
    else:
        require(type(actual) is type(expected) and actual == expected, "Valor divergente")


def baseline_receipt(root, trace):
    report = c.read_pinned(root, BASELINE, BASELINE_SHA)
    p.approved(report)
    require((report["ano"], report["run_id"], report["estrategia"], report["modelo"]) ==
            (2023, p.RUN_ID, "retrospectiva_controlada", "DummyClassifier(strategy=prior)"),
            "Baseline fora do escopo")
    require(report["treino_retrospectivo_autorizado"] is True and
            report["features_utilizadas"] == [] and report["limiar_fixo"] == b.THRESHOLD and
            report["alvo"] == "alfabetizado" and report["classe_positiva"] == 1 and
            report["metrica_primaria"] == "log_loss_oof", "Politica do baseline divergente")
    for key in ("particao_teste_lida", "teste_2024_autorizado", "uso_prospectivo_autorizado",
                "modelo_final_congelado", "hiperparametros_otimizados", "artefato_modelo_persistido"):
        require(report[key] is False, "Politica aberta no baseline: " + key)
    require(report["classificadores_ajustados"] == 20 and
            (report["oof_municipios"], report["oof_registros"]) == (p.M, p.N),
            "Cardinalidade do baseline divergente")
    hashes = report["codigo_baseline_sha256"]
    require(set(hashes) == set(b.CODE_FILES), "Inventario do baseline divergente")
    for rel, digest in hashes.items():
        require(gate.same_text_hash(p.safe_path(root, rel).read_bytes(), digest),
                "Codigo do baseline alterado: " + rel)
    prior = report["rastreabilidade"]
    require(set(prior) == set(trace), "Rastreabilidade divergente")
    for key in trace:
        if key != "codigo_stage08_sha256":
            require(prior[key] == trace[key], "Autorizacao do baseline divergente: " + key)
    # gate.verify already validates the exact Stage 08 code / allowed additive CI.
    old_code = prior["codigo_stage08_sha256"]
    require(set(old_code) == set(trace["codigo_stage08_sha256"]), "Codigo anterior divergente")
    for rel, digest in old_code.items():
        if rel != gate.WORKFLOW:
            require(gate.same_text_hash(p.safe_path(root, rel).read_bytes(), digest),
                    "Codigo anterior alterado: " + rel)
    return report


def reconcile_baseline(report, groups, outer, inner):
    keys = set(groups)
    ext = report["folds_externos"]
    inn = report["folds_internos_referencia"]
    require(len(ext) == g.EXTERNAL and len(inn) == g.EXTERNAL*g.INTERNAL,
            "Baseline sem todos os folds")
    def check(row, tr, va, i, j):
        require((row["fold_externo"], row["fold_interno"], row["municipios_em_comum"]) ==
                (i,j,0) and row["treino"] == g.counts(groups,tr) and
                row["validacao"] == g.counts(groups,va), "Fold do baseline divergente")
        prior = row["treino"]["prevalencia_classe_1"]
        compare_numeric(row["probabilidade_prior_treino"], prior)
        rows = [(*groups[k], prior) for k in sorted(va)]
        compare_numeric(row["metricas"], b.evaluate(rows))
        compare_numeric(row["erros_municipais"], b.municipal_errors(rows))
        return rows
    oof = []
    for i in range(g.EXTERNAL):
        va = {k for k in keys if outer[k] == i}
        tr = keys-va
        oof.extend(check(ext[i], tr, va, i, None))
        for j in range(g.INTERNAL):
            iv = {k for k in tr if inner[i][k] == j}
            check(inn[i*g.INTERNAL+j], tr-iv, iv, i, j)
    compare_numeric(report["metricas_oof"], b.evaluate(oof))
    compare_numeric(report["erros_municipais_oof"], b.municipal_errors(oof))


def preprocess(x, groups, train, validation, config):
    require(config in f.CONFIGS, "Configuracao desconhecida")
    require(bool(train) and bool(validation) and not train & validation and
            (train|validation) <= set(groups) and x.index.is_unique and
            set(x.index) == set(groups), "Grupos divergentes ou sobrepostos")
    cols = f.CONFIGS[config]
    require(x.columns.is_unique and set(cols) <= set(x.columns), "Colunas divergentes")
    tr, va = sorted(train), sorted(validation)
    xt = x.loc[tr, cols].to_numpy(dtype=float)
    xv = x.loc[va, cols].to_numpy(dtype=float)
    counts = np.array([groups[k] for k in tr], dtype=float)
    require(all(type(n) is int and n >= 0 for k in train|validation for n in groups[k]) and
            all(len(groups[k]) == 2 and sum(groups[k]) > 0 for k in train|validation) and
            np.all(counts.sum(axis=0) > 0) and min(g.totals({k:groups[k] for k in va})) > 0,
            "Contagens ou classes invalidas")
    require(np.isfinite(xt).all() and np.isfinite(xv).all(), "Nulos ou infinitos bloqueados")
    # No imputation is necessary for this verified complete snapshot.
    # Positive multiplicities preserve exactly the zero-variance criterion.
    keep = np.any(xt != xt[0], axis=0)
    require(keep.any(), "Todos os atributos constantes no treino")
    scaler = StandardScaler()
    scaler.fit(xt[:,keep], sample_weight=counts.sum(axis=1))
    xt, xv = scaler.transform(xt[:,keep]), scaler.transform(xv[:,keep])
    require(np.isfinite(xt).all() and np.isfinite(xv).all(), "Transformacao nao finita")
    audit = {"atributos_mantidos":[col for col, yes in zip(cols,keep) if yes],
             "atributos_constantes_removidos":[col for col, yes in zip(cols,keep) if not yes],
             "media_treino":scaler.mean_.tolist(), "escala_treino":scaler.scale_.tolist(),
             "imputacao_necessaria":False, "ajuste_exclusivo_treino":True,
             "treino":g.counts(groups,train), "validacao":g.counts(groups,validation)}
    return xt, xv, counts, va, audit


def fit_predict(xt, xv, counts, strength):
    require(strength in GRID, "C fora da grade")
    # Each municipality has at most two class-specific rows, with exact frequency weights.
    y = np.tile([0,1], len(xt))
    w = counts.ravel()
    xx = np.repeat(xt,2,axis=0)
    positive = w > 0
    model = LogisticRegression(C=strength, solver="lbfgs", max_iter=MAX_ITER,
                               tol=TOL, random_state=42, fit_intercept=True)
    with threadpool_limits(limits=1), warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        model.fit(xx[positive], y[positive], sample_weight=w[positive])
        probs = model.predict_proba(xv)[:,1]
    require(list(model.classes_) == [0,1] and int(model.n_iter_.max()) < MAX_ITER and
            np.isfinite(model.coef_).all() and np.isfinite(model.intercept_).all() and
            np.isfinite(probs).all() and ((probs>0)&(probs<1)).all(),
            "Convergencia ou probabilidades invalidas")
    return probs, int(model.n_iter_.max())


def predicted_rows(groups, keys, probs):
    require(len(keys)==len(probs) and len(set(keys))==len(keys), "Predicoes divergentes")
    return [(*groups[k],float(prob)) for k,prob in zip(keys,probs)]


def select_c(losses):
    require(set(losses)==set(GRID) and all(math.isfinite(v) and v>=0 for v in losses.values()),
            "Grade ou perdas invalidas")
    return min(GRID, key=lambda strength: (losses[strength],strength))


def experiment(x, groups, outer, inner, config, baseline):
    keys=set(groups); covered=set(); oof=[]; external=[]
    for i in range(g.EXTERNAL):
        va = {k for k in keys if outer[k]==i}; tr=keys-va
        require(not covered&va, "OOF duplicado")
        inner_seen=set()
        candidate_rows={strength:[] for strength in GRID}
        candidate_details={strength:[] for strength in GRID}
        prep_inner=[]
        for j in range(g.INTERNAL):
            iv={k for k in tr if inner[i][k]==j}; it=tr-iv
            require(not ((it|iv)&va) and not (iv&inner_seen), "Vazamento interno")
            xt,xv,counts,ordered,audit=preprocess(x,groups,it,iv,config)
            prep_inner.append({"fold_interno":j, **audit})
            for strength in GRID:
                probs,n_iter=fit_predict(xt,xv,counts,strength)
                rows=predicted_rows(groups,ordered,probs)
                candidate_rows[strength].extend(rows)
                candidate_details[strength].append({"fold_interno":j,
                    "log_loss":b.evaluate(rows)["log_loss"],"n_iter":n_iter,
                    "registros_validacao":sum(r[0]+r[1] for r in rows)})
            inner_seen.update(iv)
        require(inner_seen==tr, "Cobertura interna incompleta")
        losses={strength:b.evaluate(candidate_rows[strength])["log_loss"] for strength in GRID}
        selected=select_c(losses)
        # Only after C has been chosen, fit a fresh transformation/model using all outer training groups.
        xt,xv,counts,ordered,audit=preprocess(x,groups,tr,va,config)
        probs,n_iter=fit_predict(xt,xv,counts,selected)
        rows=predicted_rows(groups,ordered,probs)
        metrics=b.evaluate(rows)
        reference=baseline["folds_externos"][i]["metricas"]["log_loss"]
        external.append({"fold_externo":i,"treino":audit["treino"],"validacao":audit["validacao"],
            "municipios_em_comum":0, "C_selecionado":selected,"n_iter":n_iter,
            "busca_interna":[{"C":strength,"log_loss_oof_interno":losses[strength],
                             "folds":candidate_details[strength]} for strength in GRID],
            "preprocessamentos_internos":prep_inner,"preprocessamento_externo":audit,
            "metricas":metrics,"erros_municipais":b.municipal_errors(rows),
            "log_loss_baseline":reference,"ganho_log_loss":reference-metrics["log_loss"]})
        oof.extend(rows); covered.update(va)
    n=sum(sum(v) for v in groups.values())
    require(covered==keys and len(oof)==len(keys) and sum(r[0]+r[1] for r in oof)==n and
            tuple(sum(row[i] for row in oof) for i in (0,1))==g.totals(groups),
            "OOF nao reconciliado")
    pooled=b.evaluate(oof)
    weighted=sum(r["metricas"]["log_loss"]*r["validacao"]["registros"] for r in external)/n
    require(math.isclose(weighted,pooled["log_loss"],rel_tol=1e-12), "Log loss OOF divergente")
    names=("log_loss","roc_auc","average_precision","brier","balanced_accuracy","f1","recall","precision","accuracy")
    summary={name:{"media":statistics.mean(r["metricas"][name] for r in external),
                   "desvio_padrao_amostral":statistics.stdev(r["metricas"][name] for r in external)}
             for name in names}
    return {"configuracao":config,"atributos_propostos":f.CONFIGS[config],
            "folds_externos":external,"metricas_oof":pooled,"resumo_folds_externos":summary,
            "erros_municipais_oof":b.municipal_errors(oof),"oof_municipios":len(oof),
            "oof_registros":n,"log_loss_baseline":baseline["metricas_oof"]["log_loss"],
            "ganho_log_loss_oof":baseline["metricas_oof"]["log_loss"]-pooled["log_loss"],
            "classificadores_ajustados":g.EXTERNAL*(g.INTERNAL*len(GRID)+1)}


def fingerprint(root):
    return {rel:p.sha256(p.safe_path(root,rel)) for rel in (*CODE,*b.CODE_FILES)}


def run(root):
    root=Path(root).resolve()
    a.cmd(root,"git","check-ignore","-q","--",b.REPORTS+"/logistica_2023_verificacao.json")
    before,contract=gate.verify(root)
    code=fingerprint(root)
    baseline=baseline_receipt(root,before)
    require(contract["configuracoes_candidatas"]==f.CONFIGS==c.configurations() and
            contract["hipotese_principal"]=="B_enriquecida" and
            contract["avaliacao_proposta"]["metrica_primaria"]=="log_loss", "Contrato divergente")
    splits=c.read_pinned(root,a.SPLIT,a.SPLIT_SHA)
    a.validate_split(splits,contract)
    # Explicit 2023 only; all checks above precede the projected read.
    groups,x=prepare_context(read_context(root))
    outer,inner=b.reconcile(groups,splits)
    reconcile_baseline(baseline,groups,outer,inner)
    results=[]
    for config in f.CONFIGS:
        result=experiment(x,groups,outer,inner,config,baseline)
        results.append(result)
        print(f"{config}: log_loss OOF={result['metricas_oof']['log_loss']:.8f} | "
              f"ganho={result['ganho_log_loss_oof']:.8f}")
    require(fingerprint(root)==code and gate.verify(root)==(before,contract) and
            p.sha256(p.safe_path(root,BASELINE))==BASELINE_SHA,
            "Entradas ou codigo alterados durante a execucao")
    return {"status":"ok","run_id":p.RUN_ID,"ano":2023,"estrategia":"retrospectiva_controlada",
            "modelo":"LogisticRegression(L2, lbfgs)","alvo":"alfabetizado","classe_positiva":1,
            "limiar_fixo":b.THRESHOLD,"metrica_primaria":"log_loss_oof",
            "grade_C":list(GRID),"max_iter":MAX_ITER,"tol":TOL,"seed":42,
            "pesos":"frequencias_exatas_de_classes_por_municipio_sem_balanceamento",
            "preprocessamento":"sem_imputacao_snapshot_completo; variancia_zero; escala_ponderada_treino",
            "configuracao_principal":"B_enriquecida","C_somente_sensibilidade":True,
            "resultados":results,"classificadores_ajustados":sum(r["classificadores_ajustados"] for r in results),
            "preprocessamentos_ajustados":len(results)*g.EXTERNAL*(g.INTERNAL+1),
            "modelo_final_congelado":False,"modelo_vencedor_selecionado":False,
            "artefato_modelo_persistido":False,"particao_teste_lida":False,
            "teste_2024_autorizado":False,"uso_prospectivo_autorizado":False,
            "disponibilidade_historica_exata_comprovada":False,"features_aprovadas":[],
            "treino_retrospectivo_autorizado":True,"baseline_sha256":BASELINE_SHA,
            "baseline_relatorio":BASELINE,"codigo_sha256":code,"rastreabilidade":before,"falhas":[]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True,choices=[p.RUN_ID])
    parser.parse_args()
    try:
        root=Path.cwd().resolve()
        report=run(root)
        report["data_utc"]=datetime.now(timezone.utc).isoformat()
        folder=p.safe_path(root,b.REPORTS); folder.mkdir(parents=True,exist_ok=True)
        path=folder/f"logistica_2023_{uuid4().hex}.json"
        payload=json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+"\n"
        with path.open("x",encoding="utf-8") as out:
            out.write(payload)
        print("LOGISTICA: APROVADA | 3 configuracoes | 240 classificadores | 2024 bloqueado")
        print("RELATORIO:", path)
        return 0
    except (Exception,KeyboardInterrupt) as exc:
        print("LOGISTICA: BLOQUEADA:",exc)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
