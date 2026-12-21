"""10.3: single, explicit retrospective temporal assessment; never fit."""
import argparse
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import joblib
import numpy as np
import pandas as pd

from src.modeling import freeze_forest as z
from src.preprocessing import build_experimental_features as f

p, a, c, b, g, l, gate = z.p, z.a, z.c, z.b, z.g, z.l, z.gate
require = p.require
FOLDER = b.REPORTS + "/congelamento_2023_076e4efac3c64ead9389b1acf70fa1db"
MANIFEST = FOLDER + "/manifest.json"
MANIFEST_SHA = "26adc7f2832fbd4399aa3ea9992fb8b23f20b648b632fb94ed1467f49db488b9"
MODEL = FOLDER + "/modelo.joblib"
MODEL_SHA = "07540067a257533d708e590dedfe1a91be0933980fde2ef030674ecc4d211fa5"
HOLDOUT = p.TRAIN.replace("ano=2023", "ano=2024")
PART = "gold_ml_alunos/ano=2024/data.parquet"
CLASSES = (744733, 1107119)
CONFIG = "B_enriquecida"
THRESHOLD = .6
PRIOR = g.CLASSES[1] / sum(g.CLASSES)
TOKEN = "AUTORIZO_AVALIACAO_RETROSPECTIVA_2024"
ATTEMPT = b.REPORTS + "/avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db"
PROTOCOL = {"ano_teste":2024,"metrica_primaria":"log_loss","classe_positiva":1,
            "sem_reajuste":True,"baseline":"prior de 2023","avaliacao_municipal":True,
            "autorizacao_explicita_necessaria":True}


def validate_manifest(r):
    require(r["status"] == "ok" and r["ano"] == 2023 and r["configuracao"] == CONFIG
            and r["registros"] == p.N and r["municipios"] == p.M, "Escopo congelado divergente")
    require(r["modelo_final_congelado"] is True and
            all(r[k] is False for k in ("particao_teste_lida","teste_2024_autorizado","uso_prospectivo_autorizado")),
            "Estado do congelamento divergente")
    require(r["modelo_relativo"] == MODEL and r["modelo_sha256"] == MODEL_SHA
            and r["otimizacao_sha256"] == z.SHA and r["limiar"] == THRESHOLD
            and r["parametros"] == z.rf.spec(z.PARAMS) and r["protocolo"] == PROTOCOL,
            "Protocolo ou artefato divergente")
    require((r["florestas"],r["arvores"],r["calibradores"]) == (6,384,1)
            and math.isfinite(r["calibracao_coef"]) and math.isfinite(r["calibracao_intercept"]),
            "Estatisticas do congelamento divergentes")


def holdout_metadata(ml):
    """Only inspect already pinned JSON, never open the holdout here."""
    p.approved(ml)
    p.closed(ml["politica_ml"])
    require(ml["publicado"] is True and ml["run_id_contextos"] == p.RUN_ID, "Gold divergente")
    parts = [v for v in ml["particoes"] if v["ano"] == 2024]
    require(len(parts) == 1, "Inventario do holdout invalido")
    v = parts[0]
    require(v["arquivo"] == PART and (v["classe_0"],v["classe_1"],v["linhas"]) ==
            (*CLASSES,sum(CLASSES)) and re.fullmatch("[0-9a-f]{64}",v["sha256"]) is not None,
            "Metadados do holdout divergentes")
    return v["sha256"]


def preflight(root):
    # Validate manifest and model first; no holdout path I/O.
    r = c.read_pinned(root, MANIFEST, MANIFEST_SHA)
    validate_manifest(r)
    a.cmd(root,"git","merge-base","--is-ancestor","73d2946","HEAD")
    trace, contract = gate.verify(root)
    require(trace == r["rastreabilidade"], "Rastreabilidade do congelamento divergente")
    require(contract["configuracoes_candidatas"] == f.CONFIGS, "Contrato divergente")
    require(set(r["codigo_sha256"]) == {"src/modeling/freeze_forest.py","src/modeling/optimize_forest.py"},
            "Inventario do congelamento divergente")
    prior = c.read_pinned(root,z.RECEIPT,z.SHA)
    z.validate(prior)
    audit = c.read_pinned(root,z.o.RECEIPT,z.o.SHA)
    p.approved(audit)
    require(audit["rastreabilidade"] == trace,"Auditoria de 2023 divergente")
    for rel,digest in {**audit["codigo_sha256"],**r["codigo_sha256"]}.items():
        require(gate.same_text_hash(p.safe_path(root,rel).read_bytes(),digest),"Codigo alterado: "+rel)
    for rel,digest in z.o.audit.PINS.items():
        c.read_pinned(root,rel,digest)
    require(p.sha256(p.safe_path(root,MODEL)) == MODEL_SHA,"Modelo alterado")
    digest = holdout_metadata(c.read_pinned(root,p.ML,p.PINNED[p.ML]))
    return r, trace, digest


