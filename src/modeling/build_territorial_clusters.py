"""Exploratory municipal KMeans on the approved 2023 aggregate only."""
import csv
import hashlib
import html
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score, davies_bouldin_score, calinski_harabasz_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

FOLDER = "reports/analytics/modelagem/risco_educacional_2023_dba383b4c94640f2a88f4a13d19aa35a"
MANIFEST = FOLDER + "/manifest.json"
PIN = "575f7ed3a809652e4e0b864cf387e6b171f823e8f4694941936f896b3cb88b58"
COMMIT = "b9dffbc"
GRID = (2, 3, 4, 5, 6)
SEED = 42
N_INIT = 20
MIN_SHARE = .05
SAMPLE = 1500
FEATURES = ("risco_contextual_estimado", "log1p_avaliados")
TEST = "test_ml_territorial_clusters.py"
N_TESTS = 20
CODE = ("src/modeling/build_territorial_clusters.py", "scripts/configurar_ci_etapa13.py",
        "scripts/validar_etapa13.ps1", "tests/" + TEST)

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def verify_hash(path, expected):
    require(sha(path) == expected, "Hash divergente: " + str(path))

def validate_receipt(m):
    require(m["status"] == "ok" and m["falhas"] == [] and m["ano"] == 2023
            and m["run_id"] == "60d74b02185e45d792e958871d670158"
            and m["escopo"] == "risco_contextual_retrospectivo_in_sample"
            and (m["registros"], m["municipios"], m["classes"]) == (1502809, 4871, [625382,877427])
            and m["particao_teste_lida"] is False and m["modelos_reais_ajustados"] == 0
            and m["uso_prospectivo_autorizado"] is False and m["arquivos_operacionais_preservados"] == 29
            and m["ci_configurado"] is True and (m["regressao"]["modulos"],m["regressao"]["testes"]) == (33,462)
            and m["regressao"]["log"] == FOLDER+"/regressao.txt"
            and set(m["artefatos_sha256"]) == {"municipios.csv","index.html"}, "Recibo 12 divergente")

def matrix(rows):
    ids = [r["id_municipio"] for r in rows]
    require(len(ids) >= 10 and all(isinstance(k,str) and re.fullmatch(r"[0-9]{7}",k) for k in ids)
            and len(ids)==len(set(ids)),"Municipios invalidos ou duplicados")
    rows = sorted(rows, key=lambda r:r["id_municipio"])
    for r in rows:
        n = r["avaliados"]; n0 = r["nao_alfabetizados_observados"]; p = r["risco_contextual_estimado"]
        require(r["ano"]==2023 and r["id_uf"]==r["id_municipio"][:2]
                and type(n) is int and type(n0) is int and n>0 and 0<=n0<=n
                and math.isfinite(p) and 0<p<1 and r["base_pequena"] == (n<30), "Registro invalido")
    raw = np.array([[r["risco_contextual_estimado"],math.log1p(r["avaliados"])] for r in rows])
    require(np.isfinite(raw).all() and (np.ptp(raw,axis=0)>0).all(),"Atributo constante ou nao finito")
    return rows,raw

def select(candidates):
    eligible = [r for r in candidates if r["elegivel"]]
    require(bool(eligible),"Nenhum k elegivel")
    return max(eligible, key=lambda r:(r["silhouette"],-r["k"]))["k"]

