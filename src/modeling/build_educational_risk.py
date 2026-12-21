"""Retrospective territorial risk: 2023 development only, no new fit."""
import csv
import hashlib
import html
import math
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import joblib
import numpy as np
from threadpoolctl import threadpool_limits
from src.modeling import interpret_forest as prev
from scripts import configurar_ci_etapa12 as ci

h,p,a,c,z,g,l,gate=prev.h,prev.p,prev.a,prev.c,prev.z,prev.g,prev.l,prev.gate
require=p.require
FOLDER=h.b.REPORTS+"/interpretabilidade_2023_985f96d855274509b761d4a6050e49eb"
RECEIPT=FOLDER+"/manifest.json"
SHA="480c0e03e2be08754510790f86681058d88638055405bee59dda21b290700b94"
UF={"11","12","13","14","15","16","17","21","22","23","24","25","26","27","28",
    "29","31","32","33","35","41","42","43","50","51","52","53"}
LIMITS=(.25,.40,.50)
LABELS=("baixo","moderado","alto","muito_alto")
MIN_N=30
TESTS={**prev.TESTS,ci.TEST:20}
CODE=("src/modeling/build_educational_risk.py","scripts/configurar_ci_etapa12.py",
      "scripts/validar_etapa12.ps1","tests/"+ci.TEST)
FIELDS=("ano","id_municipio","id_uf","avaliados","nao_alfabetizados_observados",
        "taxa_nao_alfabetizados_observada","risco_contextual_estimado",
        "quantidade_estimada_nao_alfabetizados","diferenca_estimada_observada",
        "faixa_risco","base_pequena","ranking_taxa_contextual","ranking_volume_estimado")

def validate_receipt(r):
    require(r["status"]=="ok" and r["falhas"]==[] and r["run_id"]==p.RUN_ID
            and r["ano"]==2023 and r["configuracao"]==h.CONFIG
            and r["registros"]==p.N and r["municipios"]==p.M and r["classes"]==list(g.CLASSES)
            and r["escopo"]=="explicacao_in_sample" and r["modelo_sha256"]==h.MODEL_SHA
            and r["congelamento_sha256"]==h.MANIFEST_SHA and r["auditoria_etapa10_sha256"]==prev.RECEIPT_SHA
            and r["desenvolvimento_sha256"]==p.TRAIN_HASH and r["particao_teste_lida"] is False
            and r["modelos_reais_ajustados"]==0 and r["uso_prospectivo_autorizado"] is False
            and r["arquivos_operacionais_preservados"]==29 and r["ci_configurado"] is True
            and (r["regressao"]["modulos"],r["regressao"]["testes"])==(32,442),"Recibo 11 divergente")
    prev.validate_results(r["resultados"])

def check_code(root,inventory):
    for rel,d in inventory.items():
        require(gate.same_text_hash(p.safe_path(root,rel).read_bytes(),d),"Codigo alterado: "+rel)
        committed=subprocess.check_output(["git","show","origin/main:"+rel],cwd=root)
        require(gate.same_text_hash(committed,d),"Codigo ausente/divergente na main: "+rel)

def preflight(root):
    r=c.read_pinned(root,RECEIPT,SHA)
    validate_receipt(r)
    workflow=p.safe_path(root,gate.WORKFLOW).read_bytes()
    require(workflow.decode("utf-8").replace("\r\n","\n")==ci.BASE
            and gate.same_text_hash(workflow,r["workflow_sha256"]),"CI 11 divergente")
    a.cmd(root,"git","merge-base","--is-ancestor","origin/main","HEAD")
    require(set(r["codigo_sha256"])==set(prev.CODE),"Inventario 11 divergente")
    check_code(root,r["codigo_sha256"])
    require(r["regressao"]["log"]==FOLDER+"/regressao.txt","Log divergente")
    for rel,d in ((r["regressao"]["log"],r["regressao"]["sha256"]),(FOLDER+"/index.html",r["html_sha256"])):
        require(p.sha256(p.safe_path(root,rel))==d,"Artefato 11 alterado: "+rel)
    earlier=c.read_pinned(root,prev.RECEIPT,prev.RECEIPT_SHA)
    prev.validate_receipt(earlier); check_code(root,earlier["codigo_sha256"])
    require(p.sha256(p.safe_path(root,earlier["regressao"]["log"]))==earlier["regressao"]["sha256"],"Log 10 alterado")
    for rel,d in earlier["entradas_sha256"].items():
        require(rel!=h.HOLDOUT,"Particao teste fora do escopo")
        require(p.sha256(p.safe_path(root,rel))==d,"Entrada 10 alterada: "+rel)
    frozen=c.read_pinned(root,h.MANIFEST,h.MANIFEST_SHA)
    h.validate_manifest(frozen)
    trace,contract=gate.verify(root)
    prev.trace_check(root,trace,frozen["rastreabilidade"])
    require(contract["configuracoes_candidatas"]==h.f.CONFIGS,"Contrato divergente")
    opt=c.read_pinned(root,z.RECEIPT,z.SHA); z.validate(opt)
    prior=c.read_pinned(root,z.o.RECEIPT,z.o.SHA); p.approved(prior)
    prev.trace_check(root,trace,prior["rastreabilidade"])
    for rel,d in {**prior["codigo_sha256"],**frozen["codigo_sha256"]}.items():
        require(gate.same_text_hash(p.safe_path(root,rel).read_bytes(),d),"Codigo anterior alterado: "+rel)
    for rel,d in z.o.audit.PINS.items(): c.read_pinned(root,rel,d)
    return r,frozen,trace,workflow

