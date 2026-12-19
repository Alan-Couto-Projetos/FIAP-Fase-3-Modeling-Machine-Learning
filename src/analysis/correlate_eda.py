"""Correlacoes descritivas de 2023, sem alvo, treino ou acesso a 2024."""
import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from src.analysis.visualize_eda import validate, require, digest, N, M


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_path(root, path):
    candidate = (root / path).resolve()
    require(candidate.is_relative_to(root), "Entrada fora da raiz")
    return candidate


def source_paths(root, run_id, profile):
    require(len(run_id) == 32 and all(c in "0123456789abcdef" for c in run_id),
            "Run ID invalido")
    prefix = f"data/gold_analitica/ml/runs/{run_id}"
    parquet = f"{prefix}/gold_ml_alunos/ano=2023/data.parquet"
    manifest = f"{prefix}/manifest.json"
    refs = profile["entradas_sha256"]
    audit = [k for k in refs if k.startswith("reports/analytics/gold_analitica/manifesto_integrado_")
             and k.endswith(".json") and Path(k).parent.as_posix() == "reports/analytics/gold_analitica"]
    require(len(audit) == 1 and set(refs) == {parquet, manifest, audit[0]}, "Inventario de entradas invalido")
    inputs = {}
    for key, h in refs.items():
        path = safe_path(root, Path(key))
        require(path == root / Path(key) and path.is_file(), "Entrada redirecionada ou ausente")
        require(sha256(path) == h, "Hash de entrada divergente")
        inputs[path] = h
    return root / parquet, inputs


def weighted_ranks(values, weights):
    """Ranks medios na amostra expandida; empates recebem o mesmo rank."""
    require(len(values) == len(weights) and bool(values), "Rank sem dados")
    require(all(type(w) is int and w > 0 for w in weights), "Peso invalido")
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0] * len(values)
    before = 0
    a = 0
    while a < len(order):
        b = a + 1
        while b < len(order) and values[order[b]] == values[order[a]]:
            b += 1
        group = order[a:b]
        weight = sum(weights[i] for i in group)
        rank = before + (weight + 1) / 2
        for i in group:
            ranks[i] = rank
        before += weight
        a = b
    return ranks


def normalized(values, weights):
    require(len(values) == len(weights) and bool(values), "Vetor invalido")
    require(all(type(w) is int and w > 0 for w in weights), "Peso invalido")
    require(all(type(v) in (int,float) and math.isfinite(v) for v in values), "Valor invalido")
    mean = math.fsum(v*w for v,w in zip(values,weights))/sum(weights)
    centered = [(v-mean)*math.sqrt(w) for v,w in zip(values,weights)]
    norm = math.sqrt(math.fsum(v*v for v in centered))
    require(norm > 0 and math.isfinite(norm), "Variancia nula ou invalida")
    return [v/norm for v in centered]


def coefficient(x, y):
    result = math.fsum(a*b for a,b in zip(x,y))
    require(math.isfinite(result) and abs(result) <= 1+1e-12, "Coeficiente invalido")
    return max(-1.0,min(1.0,result))


def compute_pairs(columns, weights):
    names = list(columns)
    pearson = {k: normalized(v,weights) for k,v in columns.items()}
    spearman = {k: normalized(weighted_ranks(v,weights),weights) for k,v in columns.items()}
    rows = []
    for i, a in enumerate(names):
        for b in names[i+1:]:
            rows.append({"atributo_a":a,"atributo_b":b,
                         "pearson":coefficient(pearson[a],pearson[b]),
                         "spearman":coefficient(spearman[a],spearman[b])})
    return rows


def group_query(names):
    # Nomes validados pelo contrato anterior: cand_[a-z0-9_]+.
    import re
    require(len(names) == len(set(names)) and all(re.fullmatch(r"cand_[a-z0-9_]+", n) for n in names),
            "Identificador invalido")
    fields = ", ".join(f'min("{n}"), max("{n}"), count("{n}")' for n in names)
    require(bool(fields), "Sem candidatos")
    return ("SELECT id_municipio, count(*), min(ano), max(ano), count(ano), "
            + fields + " FROM read_parquet(?, hive_partitioning=false)"
            + " GROUP BY id_municipio ORDER BY id_municipio")


def parse_groups(rows, names, expected_records=N, expected_municipios=M, distinct=None):
    require(len(rows) == expected_municipios, "Municipios divergentes")
    weights, columns, municipalities = [], {n:[] for n in names}, set()
    for row in rows:
        mid, n, lo, hi, valid_year = row[:5]
        require(mid is not None and str(mid).strip() and mid not in municipalities, "Municipio invalido")
        municipalities.add(mid)
        require(type(n) is int and n > 0 and lo == hi == 2023 and valid_year == n,
                "Particao temporal invalida")
        weights.append(n)
        require(len(row) == 5+3*len(names), "Schema de agregacao divergente")
        for i, name in enumerate(names):
            minimum,maximum,valid = row[5+3*i:8+3*i]
            require(valid == n and minimum == maximum and type(minimum) in (int,float)
                    and math.isfinite(minimum), f"Contexto municipal conflitante: {name}")
            columns[name].append(minimum)
    require(sum(weights) == expected_records, "Cardinalidade divergente")
    if distinct is not None:
        require(all(len(set(columns[n])) == distinct[n] for n in names), "Dominio divergente")
    return columns, weights