def cluster(rows):
    rows,raw = matrix(rows)
    scaler=StandardScaler()
    x=scaler.fit_transform(raw)
    candidates=[]; fitted={}
    with threadpool_limits(limits=1):
        for k in GRID:
            if k>=len(x) or k>len(np.unique(x,axis=0)):
                continue
            estimator=KMeans(n_clusters=k,random_state=SEED,n_init=N_INIT,algorithm="lloyd").fit(x)
            labels=estimator.labels_
            counts=np.bincount(labels,minlength=k)
            if np.count_nonzero(counts)<k:
                continue
            # Deterministic common sample, ensuring metrics are computed without labels from target.
            sample=np.random.RandomState(SEED).choice(len(x),size=min(SAMPLE,len(x)),replace=False)
            if not 2<=len(set(labels[sample]))<len(sample):
                continue
            other=KMeans(n_clusters=k,random_state=SEED+1,n_init=N_INIT,algorithm="lloyd").fit_predict(x)
            candidates.append({"k":k,"silhouette":float(silhouette_score(x[sample],labels[sample])),
                "davies_bouldin":float(davies_bouldin_score(x,labels)),
                "calinski_harabasz":float(calinski_harabasz_score(x,labels)),
                "inercia":float(estimator.inertia_), "ari_semente_alternativa":float(adjusted_rand_score(labels,other)),
                "menor_grupo":int(counts.min()), "elegivel":bool(counts.min()>=math.ceil(MIN_SHARE*len(x)))})
            fitted[k]=estimator
    k=select(candidates); model=fitted[k]
    # Stable cluster IDs by increasing centroid risk, then size, not an ordinal risk policy.
    centers=scaler.inverse_transform(model.cluster_centers_)
    order=sorted(range(k),key=lambda i:(centers[i,0],centers[i,1],i))
    canonical={i:j+1 for j,i in enumerate(order)}
    assigned=[]
    for r,i in zip(rows,model.labels_):
        assigned.append({**r,"cluster":canonical[int(i)]})
    profiles=[]
    for j,i in enumerate(order,1):
        members=[r for r in assigned if r["cluster"]==j]
        n=sum(r["avaliados"] for r in members); n0=sum(r["nao_alfabetizados_observados"] for r in members)
        e=math.fsum(r["risco_contextual_estimado"]*r["avaliados"] for r in members)
        profiles.append({"cluster":j,"municipios":len(members),"avaliados":n,
            "nao_alfabetizados_observados":n0,"taxa_observada_ponderada":n0/n,
            "risco_ponderado":e/n,"volume_estimado":e,
            "risco_medio_municipal":float(np.mean([r["risco_contextual_estimado"] for r in members])),
            "mediana_avaliados":float(np.median([r["avaliados"] for r in members])),
            "municipios_base_pequena":sum(r["base_pequena"] for r in members),
            "centro_risco":float(centers[i,0]),"centro_log1p_avaliados":float(centers[i,1]),
            "por_uf":{uf:sum(r["id_uf"]==uf for r in members) for uf in sorted({r["id_uf"] for r in members})}})
    validate_groups(assigned,profiles,k)
    return assigned, {"k":k,"candidatos":candidates,"perfis":profiles,
        "padronizacao":{"media":scaler.mean_.tolist(),"escala":scaler.scale_.tolist()}}

def validate_groups(rows,profiles,k):
    require([p["cluster"] for p in profiles]==list(range(1,k+1)) and
            set(r["cluster"] for r in rows)==set(range(1,k+1)), "Clusters divergentes")
    for p in profiles:
        group=[r for r in rows if r["cluster"]==p["cluster"]]
        n=sum(r["avaliados"] for r in group); n0=sum(r["nao_alfabetizados_observados"] for r in group)
        require((len(group),n,n0)==(p["municipios"],p["avaliados"],p["nao_alfabetizados_observados"])
                and len(group)>=math.ceil(MIN_SHARE*len(rows)) and sum(p["por_uf"].values())==len(group)
                and math.isclose(p["taxa_observada_ponderada"],n0/n,abs_tol=1e-12)
                and math.isclose(p["volume_estimado"],math.fsum(r["risco_contextual_estimado"]*r["avaliados"] for r in group),abs_tol=1e-9)
                and math.isclose(p["risco_ponderado"],p["volume_estimado"]/n,abs_tol=1e-12), "Perfil invalido")

def render(summary):
    cols=("cluster","municipios","avaliados","risco_medio_municipal","risco_ponderado","taxa_observada_ponderada","mediana_avaliados")
    table="<table><tr>"+"".join("<th>"+k+"</th>" for k in cols)+"</tr>"
    for p in summary["perfis"]:
        table+="<tr>"+"".join("<td>"+html.escape(f"{p[k]:.4f}" if isinstance(p[k],float) else str(p[k]))+"</td>" for k in cols)+"</tr>"
    table+="</table>"
    grid="<ul>"+"".join(f"<li>k={c['k']}: silhouette={c['silhouette']:.4f}; ARI={c['ari_semente_alternativa']:.4f}; elegivel={c['elegivel']}</li>" for c in summary["candidatos"])+"</ul>"
    return ('<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Perfis territoriais 2023</title>'
            '<style>body{font:16px system-ui;margin:32px;color:#172033}td,th{padding:9px;border-bottom:1px solid #ddd;text-align:left}table{border-collapse:collapse}</style>'
            '<h1>Perfis educacionais municipais — 2023</h1><p>Agrupamento exploratorio de risco contextual e porte da base avaliada. '
            'Nao representa contiguidade geografica, causalidade, previsao futura ou regra automatica de politica publica.</p>'
            f'<h2>k selecionado: {summary["k"]}</h2>'+table+'<h2>Comparacao de k</h2>'+grid+'</html>')

