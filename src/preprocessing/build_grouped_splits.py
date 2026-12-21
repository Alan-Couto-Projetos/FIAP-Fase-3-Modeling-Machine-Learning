"""Etapa 08.1: planejamento aninhado de folds municipais, sem treino ou holdout."""
import argparse
import hashlib
import json
from pathlib import Path

from src.preprocessing import audit_feature_policy as p
from src.preprocessing import build_ml_contract as c

CONTRACT = f"{p.REPORTS}/contrato_modelagem_53d9b21aed0f492d9c9ab54b9581b715.json"
CONTRACT_SHA = "48080be457f28dcf3da1de3c171c7c8eee6ff34fca4080f2f9cbd392f99b16bf"
CLASSES = (625382, 877427)
EXTERNAL = 5
INTERNAL = 3
SEED = 42
# Proposed engineering acceptance limits; no adjustment with the holdout.
MAX_SIZE_REL_DEVIATION = 0.15
MAX_PREVALENCE_ABS_DEVIATION = 0.05

QUERY = """
SELECT ano, id_municipio, COUNT(*) AS n,
       COUNT(*) FILTER (WHERE alfabetizado = 0) AS n0,
       COUNT(*) FILTER (WHERE alfabetizado = 1) AS n1
FROM read_parquet(?, hive_partitioning=false)
GROUP BY ano, id_municipio
"""


def read_groups(path):
    """Only explicit development file, projected by DuckDB; no student identifiers."""
    import duckdb
    con = duckdb.connect(":memory:")
    try:
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        return con.execute(QUERY, [str(path)]).fetchall()
    finally:
        con.close()


def validate_groups(rows, expected_classes=CLASSES, expected_m=p.M):
    result = {}
    for year, municipality, n, n0, n1 in rows:
        p.require(type(year) is int and year == 2023, "Ano fora do desenvolvimento")
        p.require(isinstance(municipality, str) and len(municipality) == 7 and
                  municipality.isascii() and municipality.isdigit() and municipality not in result,
                  "Municipio invalido ou duplicado")
        p.require(all(type(x) is int and x >= 0 for x in (n,n0,n1)) and
                  n > 0 and n0+n1 == n, "Alvo ausente, fora do dominio ou contagem invalida")
        result[municipality] = (n0,n1)
    p.require(len(result) == expected_m and totals(result) == tuple(expected_classes),
              "Cardinalidades ou classes divergentes")
    return result


def totals(groups):
    return tuple(sum(v[i] for v in groups.values()) for i in (0,1))


def tie(seed, key):
    return hashlib.sha256(f"{seed}:{key}".encode("ascii")).hexdigest()


def allocate(groups, k, seed):
    """Largest-first greedy balancing of class counts and total counts.

    Assignment is stable under source row reorder, with seeded hash tie breaks.
    This is not scikit-learn StratifiedGroupKFold; it works with aggregate counts.
    """
    p.require(type(k) is int and k >= 2 and len(groups) >= k, "Grupos insuficientes")
    p.require(all(type(x) is int and x >= 0 for v in groups.values() for x in v)
              and all(len(v)==2 and sum(v)>0 for v in groups.values()), "Contagens invalidas")
    global0,global1 = totals(groups)
    p.require(global0 > 0 and global1 > 0, "Classes insuficientes")
    total = global0+global1
    fold_order = sorted(range(k),key=lambda f:tie(seed,f"fold:{f}"))
    ranks = {f:i for i,f in enumerate(fold_order)}
    # Largest relative class contribution first; total size is second key.
    ordered = sorted(groups, key=lambda key:(
        -max(groups[key][0]/global0,groups[key][1]/global1),
        -sum(groups[key]),tie(seed,key),key))
    buckets = [[0,0,0] for _ in range(k)]
    assignments = {}
    for i,key in enumerate(ordered):
        a,b = groups[key]
        n = a+b
        def score(f):
            x,y,count = buckets[f]
            # Marginal increase in normalized squared load, equivalent to
            # change in squared deviation from equal class/total counts.
            return ((2*x+a)*a/global0**2 + (2*y+b)*b/global1**2
                    + (2*(x+y)+n)*n/total**2, count, ranks[f])
        fold = fold_order[i] if i < k else min(range(k),key=score)
        buckets[fold][0] += a
        buckets[fold][1] += b
        buckets[fold][2] += 1
        assignments[key] = fold
    return assignments


