"""Conditional goal scenarios from historical municipal-network aggregates; no ML inference."""
import csv
import hashlib
import html
import json
import math
import re
import subprocess
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

FOLDER="reports/analytics/modelagem/agrupamento_territorial_2023_349f9200fcf14d94a522cb1bfec32b00"
PIN="5af797e1a1711452bfa5e35ba99784f2943812eb901b99fd1314e92e1b410f18"
COMMIT="c4766ae"
SOURCE="data/silver/meta_alfabetizacao_municipio/meta_alfabetizacao_municipio.csv"
YEARS=tuple(range(2025,2031))
SCENARIOS=(("estagnacao",Decimal(0)),("incremento_2pp",Decimal(2)),("incremento_4pp",Decimal(4)))
MISSING={"","na","nan","null","none","n/a","-","--","nd","n/d","<na>"}
TEST="test_ml_goal_scenarios.py"
N_TESTS=24
CODE=("src/modeling/build_goal_scenarios.py","scripts/configurar_ci_etapa14.py",
      "scripts/validar_etapa14.ps1","tests/"+TEST)
COLS={"ano","id_municipio","rede","taxa_alfabetizacao","nivel_alfabetizacao","percentual_participacao",
      *("meta_alfabetizacao_"+str(y) for y in range(2024,2031))}
FIELDS=("id_municipio","rede","ano_base","ano_alvo","versao_meta","taxa_base_2024_pct","taxa_2023_pct",
        "meta_pct","diferenca_meta_base_pp","incremento_anual_minimo_pp","cenario_estagnacao_pct",
        "cenario_incremento_2pp_pct","cenario_incremento_4pp_pct","cenario_tendencia_2023_2024_pct",
        "gap_4pp_pp","status_cenarios","cluster_2023")

