"""Associacoes descritivas com o alvo, exclusivamente no desenvolvimento 2023."""
import argparse
import itertools
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from src.analysis.visualize_eda import validate, require, digest, N, M
from src.analysis.correlate_eda import (
    sha256, safe_path, source_paths, group_query, parse_groups,
    reconcile_summaries, normalized, coefficient, weighted_ranks
)

CLASSES = (625382, 877427)


def validate_correlation(c, run_id, expected_hashes, names):
    require(c["run_id"] == run_id and c["status"] == "ok" and c["falhas"] == []
            and c["ano"] == 2023 and c["registros_aluno_ano"] == N
            and c["municipios_representados"] == M
            and c["particao_teste_lida"] is False and c["treino_autorizado"] is False
            and c["alvo_lido"] is False and c["features_aprovadas"] == [],
            "Relatorio de correlacoes ou politica invalida")
    require(c["entradas_sha256"] == expected_hashes and c["atributos"] == names
            and c["atributos_numericos_analisados"] == 24
            and c["pares_por_unidade"] == 276 and c["coeficientes_por_unidade"] == 552,
            "Rastreabilidade de correlacoes divergente")
    expected = set(itertools.combinations(names,2))
    require(set(c["correlacoes"]) == {"aluno_ano","municipio"}, "Unidades divergentes")
    for rows in c["correlacoes"].values():
        require(len(rows) == len(expected) and
                {(r["atributo_a"],r["atributo_b"]) for r in rows} == expected,
                "Pares de correlacoes divergentes")
        require(all(type(r[k]) in (int,float) and math.isfinite(r[k]) and abs(r[k]) <= 1
                    for r in rows for k in ("pearson","spearman")), "Coeficiente invalido")


def target_group_query(names):
    return group_query(names).replace(
        " FROM read_parquet",
        ", count(alfabetizado), count(*) FILTER (WHERE alfabetizado = 0), "
        "count(*) FILTER (WHERE alfabetizado = 1) FROM read_parquet", 1)


def parse_targets(rows, weights, expected=CLASSES):
    zero, one = [], []
    require(len(rows) == len(weights), "Quantidade de grupos divergente")
    for row, w in zip(rows, weights):
        valid, n0, n1 = row[-3:]
        require(type(n0) is int and type(n1) is int and n0 >= 0 and n1 >= 0
                and valid == w and n0+n1 == w, "Alvo nulo ou fora do dominio")
        zero.append(n0)
        one.append(n1)
    require((sum(zero),sum(one)) == expected, "Classes divergentes")
    return zero,one


def descriptive_corr(x,y,weights,rank=False):
    """Retorna None para variancia zero, nunca substitui por zero."""
    if len(set(x)) < 2 or len(set(y)) < 2:
        return None
    if rank:
        x,y = weighted_ranks(x,weights),weighted_ranks(y,weights)
    return coefficient(normalized(x,weights),normalized(y,weights))


def numeric_association(values, zero, one):
    require(len(values)==len(zero)==len(one) and len(values)>0,"Vetores divergentes")
    require(all(type(n) is int and n>=0 for n in zero+one)
            and all(a+b>0 for a,b in zip(zero,one)) and sum(zero)>0 and sum(one)>0, "Classes invalidas")
    x,y,w = [],[],[]
    for v,n0,n1 in zip(values,zero,one):
        for label,weight in ((0,n0),(1,n1)):
            if weight:
                x.append(v)
                y.append(label)
                w.append(weight)
    rates=[a/(a+b) for a,b in zip(one,zero)]
    equal=[1]*len(values)
    m0=math.fsum(v*n for v,n in zip(values,zero))/sum(zero)
    m1=math.fsum(v*n for v,n in zip(values,one))/sum(one)
    return {
        "aluno_ano":{"pearson_ponto_bisserial":descriptive_corr(x,y,w),
                     "spearman_com_alvo_binario":descriptive_corr(x,y,w,True),
                     "media_classe_0":m0,"media_classe_1":m1,
                     "diferenca_media_1_menos_0":m1-m0},
        "municipio":{"pearson_com_taxa":descriptive_corr(values,rates,equal),
                     "spearman_com_taxa":descriptive_corr(values,rates,equal,True)}
    }


def categorical_association(rows, frequencies, expected=CLASSES):
    """Contingencia por categoria e classe; V de Cramer sem p-valor."""
    expected_freq={r["codigo"]:r["registros"] for r in frequencies}
    groups={}
    for code,label,n in rows:
        require(code in expected_freq and label in (0,1) and label is not None
                and type(n) is int and n>0, "Dominio categorico ou alvo invalido")
        counts=groups.setdefault(code,{})
        require(label not in counts,"Celula duplicada")
        counts[label]=n
    require(set(groups)==set(expected_freq), "Categorias divergentes")
    a=[]
    for code in expected_freq:
        n0,n1=groups[code].get(0,0),groups[code].get(1,0)
        total=n0+n1
        require(total == expected_freq[code] and total>0,"Frequencia divergente")
        a.append({"codigo":code,"classe_0":n0,"classe_1":n1,"registros":total,
                  "taxa_alfabetizacao":n1/total})
    require((sum(r["classe_0"] for r in a),sum(r["classe_1"] for r in a))==expected,
            "Classes categoricas divergentes")
    n=sum(expected)
    if len(a)<2 or min(expected)==0:
        v=None
        status="constante_sem_coeficiente"
    else:
        chi=0
        for row in a:
            for i in (0,1):
                exp=row["registros"]*expected[i]/n
                chi+=(row[f"classe_{i}"]-exp)**2/exp
        v=math.sqrt(chi/n)  # min(r-1,c-1)=1 para alvo binario
        require(math.isfinite(v) and v<=1+1e-12,"V invalido")
        v=min(v,1.0)
        status="associacao_descritiva"
    return {"frequencias":a,"v_cramer":v,"status":status}


