"""Offline executive dashboard from pinned aggregate receipts, no inference."""
import hashlib
import html
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

REPORTS = "reports/analytics/modelagem/"
FOLDERS = {
    "11": "interpretabilidade_2023_985f96d855274509b761d4a6050e49eb",
    "12": "risco_educacional_2023_dba383b4c94640f2a88f4a13d19aa35a",
    "13": "agrupamento_territorial_2023_349f9200fcf14d94a522cb1bfec32b00",
    "14": "cenarios_metas_2024_72d34bc2f03046eab96066fb84dec534",
}
PINS = {
    "10": (REPORTS+"auditoria_temporal_2024_4e7751cd11804237957915b136a24164.json", "03e4ac4dad8b3648892f6ef9522f87a98730ab4300e1a5ca7497e4d2da86d75d"),
    "11": (REPORTS+FOLDERS["11"]+"/manifest.json", "480c0e03e2be08754510790f86681058d88638055405bee59dda21b290700b94"),
    "12": (REPORTS+FOLDERS["12"]+"/manifest.json", "575f7ed3a809652e4e0b864cf387e6b171f823e8f4694941936f896b3cb88b58"),
    "13": (REPORTS+FOLDERS["13"]+"/manifest.json", "5af797e1a1711452bfa5e35ba99784f2943812eb901b99fd1314e92e1b410f18"),
    "14": (REPORTS+FOLDERS["14"]+"/manifest.json", "7938583b9bfa1e51f6cd129aa84516f86154108389862daccad3f6780bf30d55"),
}
RUN_ID = "60d74b02185e45d792e958871d670158"
TEST = "test_ml_visualization.py"
N_TESTS = 20
CODE = ("src/visualization/build_educational_dashboard.py", "scripts/configurar_ci_etapa15.py",
        "scripts/validar_etapa15.ps1", "tests/"+TEST)
FAIXAS = {"baixo":"Baixo","moderado":"Moderado","alto":"Alto","muito_alto":"Muito alto"}
STATUS = ("atinge_estagnacao","atinge_2pp","atinge_4pp","nao_atinge_4pp","sem_taxa_base")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def number(x, low=0, high=1):
    require(type(x) in (float,int) and math.isfinite(x) and low <= x <= high, "Valor fora do domínio")
    return x


def count(x):
    require(type(x) is int and x >= 0, "Contagem inválida")
    return x


def close(a,b):
    require(math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-9), "Reconciliação numérica divergente")


def validate_receipts(d):
    require(set(d)==set(PINS),"Inventário divergente")
    for k,m in d.items():
        require(m["status"]=="ok" and m["falhas"]==[] and m["run_id"]==RUN_ID
                and m["uso_prospectivo_autorizado"] is False and m["arquivos_operacionais_preservados"]==29,
                "Recibo inválido: "+k)
    a,i,r,g,s=(d[k] for k in ("10","11","12","13","14"))
    require(a["ano_treino"]==2023 and a["ano_teste"]==2024 and a["registros"]==1851852
            and a["municipios"]==5517 and a["particao_teste_avaliada_anteriormente"] is True
            and a["particao_teste_relida_nesta_auditoria"] is False and a["inferencia_real_executada"] is False
            and a["modelos_reais_ajustados"]==0, "Avaliação temporal divergente")
    for m in (i,r,g):
        require(m["ano"]==2023 and m["registros"]==1502809 and m["municipios"]==4871
                and m["classes"]==[625382,877427] and m["particao_teste_lida"] is False, "Base 2023 divergente")
    require(i["modelos_reais_ajustados"]==r["modelos_reais_ajustados"]==g["modelos_supervisionados_reajustados"]==0
            and g["parquet_lido"] is False, "Governança 2023 divergente")
    require(i["auditoria_etapa10_sha256"]==PINS["10"][1] and r["interpretabilidade_sha256"]==PINS["11"][1]
            and g["etapa12_sha256"]==PINS["12"][1] and s["etapa13_sha256"]==PINS["13"][1],
            "Cadeia de recibos divergente")
    require(s["ano_base"]==s["versao_meta"]==2024 and s["rede"]=="Municipal"
            and s["municipios"]==5352 and s["linhas"]==32112 and s["anos_alvo"]==list(range(2025,2031))
            and s["incrementos_pp_ano"]==[0,2,4] and s["escopo"]=="cenarios_condicionais_nao_preditivos"
            and s["particao_teste_ml_lida"] is False and s["parquet_consultado"] is False
            and s["inferencia_ml_executada"] is False and s["modelos_supervisionados_reajustados"]==0
            and s["testes_novos"]==24 and s["testes_anteriores_verificados"]==482
            and s["testes_acumulados_esperados"]==506 and s["ci_configurado"] is True,"Recibo 14 divergente")