def counts(groups, keys):
    n0 = sum(groups[key][0] for key in keys)
    n1 = sum(groups[key][1] for key in keys)
    n = n0+n1
    return {"municipios":len(keys),"registros":n,"classe_0":n0,"classe_1":n1,
            "prevalencia_classe_1":n1/n if n else None}


def audit_partition(groups, assignment, k, enforce_balance=True):
    p.require(set(assignment) == set(groups) and
              all(type(f) is int and 0 <= f < k for f in assignment.values()),
              "Mapa incompleto, grupo externo ou fold invalido")
    all_keys = set(groups)
    grand = counts(groups,all_keys)
    p.require(grand["registros"] > 0 and grand["classe_0"] > 0 and grand["classe_1"] > 0,
              "Conjunto sem as duas classes")
    result = []
    for f in range(k):
        val = {key for key,v in assignment.items() if v==f}
        train = all_keys-val
        p.require(val and train and not (val & train) and val|train == all_keys,
                  f"Particao invalida: fold {f}")
        v,t = counts(groups,val), counts(groups,train)
        p.require(min(v["classe_0"],v["classe_1"],t["classe_0"],t["classe_1"]) > 0,
                  f"Fold {f} sem as duas classes em treino ou validacao")
        size_diff = abs(v["registros"]/(grand["registros"]/k)-1)
        prevalence_diff = abs(v["prevalencia_classe_1"]-grand["prevalencia_classe_1"])
        good = size_diff <= MAX_SIZE_REL_DEVIATION and prevalence_diff <= MAX_PREVALENCE_ABS_DEVIATION
        if enforce_balance:
            p.require(good,f"Fold {f}: desvio relativo de tamanho={size_diff:.4f}; "
                           f"desvio absoluto de prevalencia={prevalence_diff:.4f}")
        result.append({"fold":f,"treino":t,"validacao":v,"grupos_em_comum":0,
                       "desvio_relativo_tamanho":size_diff,
                       "desvio_absoluto_prevalencia":prevalence_diff,
                       "balanceamento_aprovado":good})
    p.require(sum(r["validacao"]["registros"] for r in result)==grand["registros"] and
              sum(r["validacao"]["classe_0"] for r in result)==grand["classe_0"] and
              sum(r["validacao"]["classe_1"] for r in result)==grand["classe_1"] and
              sum(r["validacao"]["municipios"] for r in result)==grand["municipios"],
              "Particao nao reconciliada")
    return result


def audit_nested(groups, outer, inner):
    outer_summary = audit_partition(groups,outer,EXTERNAL)
    p.require(set(inner)==set(range(EXTERNAL)), "Inventario de folds internos divergente")
    summaries = []
    for f in range(EXTERNAL):
        dev = {g:v for g,v in groups.items() if outer[g]!=f}
        p.require(not any(outer[g]==f for g in inner[f] if g in outer),
                  f"Vazamento da validacao externa no fold interno {f}")
        summaries.append({"fold_externo":f,
                          "folds":audit_partition(dev,inner[f],INTERNAL)})
    return outer_summary,summaries


def build_nested(groups):
    outer = allocate(groups,EXTERNAL,SEED)
    inner = {f:allocate({g:v for g,v in groups.items() if outer[g]!=f},
                        INTERNAL,SEED+f+1) for f in range(EXTERNAL)}
    outer_summary,inner_summary = audit_nested(groups,outer,inner)
    assignments = [{"id_municipio":g,"fold_externo":outer[g],
                    "folds_internos":{str(f):inner[f][g] for f in range(EXTERNAL)
                                      if f!=outer[g]}} for g in sorted(groups)]
    digest = hashlib.sha256(json.dumps(assignments,sort_keys=True,separators=(",",":"),
                                         ensure_ascii=True).encode("ascii")).hexdigest()
    return {"folds_externos":outer_summary,"folds_internos":inner_summary,
            "atribuicoes":assignments,"atribuicoes_sha256":digest}