def run(root,run_id,profile_path,descriptive_path,correlation_path,con):
    raws=[path.read_bytes() for path in (profile_path,descriptive_path,correlation_path)]
    p,d,c=[json.loads(raw) for raw in raws]
    validate(p,d,profile_path.name,digest(raws[0]),run_id)
    parquet,inputs=source_paths(root,run_id,p)
    inputs.update({profile_path:digest(raws[0]),descriptive_path:digest(raws[1])})
    names=[r["atributo"] for r in d["numericas"] if r["aluno_ano"]["validos"]>0]
    require(len(names)==24 and all(r["aluno_ano"]["validos"]==N and r["municipio"]["validos"]==M
            for r in d["numericas"] if r["atributo"] in names),"Completude divergente")
    expected_hashes={path.relative_to(root).as_posix():h for path,h in inputs.items()}
    validate_correlation(c,run_id,expected_hashes,names)
    inputs[correlation_path]=digest(raws[2])
    rows=con.execute(target_group_query(names),[str(parquet)]).fetchall()
    distinct={r["atributo"]:r["aluno_ano"]["distintos"] for r in d["numericas"] if r["atributo"] in names}
    columns,weights=parse_groups([row[:-3] for row in rows],names,distinct=distinct)
    zero,one=parse_targets(rows,weights)
    reconcile_summaries(columns,weights,d)
    nums=[dict(atributo=name,**numeric_association(columns[name],zero,one)) for name in names]
    cats=[]
    require({r["atributo"] for r in d["categoricas"]}=={"cand_serie","cand_rede"},"Categorias inesperadas")
    for r in d["categoricas"]:
        name=r["atributo"]
        sql=f'SELECT "{name}", alfabetizado, count(*) FROM read_parquet(?, hive_partitioning=false) GROUP BY 1,2 ORDER BY 1,2'
        result=categorical_association(con.execute(sql,[str(parquet)]).fetchall(),r["frequencias"])
        cats.append(dict(atributo=name,**result))
    rates=[a/w for a,w in zip(one,weights)]
    require(all(sha256(path)==h for path,h in inputs.items()),"Entrada alterada")
    return {"status":"ok","run_id":run_id,"ano":2023,"registros_aluno_ano":N,
            "municipios_representados":M,"classe_0":sum(zero),"classe_1":sum(one),
            "taxa_alfabetizacao_aluno_ano":sum(one)/N,
            "media_taxas_municipais":math.fsum(rates)/M,
            "municipios_taxa_zero":sum(r==0 for r in rates),"municipios_taxa_um":sum(r==1 for r in rates),
            "atributos_numericos_analisados":24,"atributos_categoricos_analisados":2,
            "atributos_integralmente_nulos_excluidos":1,
            "alvo_lido":True,"particao_teste_lida":False,"treino_autorizado":False,
            "features_aprovadas":[],"falhas":[],"numericas":nums,"categoricas":cats,
            "exclusoes":[r["atributo"] for r in d["numericas"] if r["atributo"] not in names],
            "metodo":{"aluno_ano":"Pearson ponto-bisserial e Spearman com alvo binario, multiplicidade por classe",
                      "municipio":"Pearson e Spearman com taxa municipal, peso unitario",
                      "categoricas":"contingencia com alvo e V de Cramer, sem significancia",
                      "inferencia":"descritiva retrospectiva; sem causalidade, p-valor ou selecao"},
            "entradas_sha256":{path.relative_to(root).as_posix():h for path,h in inputs.items()}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True)
    for name in ("profile","descriptive","correlation"):
        parser.add_argument(f"--{name}-report",type=Path,required=True)
    parser.add_argument("--root",type=Path,default=Path.cwd())
    args=parser.parse_args()
    root=args.root.resolve()
    attempt=uuid4().hex
    start=datetime.now(timezone.utc).isoformat()
    con=None
    try:
        paths=[safe_path(root,path) for path in (args.profile_report,args.descriptive_report,args.correlation_report)]
        require(all(path.suffix==".json" and path.parent==root/"reports/analytics/eda" for path in paths)
                and len(set(paths))==3,"Relatorios fora do escopo")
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
    dest=root/"reports/analytics/eda"/f"associacoes_2023_{attempt}.json"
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