def run(root):
    from src.modeling import build_educational_risk as prev
    from scripts import configurar_ci_etapa13 as ci
    root=Path(root).resolve(); p=prev.p
    def path(rel): return p.safe_path(root,rel)
    def git(*args): return subprocess.check_output(["git",*args],cwd=root)
    def before():
        git("merge-base","--is-ancestor",COMMIT,"HEAD")
        git("merge-base","--is-ancestor",COMMIT,"origin/main")
        git("merge-base","--is-ancestor","origin/main","HEAD")
        m=prev.c.read_pinned(root,MANIFEST,PIN); validate_receipt(m)
        require(set(m["codigo_sha256"])==set(prev.CODE),"Inventario 12 divergente")
        prev.check_code(root,m["codigo_sha256"])
        workflow=path(prev.gate.WORKFLOW).read_bytes()
        require(workflow.decode().replace("\r\n","\n")==ci.BASE and prev.gate.same_text_hash(workflow,m["workflow_sha256"]),"CI 12 divergente")
        for name,d in {**m["artefatos_sha256"],"regressao.txt":m["regressao"]["sha256"]}.items():
            verify_hash(path(FOLDER+"/"+name),d)
        hist=p.historical_fingerprint(root)
        return m,workflow,hist
    m,workflow,hist=before()
    rows=prev.read_csv(path(FOLDER+"/municipios.csv"))
    groups={r["id_municipio"]:(r["nao_alfabetizados_observados"],r["avaliados"]-r["nao_alfabetizados_observados"]) for r in rows}
    probs={r["id_municipio"]:1-r["risco_contextual_estimado"] for r in rows}
    prev.l.compare_numeric(prev.validate_rows(rows,groups,probs),m["resultados"])
    assigned,summary=cluster(rows)
    folder=path("reports/analytics/modelagem/agrupamento_territorial_2023_"+uuid4().hex)
    for name in ("manifest.json","municipios_clusters.csv","index.html","regressao.txt"):
        git("check-ignore","-q","--",(folder/name).relative_to(root).as_posix())
    folder.mkdir(exist_ok=False)
    out=folder/"municipios_clusters.csv"
    with out.open("x",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=(*prev.FIELDS,"cluster")); w.writeheader(); w.writerows(assigned)
    graph=folder/"index.html"; graph.write_text(render(summary),encoding="utf-8")
    code={k:sha(path(k)) for k in CODE}
    result=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",TEST,"-v"],cwd=root,capture_output=True,text=True,errors="replace")
    log=folder/"regressao.txt"; txt=result.stdout+"\n"+result.stderr; log.write_text(txt,encoding="utf-8")
    require(result.returncode==0 and re.search(rf"(?m)^Ran {N_TESTS} tests? in ",txt) and txt.rstrip().endswith("\nOK"),"Testes novos reprovados")
    require(before()==(m,workflow,hist) and all(sha(path(k))==d for k,d in code.items()),"Invariancia divergente")
    new=ci.patch(workflow.decode()).encode(); path(prev.gate.WORKFLOW).write_bytes(new)
    report={"status":"ok","falhas":[],"run_id":m["run_id"],"ano":2023,"escopo":"agrupamento_exploratorio_municipal_in_sample",
        "registros":m["registros"],"municipios":len(assigned),"classes":m["classes"],"etapa12_sha256":PIN,
        "entradas_sha256":{"municipios.csv":m["artefatos_sha256"]["municipios.csv"]},
        "features":list(FEATURES),"grid":list(GRID),"semente":SEED,"n_init":N_INIT,"min_share":MIN_SHARE,"amostra_silhouette":SAMPLE,
        "resultados":summary,"particao_teste_lida":False,"parquet_lido":False,"modelos_supervisionados_reajustados":0,
        "uso_prospectivo_autorizado":False,"arquivos_operacionais_preservados":len(hist),
        "regressao_anterior_verificada":m["regressao"],"testes_novos":N_TESTS,"testes_acumulados_esperados":462+N_TESTS,
        "regressao_completa_reexecutada":False,"regressao_nova_sha256":sha(log),
        "artefatos_sha256":{x.name:sha(x) for x in (out,graph)},"codigo_sha256":code,"workflow_sha256":hashlib.sha256(new).hexdigest(),
        "ci_configurado":True,"ci_remoto_confirmado":False,"merge_confirmado":False}
    prev.h.write_json(folder/"manifest.json",report)
    print(f"ETAPA 13: APROVADA | k={summary['k']} | {N_TESTS} novos testes | 462 anteriores verificados")
    print("RELATORIO:",folder/"manifest.json"); print("CSV:",out); print("HTML:",graph); print("LOG:",log)
    return report

if __name__=="__main__":
    run(Path.cwd())