def band(risk):
    require(type(risk) in (int,float) and math.isfinite(risk) and 0<=risk<=1,"Risco invalido")
    return LABELS[sum(risk>=b for b in LIMITS)]

def build_rows(groups,order,prob):
    counts=prev.weights(groups,order)
    prob=np.asarray(prob,dtype=float)
    require(prob.shape==(len(order),) and np.isfinite(prob).all()
            and ((prob>0)&(prob<1)).all(),"Probabilidades invalidas")
    rows=[]
    for key,cnt,p1 in zip(order,counts,prob):
        require(isinstance(key,str) and re.fullmatch(r"[0-9]{7}",key) is not None
                and key[:2] in UF,"Municipio invalido")
        n0,n1=map(int,cnt); n=n0+n1
        risk=float(1-p1); expected=risk*n; observed=n0/n
        rows.append(dict(ano=2023,id_municipio=key,id_uf=key[:2],avaliados=n,
                         nao_alfabetizados_observados=n0,taxa_nao_alfabetizados_observada=observed,
                         risco_contextual_estimado=risk,quantidade_estimada_nao_alfabetizados=expected,
                         diferenca_estimada_observada=risk-observed,faixa_risco=band(risk),base_pequena=n<MIN_N))
    for field,rank in (("risco_contextual_estimado","ranking_taxa_contextual"),
                       ("quantidade_estimada_nao_alfabetizados","ranking_volume_estimado")):
        for i,row in enumerate(sorted(rows,key=lambda r:(-r[field],r["id_municipio"])),1):
            row[rank]=i
    return sorted(rows,key=lambda r:r["id_municipio"])

def close(x,y):
    require(math.isfinite(x) and math.isclose(x,y,rel_tol=1e-11,abs_tol=1e-12),"Reconciliacao numerica divergente")

def aggregate(rows):
    n=sum(r["avaliados"] for r in rows); n0=sum(r["nao_alfabetizados_observados"] for r in rows)
    e=math.fsum(r["quantidade_estimada_nao_alfabetizados"] for r in rows)
    return {"municipios":len(rows),"avaliados":n,"nao_alfabetizados_observados":n0,
            "quantidade_estimada_nao_alfabetizados":e,
            "taxa_observada_ponderada":n0/n if n else None,"risco_estimado_ponderado":e/n if n else None,
            "municipios_base_pequena":sum(r["base_pequena"] for r in rows)}

def summarize(rows):
    return {"total":aggregate(rows),
            "por_faixa":{label:aggregate([r for r in rows if r["faixa_risco"]==label]) for label in LABELS},
            "por_uf":{uf:aggregate([r for r in rows if r["id_uf"]==uf]) for uf in sorted({r["id_uf"] for r in rows})},
            "top20_taxa_contextual":[r["id_municipio"] for r in sorted(rows,key=lambda r:r["ranking_taxa_contextual"])[:20]],
            "top20_volume_estimado":[r["id_municipio"] for r in sorted(rows,key=lambda r:r["ranking_volume_estimado"])[:20]]}