def group_totals(groups,total):
    for key in ("municipios","avaliados","nao_alfabetizados_observados","municipios_base_pequena"):
        require(sum(count(g[key]) for g in groups)==total[key],"Total divergente: "+key)
    for g in groups:
        require(g["avaliados"]>0 and g["municipios"]>0 and g["nao_alfabetizados_observados"]<=g["avaliados"]
                and g["municipios_base_pequena"]<=g["municipios"],"Grupo inválido")
        close(g["taxa_observada_ponderada"],g["nao_alfabetizados_observados"]/g["avaliados"])
        close(g["risco_estimado_ponderado"],g["quantidade_estimada_nao_alfabetizados"]/g["avaliados"])
        number(g["risco_estimado_ponderado"])
    close(sum(g["quantidade_estimada_nao_alfabetizados"] for g in groups),total["quantidade_estimada_nao_alfabetizados"])


def scenario_rows(s):
    result=[]
    require(set(s)=={str(y) for y in range(2025,2031)},"Horizontes divergentes")
    for year in sorted(s):
        row=s[year]; c=row["status"]
        require(set(c)<=set(STATUS) and sum(count(v) for v in c.values())==5352
                and row["municipios"]==5352 and row["sem_taxa_base"]==c.get("sem_taxa_base",0)
                and row["com_taxa_base"]+row["sem_taxa_base"]==5352,"Cobertura de cenários divergente")
        vals=[c.get(STATUS[0],0),sum(c.get(k,0) for k in STATUS[:2]),sum(c.get(k,0) for k in STATUS[:3])]
        require(vals==[row["meta_atingida_estagnacao"],row["meta_atingida_2pp"],row["meta_atingida_4pp"]],"Contagem de metas divergente")
        by=row["por_cluster_2023"]
        require(set(by)=={"1","2","sem_cluster"},"Grupos de cenários divergentes")
        for k,n in (("1",2814),("2",1881),("sem_cluster",657)):
            b=by[k]; require(b["municipios"]==n and set(b["status"])<=set(STATUS)
                    and sum(count(v) for v in b["status"].values())==n,"Cobertura por grupo divergente")
        require(all(sum(b["status"].get(k,0) for b in by.values())==c.get(k,0) for k in STATUS),"Totais por grupo divergentes")
        result.append({"ano":int(year),"municipios":5352,"atingem":vals,"nao_atingem_4pp":c.get("nao_atinge_4pp",0),
                       "sem_base":row["sem_taxa_base"],"por_cluster":by})
    return result