def validate_bundle(bundle, r):
    require(set(bundle) == {"preprocessor","model","calibrator","features","threshold"}
            and bundle["features"] == f.CONFIGS[CONFIG] and bundle["threshold"] == THRESHOLD,
            "Bundle divergente")
    model, cal = bundle["model"], bundle["calibrator"]
    params = model.get_params()
    require(all(params[k] == v for k,v in dict(z.rf.spec(z.PARAMS),n_estimators=64,
            bootstrap=False,max_features="sqrt",random_state=42,n_jobs=1).items())
            and len(model.estimators_) == 64 and list(model.classes_) == [0,1]
            and list(cal.classes_) == [0,1], "Modelo ou classes divergentes")
    require(float(cal.coef_[0,0]) == r["calibracao_coef"] and
            float(cal.intercept_[0]) == r["calibracao_intercept"], "Calibrador divergente")
    prep = bundle["preprocessor"].named_steps["numeric"]
    require(list(prep.feature_names_in_) == f.CONFIGS[CONFIG] and
            list(prep.named_transformers_["values"].named_steps) == ["imputer","constant"],
            "Preprocessamento divergente")


def prepare_context(rows, expected_classes=CLASSES):
    """Same municipal constant/ratio contract as 2023, explicit 2024."""
    groups, records = {}, []
    for row in rows:
        require(len(row) == 5+3*len(f.BASE),"Projecao divergente")
        year,key,n,n0,n1 = row[:5]
        require(type(year) is int and year == 2024,"Ano invalido")
        require(isinstance(key,str) and re.fullmatch("[0-9]{7}",key) and key not in groups,
                "Municipio invalido ou duplicado")
        require(all(type(v) is int and v >= 0 for v in (n,n0,n1)) and n>0 and n0+n1==n,
                "Alvo invalido")
        groups[key] = (n0,n1)
        record = {}
        for i,col in enumerate(f.BASE):
            lo,hi,valid = row[5+3*i:8+3*i]
            # Null support is the original frozen train-only imputer. Partial
            # nulls imply a context conflict, not an imputation opportunity.
            require(type(valid) is int and valid in (0,n),"Contexto parcialmente nulo")
            if valid == 0:
                require(lo is None and hi is None,"Contexto nulo inconsistente")
                record[col] = np.nan
            else:
                require(lo is not None and hi is not None and math.isfinite(lo)
                        and math.isfinite(hi) and lo == hi and lo >= 0,
                        "Contexto invalido: "+col)
                if col.startswith("cand_pct_"):
                    require(lo <= 100,"Percentual invalido")
                record[col] = float(lo)
        records.append(record)
    require(bool(groups) and g.totals(groups) == tuple(expected_classes),"Classes divergentes")
    x = pd.DataFrame(records,index=list(groups),columns=f.BASE).sort_index()
    for name in f.CONFIGS[CONFIG][len(f.BASE):]:
        num,den = f.FORMULAS[name]
        x[name] = x[num]/x[den].where(x[den]>0)
        if "participacao" in name:
            require(not (x[name]>1).any(),"Proporcao invalida")
    require(list(x.columns) == f.CONFIGS[CONFIG] and not np.isinf(x.to_numpy()).any(),
            "Features divergentes")
    return groups,x


def read_rows(path):
    import duckdb
    con = duckdb.connect(":memory:")
    try:
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        return con.execute(l.query(),[str(path)]).fetchall()
    finally:
        con.close()


def score(groups,x,bundle):
    require(set(groups) == set(x.index) and x.index.is_unique,"Cobertura divergente")
    probs = z.probabilities(bundle,x)
    require(len(probs)==len(x) and np.isfinite(probs).all() and
            ((probs>0)&(probs<1)).all(),"Probabilidades invalidas")
    rows = [(*groups[k],float(v)) for k,v in zip(x.index,probs)]
    base = [(*groups[k],PRIOR) for k in x.index]
    result = {}
    for name, data in (("modelo",rows),("baseline",base)):
        result[name] = {"metricas_limiar_050":b.evaluate(data),
                        "limiar_congelado_060":z.o.threshold_metrics(data,THRESHOLD),
                        "erros_municipais":b.municipal_errors(data)}
    result["ganho_log_loss"] = (result["baseline"]["metricas_limiar_050"]["log_loss"]-
                                 result["modelo"]["metricas_limiar_050"]["log_loss"])
    result["nulos_municipais"] = {k:int(v) for k,v in x.isna().sum().items()}
    return result