def validate_rows(rows,groups,expected_prob):
    keys=sorted(groups)
    require([r["id_municipio"] for r in rows]==keys and len(keys)==len(set(keys)),"Cobertura divergente")
    for row,key in zip(rows,keys):
        require(set(row)==set(FIELDS) and row["ano"]==2023 and row["id_uf"]==key[:2],"Schema divergente")
        n0,n1=groups[key]; n=n0+n1
        require(row["avaliados"]==n and row["nao_alfabetizados_observados"]==n0
                and row["base_pequena"]==(n<MIN_N),"Contagens divergentes")
        risk=1-expected_prob[key]
        close(row["risco_contextual_estimado"],risk)
        close(row["taxa_nao_alfabetizados_observada"],n0/n)
        close(row["quantidade_estimada_nao_alfabetizados"],risk*n)
        close(row["diferenca_estimada_observada"],risk-n0/n)
        require(row["faixa_risco"]==band(row["risco_contextual_estimado"]),"Faixa divergente")
    for field,rank in (("risco_contextual_estimado","ranking_taxa_contextual"),
                       ("quantidade_estimada_nao_alfabetizados","ranking_volume_estimado")):
        require([r[rank] for r in sorted(rows,key=lambda r:(-r[field],r["id_municipio"]))]==list(range(1,len(rows)+1)),"Ranking divergente")
    summary=summarize(rows); total=summary["total"]
    for axis in ("por_faixa","por_uf"):
        for k in ("municipios","avaliados","nao_alfabetizados_observados","municipios_base_pequena"):
            require(sum(v[k] for v in summary[axis].values())==total[k],"Subtotal divergente")
        close(math.fsum(v["quantidade_estimada_nao_alfabetizados"] for v in summary[axis].values()),total["quantidade_estimada_nao_alfabetizados"])
    return summary

def write_csv(path,rows):
    with path.open("x",encoding="utf-8",newline="") as f:
        out=csv.DictWriter(f,fieldnames=FIELDS); out.writeheader(); out.writerows(rows)

def read_csv(path):
    with path.open(encoding="utf-8",newline="") as f:
        reader=csv.DictReader(f); require(reader.fieldnames==list(FIELDS),"CSV schema divergente")
        rows=[]
        for row in reader:
            for k in ("ano","avaliados","nao_alfabetizados_observados","ranking_taxa_contextual","ranking_volume_estimado"):
                row[k]=int(row[k])
            for k in ("taxa_nao_alfabetizados_observada","risco_contextual_estimado","quantidade_estimada_nao_alfabetizados","diferenca_estimada_observada"):
                row[k]=float(row[k])
            require(row["base_pequena"] in ("True","False"),"Flag invalida")
            row["base_pequena"]=row["base_pequena"]=="True"
            rows.append(row)
        return rows

def render(rows,summary):
    def top(rank):
        fields=("id_municipio","id_uf","avaliados","risco_contextual_estimado","quantidade_estimada_nao_alfabetizados","faixa_risco","base_pequena")
        result=[]
        for r in sorted(rows,key=lambda x:x[rank])[:20]:
            result.append("<tr>"+"".join("<td>"+html.escape(f"{r[k]:.4f}" if isinstance(r[k],float) else str(r[k]))+"</td>" for k in fields)+"</tr>")
        return "<table><tr>"+"".join("<th>"+k+"</th>" for k in fields)+"</tr>"+"".join(result)+"</table>"
    tiers="".join(f"<li>{label}: {v['municipios']} municipios; {v['avaliados']} avaliados</li>" for label,v in summary["por_faixa"].items())
    return ('<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Risco educacional retrospectivo 2023</title>'
            '<style>body{font:15px system-ui;max-width:1200px;margin:32px auto;color:#172033}table{border-collapse:collapse;width:100%}td,th{padding:7px;border-bottom:1px solid #ddd;text-align:left}</style>'
            '<h1>Risco educacional retrospectivo 2023</h1><p>Estimativas contextuais in-sample; nao sao previsoes futuras, '
            'diagnosticos individuais ou criterios automaticos para alocacao de recursos. Faixas analiticas nao oficiais. '
            'Base pequena: menos de 30 avaliados; interpretar com cautela. Volume estimado nao e contagem observada.</p>'
            '<h2>Distribuicao por faixa</h2><ul>'+tiers+'</ul><h2>20 maiores riscos contextuais</h2>'+top("ranking_taxa_contextual")
            +'<h2>20 maiores volumes estimados</h2>'+top("ranking_volume_estimado")+'</html>')

