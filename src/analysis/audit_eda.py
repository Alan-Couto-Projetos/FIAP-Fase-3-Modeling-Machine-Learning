"""Auditoria integrada da EDA de 2023, sem recalcular estatisticas ou ler holdout."""
import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from src.analysis.visualize_eda import validate, require, digest, N, M
from src.analysis.correlate_eda import sha256, safe_path, source_paths
from src.analysis.associate_eda import validate_correlation, categorical_association, CLASSES


def near(a,b):
    return type(a) in (float,int) and type(b) in (float,int) and math.isfinite(a) and math.isfinite(b) and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-9)


def validate_visual(v, run_id, hashes, output_hash, output_bytes):
    require(v["status"]=="ok" and v["falhas"]==[] and v["run_id"]==run_id
            and v["ano"]==2023 and v["registros_aluno_ano"]==N and v["municipios_representados"]==M
            and v["particao_teste_lida"] is False and v["treino_autorizado"] is False
            and v["features_aprovadas"]==[], "Manifesto visual ou politica invalida")
    require(v["graficos"]==27 and v["numericas_sem_grafico"]==1 and
            v["entradas_sha256"]==hashes, "Contrato visual divergente")
    require(v["html_sha256"]==output_hash and v["html_bytes"]==output_bytes and output_bytes>0,
            "HTML alterado")


def validate_association(a, d, run_id, hashes):
    require(a["status"]=="ok" and a["falhas"]==[] and a["run_id"]==run_id
            and a["ano"]==2023 and a["registros_aluno_ano"]==N and a["municipios_representados"]==M
            and a["particao_teste_lida"] is False and a["treino_autorizado"] is False
            and a["features_aprovadas"]==[] and a["alvo_lido"] is True, "Associacoes ou politica invalida")
    require(a["entradas_sha256"]==hashes and (a["classe_0"],a["classe_1"])==CLASSES,
            "Rastreabilidade ou classes divergentes")
    require(near(a["taxa_alfabetizacao_aluno_ano"],CLASSES[1]/N)
            and type(a["media_taxas_municipais"]) in (int,float)
            and 0<=a["media_taxas_municipais"]<=1,"Taxa invalida")
    z,u=a["municipios_taxa_zero"],a["municipios_taxa_um"]
    require(type(z) is int and type(u) is int and z>=0 and u>=0 and z+u<=M
            and u/M<=a["media_taxas_municipais"]<=(M-z)/M,"Extremos municipais invalidos")
    nums={r["atributo"]:r for r in d["numericas"] if r["aluno_ano"]["validos"]>0}
    cats={r["atributo"]:r for r in d["categoricas"]}
    require(a["atributos_numericos_analisados"]==len(nums)==len(a["numericas"])==24
            and a["atributos_categoricos_analisados"]==len(cats)==len(a["categoricas"])==2
            and {r["atributo"] for r in a["numericas"]}==set(nums)
            and {r["atributo"] for r in a["categoricas"]}==set(cats)
            and a["atributos_integralmente_nulos_excluidos"]==1
            and a["exclusoes"]==[r["atributo"] for r in d["numericas"] if not r["aluno_ano"]["validos"]],
            "Inventario de associacoes divergente")
    for r in a["numericas"]:
        individual,municipal=r["aluno_ano"],r["municipio"]
        for obj,keys in ((individual,("pearson_ponto_bisserial","spearman_com_alvo_binario")),
                         (municipal,("pearson_com_taxa","spearman_com_taxa"))):
            require(all(type(obj[k]) in (float,int) and math.isfinite(obj[k]) and abs(obj[k])<=1 for k in keys),
                    "Coeficiente de associacao invalido")
        old=nums[r["atributo"]]["aluno_ano"]
        m0,m1=individual["media_classe_0"],individual["media_classe_1"]
        require(type(m0) in (int,float) and type(m1) in (int,float)
                and old["minimo"]<=m0<=old["maximo"] and old["minimo"]<=m1<=old["maximo"]
                and near((m0*CLASSES[0]+m1*CLASSES[1])/N,old["media"])
                and near(individual["diferenca_media_1_menos_0"],m1-m0),
                "Medias por classe nao reconciliadas")
    for r in a["categoricas"]:
        rows=[(v["codigo"],i,v[f"classe_{i}"]) for v in r["frequencias"] for i in (0,1) if v[f"classe_{i}"]]
        expected=categorical_association(rows,cats[r["atributo"]]["frequencias"])
        require(r["status"]==expected["status"] and len(r["frequencias"])==len(expected["frequencias"]),
                "Contingencia divergente")
        for actual,exp in zip(r["frequencias"],expected["frequencias"]):
            require(actual.keys()==exp.keys() and all(actual[k]==exp[k] for k in exp if k!="taxa_alfabetizacao")
                    and near(actual["taxa_alfabetizacao"],exp["taxa_alfabetizacao"]), "Taxa categorica divergente")
        require((r["v_cramer"] is None and expected["v_cramer"] is None)
                or near(r["v_cramer"],expected["v_cramer"]), "V de Cramer divergente")