def build(d):
    validate_receipts(d)
    a,i,r,g,s=(d[k] for k in ("10","11","12","13","14"))
    metrics={}
    for name in ("modelo","baseline"):
        m=a[name]["metricas_limiar_050"]; cutoff=a[name]["limiar_congelado_060"]
        matrix=cutoff["matriz_confusao"]
        require(cutoff["threshold"]==0.6 and len(matrix)==2 and all(len(row)==2 for row in matrix)
                and [sum(count(x) for x in row) for row in matrix]==[744733,1107119],"Matriz temporal divergente")
        metrics[name]={k:number(m[k]) for k in ("log_loss","roc_auc","brier")}
        metrics[name]["balanced_accuracy_060"]=number(cutoff["balanced_accuracy"])
        close(metrics[name]["balanced_accuracy_060"],(matrix[0][0]/744733+matrix[1][1]/1107119)/2)
    gain=metrics["baseline"]["log_loss"]-metrics["modelo"]["log_loss"]
    close(gain,a["ganho_log_loss"])
    importance=i["resultados"]["mdi"]
    require(len(importance)==29 and len({v["atributo"] for v in importance})==29,"Atributos divergentes")
    close(sum(number(v["mdi"]) for v in importance),1)
    top=sorted(importance,key=lambda v:(-v["mdi"],v["atributo"]))[:10]
    rr=r["resultados"]; total=rr["total"]
    require(total["municipios"]==4871 and total["avaliados"]==1502809
            and total["nao_alfabetizados_observados"]==625382 and set(rr["por_faixa"])==set(FAIXAS),"Totais de risco divergentes")
    group_totals(list(rr["por_faixa"].values()),total)
    group_totals(list(rr["por_uf"].values()),total)
    close(total["taxa_observada_ponderada"],625382/1502809)
    close(total["risco_estimado_ponderado"],total["quantidade_estimada_nao_alfabetizados"]/1502809)
    profiles=g["resultados"]["perfis"]
    require(g["resultados"]["k"]==2 and [v["cluster"] for v in profiles]==[1,2],"Clusters divergentes")
    for key in ("municipios","avaliados","nao_alfabetizados_observados","municipios_base_pequena"):
        require(sum(count(v[key]) for v in profiles)==total[key],"Totais por cluster divergentes")
    for v in profiles:
        require(v["avaliados"]>0,"Cluster vazio")
        close(v["volume_estimado"],number(v["risco_ponderado"])*v["avaliados"])
    close(sum(v["volume_estimado"] for v in profiles),total["quantidade_estimada_nao_alfabetizados"])
    chosen=[v for v in g["resultados"]["candidatos"] if v["k"]==2]
    require(len(chosen)==1 and chosen[0]["elegivel"] is True,"Seleção KMeans divergente")
    return {"avaliacao_temporal":{"registros":a["registros"],"municipios":a["municipios"],"metricas":metrics,"ganho_log_loss":gain},
            "importancia_mdi_top10":top,"risco_2023":{"total":total,"por_faixa":rr["por_faixa"],"por_uf":rr["por_uf"]},
            "clusters_2023":{"perfis":profiles,"silhouette":number(chosen[0]["silhouette"],-1,1),
                             "ari":number(chosen[0]["ari_semente_alternativa"],-1,1)},
            "cenarios":scenario_rows(s["resultados"])}