def reconcile_summaries(columns, weights, descriptive):
    for item in descriptive["numericas"]:
        name = item["atributo"]
        if name not in columns:
            continue
        v = columns[name]
        for unit, w in (("aluno_ano",weights),("municipio",[1]*len(weights))):
            s = item[unit]
            mean = math.fsum(a*b for a,b in zip(v,w))/sum(w)
            require(min(v) == s["minimo"] and max(v) == s["maximo"]
                    and math.isclose(mean,s["media"],rel_tol=1e-10,abs_tol=1e-9),
                    f"Resumo anterior divergente: {name}/{unit}")


def run(root, run_id, profile_path, descriptive_path, con):
    raw_p, raw_d = profile_path.read_bytes(), descriptive_path.read_bytes()
    p,d = json.loads(raw_p),json.loads(raw_d)
    validate(p,d,profile_path.name,digest(raw_p),run_id)
    parquet, inputs = source_paths(root,run_id,p)
    inputs.update({profile_path:digest(raw_p),descriptive_path:digest(raw_d)})
    nums = d["numericas"]
    names = [r["atributo"] for r in nums if r["aluno_ano"]["validos"] > 0]
    require(len(names)==24 and all(r["aluno_ano"]["validos"]==N and r["municipio"]["validos"]==M
                for r in nums if r["atributo"] in names), "Completude divergente")
    distinct = {r["atributo"]:r["aluno_ano"]["distintos"] for r in nums if r["atributo"] in names}
    rows = con.execute(group_query(names), [str(parquet)]).fetchall()
    columns, weights = parse_groups(rows,names,distinct=distinct)
    reconcile_summaries(columns,weights,d)
    results = {"aluno_ano":compute_pairs(columns,weights),"municipio":compute_pairs(columns,[1]*M)}
    require(all(len(v)==276 for v in results.values()),"Quantidade de pares divergente")
    require(all(sha256(path)==h for path,h in inputs.items()),"Entrada alterada")
    return {"status":"ok","run_id":run_id,"ano":2023,"registros_aluno_ano":N,
            "municipios_representados":M,"atributos_numericos_analisados":24,
            "pares_por_unidade":276,"coeficientes_por_unidade":552,
            "particao_teste_lida":False,"treino_autorizado":False,"features_aprovadas":[],
            "alvo_lido":False,"falhas":[],"atributos":names,
            "exclusoes":[{"atributo":r["atributo"],"motivo":"integralmente_nula"}
                        for r in nums if r["atributo"] not in names]+
                       [{"atributo":r["atributo"],"motivo":"categorica"}
                        for r in d["categoricas"]],
            "metodo":{"pearson":"correlacao linear ponderada","spearman":"rank medio ponderado por multiplicidade",
                      "aluno_ano":"peso igual ao numero de registros elegiveis do municipio",
                      "municipio":"peso igual por municipio representado",
                      "inferencia":"nenhum teste de hipotese ou p-valor; associacao descritiva"},
            "correlacoes":results,
            "entradas_sha256":{path.relative_to(root).as_posix():h for path,h in inputs.items()}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--profile-report",type=Path,required=True)
    parser.add_argument("--descriptive-report",type=Path,required=True)
    parser.add_argument("--root",type=Path,default=Path.cwd())
    args=parser.parse_args()
    root=args.root.resolve()
    start=datetime.now(timezone.utc).isoformat()
    attempt=uuid4().hex
    con=None
    try:
        paths=[safe_path(root,p) for p in (args.profile_report,args.descriptive_report)]
        require(all(path.suffix==".json" and path.parent==root/"reports/analytics/eda" for path in paths),
                "Relatorios fora do escopo")
        import duckdb
        con=duckdb.connect(":memory:")
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        report=run(root,args.run_id,*paths,con)
    except (Exception,KeyboardInterrupt) as exc:
        report={"status":"bloqueado","run_id":args.run_id,
                "falhas":[{"tipo":type(exc).__name__,"mensagem":str(exc)}]}
    finally:
        if con is not None:
            con.close()
    report.update(tentativa=attempt,inicio_utc=start,fim_utc=datetime.now(timezone.utc).isoformat())
    dest=root/"reports/analytics/eda"/f"correlacoes_2023_{attempt}.json"
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open("x",encoding="utf-8") as stream:
        json.dump(report,stream,indent=2,ensure_ascii=True,allow_nan=False)
        stream.write("\n")
    print("STATUS:",report["status"])
    print("FALHAS:",report["falhas"])
    print("RELATORIO:",dest)
    return 0 if report["status"]=="ok" else 1


if __name__=="__main__":
    raise SystemExit(main())