def correlation_summary(c):
    a=c["correlacoes"]["aluno_ano"]
    m={(r["atributo_a"],r["atributo_b"]):r for r in c["correlacoes"]["municipio"]}
    result={}
    for key in ("pearson","spearman"):
        result[key]={"aluno_abs_ge_090":sum(abs(r[key])>=.9 for r in a),
                     "municipio_abs_ge_090":sum(abs(r[key])>=.9 for r in m.values()),
                     "inversoes_sinal":sum(r[key]*m[(r["atributo_a"],r["atributo_b"])][key]<0 for r in a),
                     "diferenca_abs_ge_020":sum(abs(r[key]-m[(r["atributo_a"],r["atributo_b"])][key])>=.2 for r in a)}
    return result


def run(root,run_id,profile,descriptive,visual,correlation,association):
    paths=[profile,descriptive,visual,correlation,association]
    raw=[p.read_bytes() for p in paths]
    p,d,v,c,a=[json.loads(b) for b in raw]
    h=[digest(b) for b in raw]
    validate(p,d,profile.name,h[0],run_id)
    _,inputs=source_paths(root,run_id,p)
    inputs.update({profile:h[0],descriptive:h[1]})
    base={path.relative_to(root).as_posix():sha for path,sha in inputs.items()}
    visual_hashes={path.relative_to(root).as_posix():sha for path,sha in ((profile,h[0]),(descriptive,h[1]))}
    html_path=safe_path(root,visual.parent/"index.html")
    require(html_path==visual.parent/"index.html" and html_path.is_file(),"HTML ausente ou redirecionado")
    html_sha=sha256(html_path)
    validate_visual(v,run_id,visual_hashes,html_sha,html_path.stat().st_size)
    names=[r["atributo"] for r in d["numericas"] if r["aluno_ano"]["validos"]>0]
    validate_correlation(c,run_id,base,names)
    validate_association(a,d,run_id,{**base,correlation.relative_to(root).as_posix():h[3]})
    inputs.update({visual:h[2],correlation:h[3],association:h[4],html_path:html_sha})
    require(len(inputs)==9 and all(sha256(path)==sha for path,sha in inputs.items()),
            "Inventario ou hash final divergente")
    return {"status":"ok","run_id":run_id,"ano":2023,"falhas":[],"relatorios_validados":5,
            "artefatos_sha256_validados":len(inputs),"graficos":27,"coeficientes_correlacao":1104,
            "registros_aluno_ano":N,"municipios_representados":M,"classe_0":CLASSES[0],"classe_1":CLASSES[1],
            "candidatos":27,"numericos_analisados":24,"categoricos_analisados":2,
            "particao_teste_lida":False,"treino_autorizado":False,"features_aprovadas":[],
            "escopo":"auditoria_de_contratos_hashes_e_reconciliacoes_sem_recalculo_integral",
            "taxa_alfabetizacao_aluno_ano":a["taxa_alfabetizacao_aluno_ano"],
            "media_taxas_municipais":a["media_taxas_municipais"],
            "resumo_correlacoes":correlation_summary(c),
            "entradas_sha256":{path.relative_to(root).as_posix():sha for path,sha in inputs.items()}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True)
    for name in ("profile","descriptive","visual","correlation","association"):
        parser.add_argument(f"--{name}-report",type=Path,required=True)
    parser.add_argument("--root",type=Path,default=Path.cwd())
    args=parser.parse_args()
    root=args.root.resolve()
    start=datetime.now(timezone.utc).isoformat()
    attempt=uuid4().hex
    try:
        paths=[safe_path(root,getattr(args,f"{name}_report")) for name in ("profile","descriptive","visual","correlation","association")]
        eda=root/"reports/analytics/eda"
        require(len(set(paths))==5 and all(p.suffix==".json" and p.parent==eda for p in (paths[0],paths[1],paths[3],paths[4]))
                and paths[2].name=="manifest.json" and paths[2].parent.parent==eda
                and paths[2].parent.name.startswith("visualizacoes_2023_"),"Caminhos de relatorios invalidos")
        report=run(root,args.run_id,*paths)
    except (Exception,KeyboardInterrupt) as exc:
        report={"status":"bloqueado","run_id":args.run_id,
                "falhas":[{"tipo":type(exc).__name__,"mensagem":str(exc)}]}
    report.update(tentativa=attempt,inicio_utc=start,fim_utc=datetime.now(timezone.utc).isoformat())
    dest=root/"reports/analytics/eda"/f"auditoria_integrada_2023_{attempt}.json"
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open("x",encoding="utf-8") as stream:
        json.dump(report,stream,indent=2,ensure_ascii=True,allow_nan=False)
        stream.write("\n")
    print(json.dumps(report,indent=2,ensure_ascii=True,allow_nan=False))
    print("RELATORIO:",dest)
    return 0 if report["status"]=="ok" else 1


if __name__=="__main__":
    raise SystemExit(main())