def esc(value): return html.escape(str(value),quote=True)
def integer(v): return f"{v:,}".replace(",",".")
def dec(v,n=4): return f"{v:.{n}f}".replace(".",",")
def pct(v): return dec(v*100,2)+"%"
def table(headers, rows):
    return '<div class="scroll"><table><thead><tr>'+''.join(f'<th scope="col">{esc(v)}</th>' for v in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{esc(v)}</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def bar(label,value,maximum,display,color="teal"):
    require(0<=value<=maximum and maximum>0 and color in ("teal","blue","amber"),"Barra inválida")
    return f'<div class="bar"><span>{esc(label)}</span><div class="track"><i class="{color}" style="width:{100*value/maximum:.6f}%"></i></div><strong>{esc(display)}</strong></div>'


def render(data):
    a=data["avaliacao_temporal"]; r=data["risco_2023"]; t=r["total"]; g=data["clusters_2023"]; ss=data["cenarios"]
    metrics=a["metricas"]; end=ss[-1]
    sections=[]
    sections.append('<section id="avaliacao"><h2>01 · Avaliação temporal 2024</h2><p>Modelo treinado em 2023; avaliação retrospectiva já realizada, sem nova inferência. '+integer(a["registros"])+' registros aluno-ano, '+integer(a["municipios"])+' municípios. Classe positiva: alfabetizado.</p>'+
        '<h3>Log loss · menor é melhor</h3>'+bar("Baseline",metrics["baseline"]["log_loss"],1,dec(metrics["baseline"]["log_loss"],6),"blue")+bar("Random Forest",metrics["modelo"]["log_loss"],1,dec(metrics["modelo"]["log_loss"],6))+
        '<p>Redução absoluta: <b>'+dec(a["ganho_log_loss"],6)+'</b>. A discriminação é limitada; o resultado não autoriza uso prospectivo.</p>'+
        table(["Métrica","Baseline","Modelo"],[(label,dec(metrics["baseline"][key]),dec(metrics["modelo"][key])) for key,label in (("roc_auc","ROC AUC"),("brier","Brier (menor é melhor)"),("balanced_accuracy_060","Balanced accuracy · limiar 0,60"))])+'</section>')
    sections.append('<section id="interpretacao"><h2>02 · Interpretabilidade 2023</h2><p>10 maiores importâncias MDI entre 29 atributos. Importância por redução de impureza; pode favorecer atributos correlacionados ou com muitas divisões. Não é efeito causal nem SHAP.</p>'+''.join(bar(v["atributo"].removeprefix("cand_").removeprefix("der_").replace("_"," "),v["mdi"],max(x["mdi"] for x in data["importancia_mdi_top10"]),pct(v["mdi"])) for v in data["importancia_mdi_top10"])+'</section>')
    sections.append('<section id="risco"><h2>03 · Risco contextual 2023</h2><p>Estimativa dentro da amostra de desenvolvimento, não previsão individual. '+integer(t["municipios_base_pequena"])+' municípios têm menos de 30 avaliados.</p>'+
        '<div class="cards"><article><small>Não alfabetização observada</small><b>'+pct(t["taxa_observada_ponderada"])+'</b></article><article><small>Risco contextual estimado</small><b>'+pct(t["risco_estimado_ponderado"])+'</b></article></div>'+
        '<h3>Municípios por faixa</h3>'+''.join(bar(FAIXAS[k],r["por_faixa"][k]["municipios"],t["municipios"],integer(r["por_faixa"][k]["municipios"]),"amber" if k in ("alto","muito_alto") else "teal") for k in FAIXAS)+
        '<details><summary>Detalhamento por UF (código IBGE)</summary>'+table(["UF","Municípios","Avaliados","Taxa observada","Risco estimado"],[(k,integer(v["municipios"]),integer(v["avaliados"]),pct(v["taxa_observada_ponderada"]),pct(v["risco_estimado_ponderado"])) for k,v in sorted(r["por_uf"].items())])+'</details></section>')
    sections.append('<section id="clusters"><h2>04 · Agrupamentos territoriais 2023</h2><p>KMeans exploratório, com risco contextual e log(1 + avaliados). Silhouette '+dec(g["silhouette"],3)+'; estabilidade ARI entre sementes '+dec(g["ari"],2)+'. Não são classes oficiais.</p>'+
        ''.join(bar("Cluster "+str(v["cluster"]),v["risco_ponderado"],1,pct(v["risco_ponderado"]),"blue" if v["cluster"]==1 else "amber") for v in g["perfis"])+
        table(["Grupo","Municípios","Avaliados","Risco ponderado","Participação no volume estimado"],[("Cluster "+str(v["cluster"]),integer(v["municipios"]),integer(v["avaliados"]),pct(v["risco_ponderado"]),pct(v["volume_estimado"]/t["quantidade_estimada_nao_alfabetizados"])) for v in g["perfis"]])+'</section>')
    sections.append('<section id="metas"><h2>05 · Cenários condicionais de metas</h2><p>Rede municipal, taxa-base oficial de 2024, metas versão 2024. 5.352 municípios; os horizontes 2025–2030 são hipóteses, não previsões nem resultados realizados.</p><h3>Municípios que atingiriam a meta · horizonte selecionado</h3><label for="ano">Ano-alvo</label> <select id="ano">'+''.join(f'<option value="{v["ano"]}"'+(' selected' if v is end else '')+f'>{v["ano"]}</option>' for v in ss)+'</select>'+
        ''.join(f'<div class="scenario" data-year="{v["ano"]}"'+('' if v is end else ' hidden')+'>'+''.join(bar(label,n,v["municipios"],integer(n),color) for label,n,color in zip(("Estagnação","+2 pp/ano","+4 pp/ano"),v["atingem"],("blue","teal","amber")))+f'<p>Não atingiriam mesmo com +4 pp/ano: <b>{integer(v["nao_atingem_4pp"])} ({pct(v["nao_atingem_4pp"]/v["municipios"])})</b>. Sem taxa-base: {integer(v["sem_base"])}.</p>'+table(["Grupo (2023)","Municípios","Abaixo da meta +4 pp","Percentual"],[(k if k=="sem_cluster" else "Cluster "+k,integer(b["municipios"]),integer(b["status"].get("nao_atinge_4pp",0)),pct(b["status"].get("nao_atinge_4pp",0)/b["municipios"])) for k,b in v["por_cluster"].items()])+'</div>' for v in ss)+
        '<details><summary>Todos os horizontes</summary>'+table(["Ano","Estagnação","+2 pp","+4 pp","Abaixo +4 pp","Sem base"],[(v["ano"],*(integer(n) for n in v["atingem"]),integer(v["nao_atingem_4pp"]),integer(v["sem_base"])) for v in ss])+'</details><p>657 municípios sem associação a cluster de 2023; não foram imputados grupos.</p></section>')
    return """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Alfabetização | Painel analítico</title><style>
:root{color-scheme:light;--ink:#163047;--muted:#536778;--teal:#187b78;--line:#dce5eb}*{box-sizing:border-box}body{margin:0;background:#edf2f6;color:var(--ink);font:16px/1.55 system-ui,sans-serif}header{background:#14354b;color:white;padding:36px 6vw}h1{font-size:clamp(1.8rem,4vw,3rem);margin:0}header p{max-width:850px;color:#e2edf3}nav{display:flex;flex-wrap:wrap;gap:12px;padding:16px 6vw;background:white;border-bottom:1px solid var(--line)}nav a{color:#16615f;font-weight:650}main{max-width:1240px;margin:24px auto;padding:0 18px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}section{background:white;border:1px solid var(--line);border-radius:12px;padding:24px;min-width:0}#metas{grid-column:1/-1}h2{margin-top:0;font-size:1.3rem}h3{font-size:1rem}p{color:var(--muted)}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}.cards article{background:#eff6f5;padding:16px;border-radius:8px}.cards b{display:block;font-size:1.7rem}.bar{display:grid;grid-template-columns:minmax(115px,1.2fr) minmax(60px,1fr) 78px;gap:10px;align-items:center;margin:12px 0;font-size:.85rem}.track{height:12px;background:#e8eff1;border-radius:3px;overflow:hidden}.track i{display:block;height:100%}.teal{background:#187b78}.blue{background:#42698e}.amber{background:#b16a24}.bar strong{text-align:right;font-variant-numeric:tabular-nums}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:.83rem}th,td{padding:9px;border-bottom:1px solid var(--line);text-align:left}th{background:#eff4f7}details{margin:16px 0}summary,select{cursor:pointer}select{font:inherit;padding:6px}footer{max-width:1240px;margin:0 auto;padding:16px 24px;color:var(--muted)}[hidden]{display:none!important}@media(max-width:800px){main{grid-template-columns:1fr}section{padding:17px}.bar{grid-template-columns:minmax(100px,1.2fr) minmax(40px,1fr) 70px}}@media print{body{background:white}main{display:block}section{break-inside:avoid;margin-bottom:12px}nav{display:none}}
</style></head><body><header><h1>Alfabetização no Brasil</h1><p>Painel analítico retrospectivo · Tech Challenge FIAP · Fase 3. Coberturas distintas por fonte; não representa a totalidade dos municípios brasileiros. Uso prospectivo não autorizado.</p></header><nav aria-label="Seções"><a href="#avaliacao">Avaliação</a><a href="#interpretacao">Interpretabilidade</a><a href="#risco">Risco</a><a href="#clusters">Clusters</a><a href="#metas">Metas</a></nav><main>"""+"".join(sections)+"""</main><footer>Fontes: relatórios auditados das etapas 10 a 14. Painel offline; sem dados individuais, sem conexão externa, sem novo ajuste ou leitura da partição de teste.</footer><script>document.getElementById('ano').addEventListener('change',function(){for(const p of document.querySelectorAll('.scenario')) p.hidden=p.dataset.year!==this.value;});</script></body></html>"""


def run(root):
    from src.modeling import build_educational_risk as risk
    from scripts import configurar_ci_etapa15 as ci
    root=Path(root).resolve()
    path=lambda rel:risk.p.safe_path(root,rel)
    def git(*args): return subprocess.check_output(["git",*args],cwd=root)
    def before():
        for target in ("HEAD","origin/main"): git("merge-base","--is-ancestor","ee676c9",target)
        git("merge-base","--is-ancestor","origin/main","HEAD")
        docs={k:risk.c.read_pinned(root,rel,digest) for k,(rel,digest) in PINS.items()}
        validate_receipts(docs)
        workflow=path(risk.gate.WORKFLOW).read_bytes()
        require(workflow.decode().replace("\r\n","\n")==ci.BASE and risk.gate.same_text_hash(workflow,docs["14"]["workflow_sha256"]),"CI 14 divergente")
        artifacts={}
        for k,m in docs.items():
            risk.check_code(root,m["codigo_sha256"])
            if "regressao" in m:
                artifacts[m["regressao"]["log"]]=m["regressao"]["sha256"]
            if k in FOLDERS:
                prefix=REPORTS+FOLDERS[k]+"/"
                for n,h in m.get("artefatos_sha256",{}).items(): artifacts[prefix+n]=h
                if "html_sha256" in m: artifacts[prefix+"index.html"]=m["html_sha256"]
                if "regressao_nova_sha256" in m: artifacts[prefix+"regressao.txt"]=m["regressao_nova_sha256"]
        for rel,digest in artifacts.items(): require(sha(path(rel))==digest,"Artefato alterado: "+rel)
        hist=risk.p.historical_fingerprint(root)
        require(len(hist)==29 and hist[docs["14"]["fonte_silver"]]==docs["14"]["fonte_sha256"],"Histórico divergente")
        return docs,workflow,artifacts,hist
    docs,workflow,artifacts,hist=before()
    code={k:sha(path(k)) for k in CODE}
    data=build(docs)
    payload=json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+"\n"
    page=render(data)
    folder=path(REPORTS+"visualizacoes_integradas_"+uuid4().hex)
    for n in ("manifest.json","indicadores.json","index.html","regressao.txt"):
        git("check-ignore","-q","--",(folder/n).relative_to(root).as_posix())
    folder.mkdir(exist_ok=False)
    (folder/"indicadores.json").write_text(payload,encoding="utf-8")
    (folder/"index.html").write_text(page,encoding="utf-8")
    outputs={n:sha(folder/n) for n in ("indicadores.json","index.html")}
    result=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",TEST,"-v"],cwd=root,capture_output=True,text=True,errors="replace")
    txt=result.stdout+"\n"+result.stderr
    (folder/"regressao.txt").write_text(txt,encoding="utf-8")
    require(result.returncode==0 and re.search(rf"(?m)^Ran {N_TESTS} tests? in ",txt) and txt.rstrip().endswith("\nOK"),"Testes novos reprovados")
    require(before()==(docs,workflow,artifacts,hist) and all(sha(path(k))==v for k,v in code.items())
            and all(sha(folder/k)==v for k,v in outputs.items()),"Invariância divergente")
    after=ci.patch(workflow.decode()).encode()
    path(risk.gate.WORKFLOW).write_bytes(after)
    risk.h.write_json(folder/"manifest.json",{"status":"ok","falhas":[],"run_id":RUN_ID,"escopo":"visualizacao_de_recibos_agregados",
        "secoes":5,"relatorios_validados":5,"entradas_sha256":{rel:h for rel,h in PINS.values()},
        "artefatos_anteriores_sha256":artifacts,"artefatos_sha256":outputs,"codigo_sha256":code,
        "workflow_sha256":hashlib.sha256(after).hexdigest(),"regressao_nova_sha256":sha(folder/"regressao.txt"),
        "arquivos_operacionais_preservados":len(hist),"particao_teste_ml_relida":False,"parquet_lido":False,
        "modelos_reajustados":0,"inferencia_ml_executada":False,"uso_prospectivo_autorizado":False,
        "testes_novos":N_TESTS,"testes_anteriores_verificados":506,"testes_acumulados_esperados":506+N_TESTS,
        "regressao_completa_reexecutada":False,"ci_configurado":True,"ci_remoto_confirmado":False,"merge_confirmado":False})
    print(f"ETAPA 15: APROVADA | 5 secoes | {N_TESTS} novos testes | sem inferencia")
    for label,name in (("RELATORIO","manifest.json"),("INDICADORES","indicadores.json"),("HTML","index.html"),("LOG","regressao.txt")): print(label+":",folder/name)


if __name__=="__main__":
    run(Path.cwd())