def regression(root,log):
    with log.open("x",encoding="utf-8") as out:
        for name,n in TESTS.items():
            result=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",name,"-v"],cwd=root,capture_output=True,text=True,errors="replace")
            txt=result.stdout+"\n"+result.stderr
            out.write("\n===== "+name+" =====\n"+txt); out.flush()
            require(result.returncode==0 and re.search(rf"(?m)^Ran {n} tests? in ",txt)
                    and txt.rstrip().endswith("\nOK"),"Regressao reprovada: "+name)
            print(f"APROVADO: {name} | {n}",flush=True)
    return {"modulos":len(TESTS),"testes":sum(TESTS.values()),"log":log.relative_to(root).as_posix(),"sha256":p.sha256(log)}

def run(root):
    root=Path(root).resolve()
    prior,frozen,trace,before=preflight(root)
    code={k:p.sha256(p.safe_path(root,k)) for k in CODE}
    bundle=joblib.load(p.safe_path(root,h.MODEL)); h.validate_bundle(bundle,frozen)
    groups,x=l.prepare_context(l.read_context(root))
    order=sorted(groups); frame=x.loc[order,h.f.CONFIGS[h.CONFIG]]
    require(len(order)==p.M and g.totals(groups)==tuple(g.CLASSES),"Cobertura divergente")
    with threadpool_limits(limits=1):
        prob=z.probabilities(bundle,frame)
    counts=prev.weights(groups,order)
    base=prev.losses(counts,prob)
    for actual,key in zip(base,("log_loss_desenvolvimento_ponderado","log_loss_desenvolvimento_municipal")):
        close(float(actual),prior["resultados"][key])
    close(float(np.average(prob,weights=counts.sum(axis=1))),prior["resultados"]["probabilidade_media_calibrada"])
    expected=dict(zip(order,map(float,prob)))
    rows=build_rows(groups,order,prob); summary=validate_rows(rows,groups,expected)
    folder=p.safe_path(root,h.b.REPORTS+"/risco_educacional_2023_"+uuid4().hex)
    for name in ("manifest.json","municipios.csv","index.html","regressao.txt"):
        a.cmd(root,"git","check-ignore","-q","--",(folder/name).relative_to(root).as_posix())
    folder.mkdir(exist_ok=False)
    csvpath=folder/"municipios.csv"; write_csv(csvpath,rows)
    require(read_csv(csvpath)==rows,"Roundtrip CSV divergente")
    graph=folder/"index.html"; graph.write_text(render(rows,summary),encoding="utf-8")
    files={v.name:p.sha256(v) for v in (csvpath,graph)}
    print("RISCO EDUCACIONAL CALCULADO | 2023 | sem reajuste",flush=True)
    reg=regression(root,folder/"regressao.txt")
    require(preflight(root)==(prior,frozen,trace,before) and all(p.sha256(p.safe_path(root,k))==v for k,v in code.items())
            and all(p.sha256(folder/k)==v for k,v in files.items()),"Invariancia divergente")
    after=ci.patch(before.decode("utf-8")).encode("utf-8")
    p.safe_path(root,gate.WORKFLOW).write_bytes(after)
    report={"status":"ok","falhas":[],"run_id":p.RUN_ID,"ano":2023,"configuracao":h.CONFIG,
            "escopo":"risco_contextual_retrospectivo_in_sample","registros":p.N,"municipios":p.M,
            "classes":list(g.CLASSES),"modelo_sha256":h.MODEL_SHA,"congelamento_sha256":h.MANIFEST_SHA,
            "interpretabilidade_sha256":SHA,"desenvolvimento_sha256":p.TRAIN_HASH,
            "particao_teste_lida":False,"modelos_reais_ajustados":0,"uso_prospectivo_autorizado":False,
            "arquivos_operacionais_preservados":len(trace["operacionais_sha256"]),
            "limites_faixas":list(LIMITS),"faixas":list(LABELS),"limiar_base_pequena":MIN_N,
            "resultados":summary,"regressao":reg,"artefatos_sha256":files,
            "codigo_sha256":code,"workflow_sha256":hashlib.sha256(after).hexdigest(),
            "ci_configurado":True,"ci_remoto_confirmado":False,"merge_confirmado":False,
            "etapa11_merge_ci_declarados_pelo_usuario":True}
    h.write_json(folder/"manifest.json",report)
    print("ETAPA 12: APROVADA | 2024 NAO RELIDO | SEM REAJUSTE")
    print("RELATORIO:",folder/"manifest.json"); print("LOG:",folder/"regressao.txt"); print("CSV:",csvpath); print("HTML:",graph)
    return report

if __name__=="__main__":
    run(Path.cwd())