def validate_contract(actual,fresh):
    copy = dict(actual)
    p.require("data_utc" in copy, "Contrato sem data de publicacao")
    copy.pop("data_utc")
    p.require(copy==fresh, "Contrato diverge da auditoria atual")
    spec=actual["validacao_proposta"]
    p.require((spec["ano_desenvolvimento"],spec["ano_teste_temporal_final"],
               spec["grupo"],spec["folds_externos"],spec["folds_internos"],spec["seed"])
              == (2023,2024,"id_municipio",EXTERNAL,INTERNAL,SEED)
              and spec["grupos_disjuntos"] is True and actual["treino_autorizado"] is False
              and actual["features_aprovadas"]==[], "Politica de divisao divergente")


def run(root):
    # Validate previous artifacts and historical operational paths, but not holdout.
    fresh = c.run(root)
    actual = c.read_pinned(root,CONTRACT,CONTRACT_SHA)
    validate_contract(actual,fresh)
    source = p.safe_path(root,p.TRAIN)
    p.require(p.sha256(source)==p.TRAIN_HASH, "Parquet de 2023 alterado")
    groups = validate_groups(read_groups(source))
    result = build_nested(groups)
    p.require(p.sha256(source)==p.TRAIN_HASH, "Parquet de 2023 alterado durante leitura")
    p.require(c.run(root)==fresh and p.sha256(p.safe_path(root,CONTRACT))==CONTRACT_SHA,
              "Contrato ou arquivos historicos alterados")
    return {**result,"status":"ok","run_id":p.RUN_ID,"ano":2023,
            "estrategia":"retrospectiva_controlada",
            "algoritmo":"greedy_agrupado_balanceamento_contagens_classe_e_total_v1",
            "seed":SEED,"seeds_internas":{str(f):SEED+f+1 for f in range(EXTERNAL)},
            "registros_desenvolvimento":p.N,"municipios_desenvolvimento":p.M,
            "classe_0":CLASSES[0],"classe_1":CLASSES[1],
            "criterios_balanceamento":{"desvio_relativo_tamanho_max":MAX_SIZE_REL_DEVIATION,
                                       "desvio_absoluto_prevalencia_max":MAX_PREVALENCE_ABS_DEVIATION},
            "contrato_sha256":CONTRACT_SHA,
            "entradas_sha256":{**fresh["entradas_sha256"],CONTRACT:CONTRACT_SHA,
                              p.TRAIN:p.TRAIN_HASH},
            "arquivos_operacionais_preservados":29,
            "alvo_lido":True,"escopo_alvo_lido":"somente_contagens_agregadas_municipais_2023",
            "particao_teste_lida":False,"treino_autorizado":False,"features_aprovadas":[],
            "uso_prospectivo_autorizado":False,"disponibilidade_historica_exata_comprovada":False,
            "falhas":[]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True,choices=[p.RUN_ID])
    parser.add_argument("--root",type=Path,default=Path.cwd())
    args=parser.parse_args()
    root=args.root.resolve()
    try:
        report=run(root)
        path=p.write_report(root,"divisoes_agrupadas_2023",report)
        for fold in report["folds_externos"]:
            v=fold["validacao"]
            print(f"FOLD {fold['fold']}: {v['municipios']} municipios | {v['registros']} registros | "
                  f"classe 1: {v['prevalencia_classe_1']:.2%}")
        print("DIVISOES: APROVADAS | 5 externas | 15 internas | treino bloqueado")
        print("RELATORIO:",path)
        return 0
    except (Exception,KeyboardInterrupt) as exc:
        print("DIVISOES: BLOQUEADAS:",exc)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