def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def sha(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def num(value):
    if value is None or str(value).strip().lower() in MISSING: return None
    s=str(value).strip().replace(",",".")
    # Source unit is 0..100 percentage points, never auto-rescale fractions.
    require(re.fullmatch(r"[+-]?\d+(?:\.\d+)?",s) is not None,"Percentual invalido: "+s)
    try: d=Decimal(s)
    except InvalidOperation as exc: raise RuntimeError("Percentual invalido") from exc
    require(d.is_finite() and 0<=d<=100,"Percentual fora do dominio")
    return d

def read_source(path):
    raw=path.read_bytes()
    text=raw.decode("utf-16" if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
    # Detect only the two explicit source CSV separators; require exact schema.
    import io
    for delimiter in (",",";"):
        reader=csv.DictReader(io.StringIO(text),delimiter=delimiter)
        if reader.fieldnames and len(reader.fieldnames)==len(COLS) and set(reader.fieldnames)==COLS:
            return list(reader)
    raise RuntimeError("Schema Silver divergente")

def source_map(rows,expected=5352):
    by={}
    for r in rows:
        require(set(r)==COLS and all(v is not None for v in r.values()),"Schema/linha invalida")
        key=r["id_municipio"]; y=r["ano"]
        require(re.fullmatch(r"[0-9]{7}",key) is not None and y in ("2023","2024")
                and r["rede"].strip()=="Municipal","Chave/rede invalida")
        require((key,y) not in by,"Chave duplicada")
        by[key,y]={"taxa":num(r["taxa_alfabetizacao"]),
                   "metas":{a:num(r["meta_alfabetizacao_"+str(a)]) for a in YEARS}}
    keys=sorted(k for k,y in by if y=="2024")
    require(len(keys)==expected and {k for k,y in by if y=="2023"}==set(keys)
            and len(by)==2*expected,"Cobertura das versoes divergente")
    require(all(by[k,y]["metas"][a] is not None for k in keys for y in ("2023","2024") for a in YEARS),
            "Meta futura ausente; revisar cobertura original")
    return keys,by

def clip(x): return min(Decimal(100),max(Decimal(0),x))

def build(rows,clusters,expected=5352):
    keys,by=source_map(rows,expected)
    require(all(type(v) is int and v in (1,2) for v in clusters.values()),"Cluster invalido")
    result=[]
    for key in keys:
        prev=by[key,"2023"]["taxa"]; base=by[key,"2024"]["taxa"]
        for year in YEARS:
            h=year-2024; target=by[key,"2024"]["metas"][year]
            vals=[clip(base+rate*h) for _,rate in SCENARIOS] if base is not None else [None]*3
            trend=clip(base+(base-prev)*h) if base is not None and prev is not None else None
            gap=target-base if base is not None else None
            required=max(Decimal(0),gap)/h if gap is not None else None
            if base is None: status="sem_taxa_base"
            elif vals[0]>=target: status="atinge_estagnacao"
            elif vals[1]>=target: status="atinge_2pp"
            elif vals[2]>=target: status="atinge_4pp"
            else: status="nao_atinge_4pp"
            result.append(dict(zip(FIELDS,(key,"Municipal",2024,year,2024,base,prev,target,gap,required,
                          *vals,trend,max(Decimal(0),target-vals[2]) if base is not None else None,
                          status,clusters.get(key)))))
    return result

def summary(rows):
    output={}
    for year in YEARS:
        selected=[r for r in rows if r["ano_alvo"]==year]
        counts=Counter(r["status_cenarios"] for r in selected)
        total=len(selected); valid=total-counts["sem_taxa_base"]
        per={}
        for key in (1,2,None):
            subset=[r for r in selected if r["cluster_2023"]==key]
            per[str(key) if key is not None else "sem_cluster"]={"municipios":len(subset),"status":dict(sorted(Counter(r["status_cenarios"] for r in subset).items()))}
        output[str(year)]={"municipios":total,"com_taxa_base":valid,"sem_taxa_base":total-valid,
            "status":dict(sorted(counts.items())),"meta_atingida_estagnacao":counts["atinge_estagnacao"],
            "meta_atingida_2pp":counts["atinge_estagnacao"]+counts["atinge_2pp"],
            "meta_atingida_4pp":counts["atinge_estagnacao"]+counts["atinge_2pp"]+counts["atinge_4pp"],
            "por_cluster_2023":per}
    return output

def write_csv(path,rows):
    with path.open("x",encoding="utf-8",newline="") as out:
        w=csv.DictWriter(out,fieldnames=FIELDS); w.writeheader(); w.writerows(rows)

def render(s):
    table="<table><tr><th>Ano-alvo</th><th>Municipios</th><th>Sem taxa base</th><th>Estagnacao</th><th>+2 pp/ano</th><th>+4 pp/ano</th><th>Nao atinge +4 pp</th></tr>"
    for y,r in s.items():
        table+="<tr>"+"".join("<td>"+html.escape(str(x))+"</td>" for x in (y,r["municipios"],r["sem_taxa_base"],r["meta_atingida_estagnacao"],r["meta_atingida_2pp"],r["meta_atingida_4pp"],r["status"].get("nao_atinge_4pp",0)))+"</tr>"
    return ("<!doctype html><html lang='pt-BR'><meta charset='utf-8'><title>Metas municipais — cenarios</title>"
            "<style>body{font:16px system-ui;margin:32px;color:#172033}td,th{padding:10px;border-bottom:1px solid #ddd}table{border-collapse:collapse}</style>"
            "<h1>Cenarios condicionais de metas municipais</h1><p>Base agregada 2024, rede Municipal, metas versao 2024. "
            "Contagens hipoteticas; nao sao previsoes, probabilidades de descumprimento, nem resultados realizados. "
            "Anos 2025 e 2026 representam horizontes retrospectivos de cenario.</p>"+table+"</table></html>")

def validate_receipt(m):
    require(m["status"]=="ok" and m["falhas"]==[] and m["ano"]==2023 and m["municipios"]==4871
        and m["registros"]==1502809 and m["classes"]==[625382,877427]
        and m["particao_teste_lida"] is False and m["modelos_supervisionados_reajustados"]==0
        and m["uso_prospectivo_autorizado"] is False and m["arquivos_operacionais_preservados"]==29
        and m["testes_novos"]==20 and m["testes_acumulados_esperados"]==482
        and m["regressao_anterior_verificada"]["testes"]==462 and m["ci_configurado"] is True,"Recibo 13 divergente")

def run(root):
    from src.modeling import build_educational_risk as risk
    from src.modeling import build_territorial_clusters as prev
    from scripts import configurar_ci_etapa14 as ci
    root=Path(root).resolve(); p=risk.p
    def path(rel): return p.safe_path(root,rel)
    def git(*args): return subprocess.check_output(["git",*args],cwd=root)
    def before():
        for target in ("HEAD","origin/main"): git("merge-base","--is-ancestor",COMMIT,target)
        git("merge-base","--is-ancestor","origin/main","HEAD")
        m=risk.c.read_pinned(root,FOLDER+"/manifest.json",PIN); validate_receipt(m)
        require(set(m["codigo_sha256"])==set(prev.CODE),"Inventario 13 divergente"); risk.check_code(root,m["codigo_sha256"])
        workflow=path(risk.gate.WORKFLOW).read_bytes()
        require(workflow.decode().replace("\r\n","\n")==ci.BASE and risk.gate.same_text_hash(workflow,m["workflow_sha256"]),"CI 13 divergente")
        for name,d in {**m["artefatos_sha256"],"regressao.txt":m["regressao_nova_sha256"]}.items():
            require(sha(path(FOLDER+"/"+name))==d,"Artefato 13 alterado")
        require(sha(path(m["regressao_anterior_verificada"]["log"]))==m["regressao_anterior_verificada"]["sha256"],"Log 12 alterado")
        hist=p.historical_fingerprint(root)
        require(SOURCE in hist and sha(path(SOURCE))==hist[SOURCE],"Fonte Silver alterada")
        return m,workflow,hist
    m,workflow,hist=before()
    code={k:sha(path(k)) for k in CODE}
    with path(FOLDER+"/municipios_clusters.csv").open(encoding="utf-8",newline="") as f:
        rr=list(csv.DictReader(f))
    clusters={r["id_municipio"]:int(r["cluster"]) for r in rr}
    require(len(rr)==len(clusters)==4871 and Counter(clusters.values())=={1:2926,2:1945},"Cobertura clusters divergente")
    rows=build(read_source(path(SOURCE)),clusters)
    s=summary(rows)
    require(len(rows)==5352*6 and len({(r["id_municipio"],r["ano_alvo"]) for r in rows})==len(rows),"Cobertura final divergente")
    for r in s.values():
        require(r["municipios"]==5352 and sum(r["status"].values())==5352 and sum(i["municipios"] for i in r["por_cluster_2023"].values())==5352
                and 0<=r["meta_atingida_estagnacao"]<=r["meta_atingida_2pp"]<=r["meta_atingida_4pp"]<=r["com_taxa_base"],"Resumo divergente")
    folder=path("reports/analytics/modelagem/cenarios_metas_2024_"+uuid4().hex)
    for name in ("manifest.json","cenarios_municipais.csv","index.html","regressao.txt"):
        git("check-ignore","-q","--",(folder/name).relative_to(root).as_posix())
    folder.mkdir(exist_ok=False); out=folder/"cenarios_municipais.csv"; write_csv(out,rows)
    graph=folder/"index.html"; graph.write_text(render(s),encoding="utf-8")
    outputs={i.name:sha(i) for i in (out,graph)}
    result=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",TEST,"-v"],cwd=root,capture_output=True,text=True,errors="replace")
    log=folder/"regressao.txt"; txt=result.stdout+"\n"+result.stderr; log.write_text(txt,encoding="utf-8")
    require(result.returncode==0 and re.search(rf"(?m)^Ran {N_TESTS} tests? in ",txt) and txt.rstrip().endswith("\nOK"),"Testes novos reprovados")
    require(before()==(m,workflow,hist) and all(sha(path(k))==v for k,v in code.items()) and all(sha(folder/k)==v for k,v in outputs.items()),"Invariancia divergente")
    after=ci.patch(workflow.decode()).encode(); path(risk.gate.WORKFLOW).write_bytes(after)
    report={"status":"ok","falhas":[],"run_id":m["run_id"],"escopo":"cenarios_condicionais_nao_preditivos",
      "ano_base":2024,"versao_meta":2024,"rede":"Municipal","anos_alvo":list(YEARS),"municipios":5352,"linhas":len(rows),
      "etapa13_sha256":PIN,"fonte_silver":SOURCE,"fonte_sha256":hist[SOURCE],"resultados":s,
      "incrementos_pp_ano":[0,2,4],"tendencia_bienal_apenas_sensibilidade":True,
      "particao_teste_ml_lida":False,"parquet_consultado":False,"taxa_agregada_2024_consultada":True,
      "modelos_supervisionados_reajustados":0,"inferencia_ml_executada":False,"uso_prospectivo_autorizado":False,
      "arquivos_operacionais_preservados":len(hist),"testes_novos":N_TESTS,"testes_anteriores_verificados":482,
      "testes_acumulados_esperados":482+N_TESTS,"regressao_completa_reexecutada":False,
      "regressao_nova_sha256":sha(log),"artefatos_sha256":outputs,"codigo_sha256":code,
      "workflow_sha256":hashlib.sha256(after).hexdigest(),"ci_configurado":True,"ci_remoto_confirmado":False,"merge_confirmado":False}
    risk.h.write_json(folder/"manifest.json",report)
    print(f"ETAPA 14: APROVADA | {len(rows)} linhas | {N_TESTS} novos testes | cenarios, nao previsoes")
    print("RELATORIO:",folder/"manifest.json"); print("CSV:",out); print("HTML:",graph); print("LOG:",log)

if __name__=="__main__": run(Path.cwd())