def write_json(path,obj):
    with path.open("x",encoding="utf-8") as stream:
        json.dump(obj,stream,indent=2,allow_nan=False)
        stream.write("\n")


def preflight_receipt(root, trace, digest):
    path = p.safe_path(root,b.REPORTS+"/preflight_temporal_2024_"+uuid4().hex+".json")
    a.cmd(root,"git","check-ignore","-q","--",path.relative_to(root).as_posix())
    write_json(path,{"status":"ok","run_id":p.RUN_ID,"ano_desenvolvimento":2023,
        "ano_teste":2024,"particao_teste_lida":False,"teste_2024_autorizado":False,
        "uso_prospectivo_autorizado":False,"modelos_ajustados":0,
        "modelo_sha256":MODEL_SHA,"manifesto_congelamento_sha256":MANIFEST_SHA,
        "holdout_sha256_esperado_metadados":digest,
        "arquivos_operacionais_preservados":len(trace["operacionais_sha256"]),
        "configuracao":CONFIG,"limiar":THRESHOLD,"falhas":[]})
    return path


def run(root, authorization=None):
    require(authorization is None or authorization == TOKEN,"Autorizacao invalida")
    root = Path(root).resolve()
    r, trace, digest = preflight(root)
    if authorization is None:
        path = preflight_receipt(root,trace,digest)
        print("PREFLIGHT APROVADO | HOLDOUT ANALITICO 2024 NAO LIDO | SEM TREINO")
        print("RELATORIO:",path)
        return None
    # Only the local trusted, checksum-pinned joblib is loaded.
    bundle = joblib.load(p.safe_path(root,MODEL))
    validate_bundle(bundle,r)
    dest = p.safe_path(root,ATTEMPT)
    a.cmd(root,"git","check-ignore","-q","--",(dest/"manifest.json").relative_to(root).as_posix())
    # Exclusive attempt directory, intentionally retained even on failure.
    dest.mkdir(exist_ok=False)
    write_json(dest/"inicio.json",{"autorizacao_explicita_declarada":True,
        "inicio_utc":datetime.now(timezone.utc).isoformat(),"modelo_sha256":MODEL_SHA,
        "holdout_sha256_esperado":digest,"manifesto_congelamento_sha256":MANIFEST_SHA})
    source = p.safe_path(root,HOLDOUT)
    require(p.sha256(source)==digest,"Holdout alterado")
    groups,x = prepare_context(read_rows(source))
    result = score(groups,x,bundle)
    require(gate.verify(root)[0] == trace and p.sha256(source)==digest and
            p.sha256(p.safe_path(root,MODEL))==MODEL_SHA and
            p.sha256(p.safe_path(root,MANIFEST))==MANIFEST_SHA,"Entradas modificadas")
    result.update(status="ok",ano=2024,ano_treino=2023,run_id=p.RUN_ID,
        estrategia="retrospectiva_controlada",configuracao=CONFIG,limiar=THRESHOLD,
        classe_0=CLASSES[0],classe_1=CLASSES[1],registros=sum(CLASSES),
        municipios=len(groups),prior_2023=PRIOR,metrica_primaria="log_loss",
        teste_2024_autorizado=True,particao_teste_lida=True,
        modelos_ajustados=0,preprocessamentos_ajustados=0,calibradores_ajustados=0,
        uso_prospectivo_autorizado=False,arquivos_operacionais_preservados=len(trace["operacionais_sha256"]),
        modelo_sha256=MODEL_SHA,congelamento_sha256=MANIFEST_SHA,holdout_sha256=digest,
        codigo_sha256=p.sha256(p.safe_path(root,"src/modeling/evaluate_holdout.py")),
        fim_utc=datetime.now(timezone.utc).isoformat(),falhas=[])
    write_json(dest/"manifest.json",result)
    print("AVALIACAO TEMPORAL CONCLUIDA | SEM REAJUSTE")
    print("LOG LOSS:",result["modelo"]["metricas_limiar_050"]["log_loss"])
    print("GANHO BASELINE:",result["ganho_log_loss"])
    print("RELATORIO:",dest/"manifest.json")
    return result


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--autorizar-2024",choices=[TOKEN])
    args=parser.parse_args()
    run(Path.cwd(),args.autorizar_2024)
