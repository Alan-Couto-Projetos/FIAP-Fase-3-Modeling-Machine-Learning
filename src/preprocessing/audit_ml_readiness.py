"""Etapas 08.4/08.5: auditoria local e gate restrito, sem estimadores ou holdout."""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from uuid import uuid4

from . import audit_feature_policy as p
from . import build_ml_contract as c
from . import build_grouped_splits as g
from . import build_experimental_features as f

SMOKE = f"{p.REPORTS}/preprocessamento_2023_80d1d588a4a54902906af78a8b513035.json"
SMOKE_SHA = "2e5416b7d0a59c9fed925cdd13d9c81a1ca2c41391685c8b4a8717ae6a3788de"
SPLIT = f"{p.REPORTS}/{f.SPLIT_FILE}"
SPLIT_SHA = "16a0a5efe4a45ae5048361dc7125fdac25a067d4e65eb36eece5f20026958e29"
ASSIGN_SHA = "b3ba1be04fc11c83ceb65db23212e5f70c563d9707ff7040b93d9e5deeb04de5"
PINS = {"scikit-learn":"1.8.0", "scipy":"1.17.1", "joblib":"1.6.0",
        "threadpoolctl":"3.8.0", "cloudpickle":"3.1.3", "numpy":"2.4.6",
        "pandas":"2.2.3", "duckdb":"2.0.0", "pyarrow":"26.0.0"}
TESTS = {
    "test_audit_gold.py":6, "test_complementary_ingestion.py":16,
    "test_complementary_silver.py":10, "test_analytical_context.py":10,
    "test_ml_alunos.py":12, "test_metas_futuras.py":12,
    "test_analytical_gold_audit.py":7, "test_eda_profile.py":8,
    "test_eda_descriptive.py":7, "test_eda_visualization.py":11,
    "test_eda_correlation.py":12, "test_eda_association.py":12,
    "test_eda_integrated_audit.py":12, "test_feature_policy.py":14,
    "test_feature_engineering.py":17, "test_ml_contract.py":13,
    "test_grouped_splits.py":20, "test_experimental_features.py":10,
    "test_ml_preprocessing_pipeline.py":7, "test_ml_readiness.py":22,
}
SOURCE_PINS = {
    "audit_feature_policy.py":"91ac4ebed03a7b710f7f5c33bfe588d57f7360952d08eb81cd7cd324481d7a95",
    "engineer_features.py":"e86a79b846ec7c30b2f5a20ae35d081aeea274c553955c5321f461a4fc6e08ff",
    "build_ml_contract.py":"6c5aebfa5862ef074908fb74f8f7279713ead10cf4372df73a17bb8f343bdd62",
    "build_grouped_splits.py":"c848bd98516ac41a613f308ae978c68986b291071dbc976aa7074d9965ee0849",
    "build_experimental_features.py":"29bf82f56e350810fc2890a5c87da02bdb49165975007c197bea16770aa2f8ed",
    "ml_preprocessing_pipeline.py":"2edd989c0e4e760555f4b9bba57ab263bce7dabb8d1bd409e1039c9ad91df443",
}
require = p.require

def digest_json(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),
                                     ensure_ascii=True).encode("ascii")).hexdigest()

def validate_counts(row, expected, nmun):
    for k in ("treino","validacao"):
        v=row[k]
        require(all(type(v[j]) is int and v[j]>0 for j in
                    ("municipios","registros","classe_0","classe_1")), "Contagem invalida")
        require(v["classe_0"]+v["classe_1"]==v["registros"],"Classes divergentes")
        require(abs(v["prevalencia_classe_1"]-v["classe_1"]/v["registros"])<1e-12,
                "Prevalencia divergente")
    require(row["grupos_em_comum"]==0 and row["balanceamento_aprovado"] is True,
            "Sobreposicao ou balanceamento")
    require(row["validacao"]["municipios"]==nmun,"Municipios do fold divergentes")
    for j in ("municipios","registros","classe_0","classe_1"):
        require(row["treino"][j]+row["validacao"][j]==expected[j],"Fold nao reconciliado")

def validate_split(s, contract):
    p.approved(s); p.closed(s)
    require(s["particao_teste_lida"] is False and s["uso_prospectivo_autorizado"] is False
            and s["disponibilidade_historica_exata_comprovada"] is False,"Escopo aberto")
    require((s["run_id"],s["ano"],s["registros_desenvolvimento"],s["municipios_desenvolvimento"],
             s["classe_0"],s["classe_1"],s["seed"],s["arquivos_operacionais_preservados"])
            ==(p.RUN_ID,2023,p.N,p.M,*g.CLASSES,42,29),"Identidade dos splits")
    require(s["contrato_sha256"]==g.CONTRACT_SHA and
            s["entradas_sha256"]=={**contract["entradas_sha256"],g.CONTRACT:g.CONTRACT_SHA,
                                  p.TRAIN:p.TRAIN_HASH},"Cadeia dos splits divergente")
    a=s["atribuicoes"]
    require(len(a)==p.M and digest_json(a)==s["atribuicoes_sha256"]==ASSIGN_SHA,"Mapa divergente")
    ids=set(); ext=Counter(); inner=Counter()
    for r in a:
        m,o=r["id_municipio"],r["fold_externo"]
        require(isinstance(m,str) and len(m)==7 and m.isascii() and m.isdigit() and m not in ids,
                "Municipio invalido ou duplicado")
        require(type(o) is int and o in range(5),"Fold externo invalido")
        ids.add(m); ext[o]+=1
        require(set(r["folds_internos"])=={str(i) for i in range(5) if i!=o},"Vazamento interno")
        for k,v in r["folds_internos"].items():
            require(type(v) is int and v in range(3),"Fold interno invalido")
            inner[int(k),v]+=1
    grand=dict(municipios=p.M,registros=p.N,classe_0=g.CLASSES[0],classe_1=g.CLASSES[1])
    outer=s["folds_externos"]; nested=s["folds_internos"]
    require([r["fold"] for r in outer]==list(range(5)) and
            [r["fold_externo"] for r in nested]==list(range(5)),"Inventario de folds")
    for o,row in enumerate(outer):
        validate_counts(row,grand,ext[o])
        rows=nested[o]["folds"]
        require([r["fold"] for r in rows]==list(range(3)),"Folds internos ausentes")
        for i,r in enumerate(rows): validate_counts(r,row["treino"],inner[o,i])
        for k in grand:
            require(sum(r["validacao"][k] for r in rows)==row["treino"][k],"Cobertura interna")
    for k in grand:
        require(sum(r["validacao"][k] for r in outer)==grand[k],"Cobertura externa")

def validate_smoke(smoke,s,contract):
    require(smoke["status"]=="ok" and smoke["run_id"]==p.RUN_ID and
            smoke["registros"]==p.N and smoke["municipios"]==p.M and
            smoke["treino_autorizado"] is False and smoke["particao_teste_lida"] is False,
            "Smoke invalido ou politica aberta")
    configs=contract["configuracoes_candidatas"]
    require(configs==f.CONFIGS==c.configurations(),"Configuracoes divergentes")
    audits=smoke["auditorias"]
    keys={(k,0,i) for k in configs for i in (None,0)}
    require(len(audits)==6 and {(a["config"],a["outer"],a["inner"]) for a in audits}==keys,
            "Inventario smoke divergente")
    for a in audits:
        cfg=a["config"]; cols=configs[cfg]
        row=s["folds_externos"][0] if a["inner"] is None else s["folds_internos"][0]["folds"][0]
        require(a["scale"] is True and a["treino"]==row["treino"]["registros"] and
                a["validacao"]==row["validacao"]["registros"],"Smoke nao reconciliado")
        require(a["atributos_mantidos"]==cols,"Atributos mantidos divergentes")
        pairs=a["pares_correlacao_alta"]
        require(all(len(pair)==2 and pair[0] in cols and pair[1] in cols and
                    cols.index(pair[0])<cols.index(pair[1]) for pair in pairs)
                and len({tuple(pair) for pair in pairs})==len(pairs),"Pares invalidos")

def cmd(root,*args):
    r=subprocess.run(args,cwd=root,capture_output=True,text=True,errors="replace")
    require(r.returncode==0, f"Comando reprovado: {args[0]} {args[1:]}\n{r.stdout}{r.stderr}")
    return r.stdout.strip()

def environment(root):
    require(Path(sys.prefix).resolve()==(root/".venv").resolve() and sys.prefix!=sys.base_prefix,
            "Execute com o Python da .venv do projeto")
    require(sys.version_info[:2]==(3,11),"Python 3.11 exigido")
    versions={k:metadata.version(k) for k in PINS}
    require(versions==PINS,"Versoes ML divergentes")
    # Verifica tambem todos os pins historicos sem regravar o lock.
    for line in (root/"requirements-lock.txt").read_text(encoding="utf-8-sig").splitlines():
        if line.strip() and not line.startswith("#"):
            name,version=line.strip().split("==")
            require(metadata.version(name)==version,"Lock historico divergente: "+name)
    require({line.split("==")[0]:line.split("==")[1] for line in
             (root/"requirements-ml.txt").read_text().splitlines() if line.strip()}
            =={k:PINS[k] for k in ("scikit-learn","scipy","joblib","threadpoolctl","cloudpickle")},
            "Lock ML divergente")
    result=cmd(root,sys.executable,"-m","pip","check")
    return {"python":sys.version.split()[0],"dependencias":versions,"pip_check":result}

def code_fingerprint(root):
    from scripts.configurar_ci_etapa08 import patch as patch_ci
    ci_text=p.safe_path(root,".github/workflows/tests.yml").read_text(encoding="utf-8-sig")
    require(patch_ci(ci_text)==ci_text,"CI ainda nao configurado")
    for name,digest in SOURCE_PINS.items():
        path=p.safe_path(root,"src/preprocessing/"+name)
        require(hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()==digest,
                "Codigo anterior divergente: "+name)
    paths=["src/preprocessing/"+n for n in SOURCE_PINS]+[
        "src/preprocessing/audit_ml_readiness.py","scripts/configurar_ci_etapa08.py",
        "scripts/validar_etapa08_4_5.ps1","requirements-ml.txt","requirements-lock.txt",
        "requirements.txt","Dockerfile","Dockerfile.ml",".github/workflows/tests.yml"]+["tests/"+n for n in TESTS]
    return {n:p.sha256(p.safe_path(root,n)) for n in paths}

def prior(root):
    contract=c.read_pinned(root,g.CONTRACT,g.CONTRACT_SHA)
    g.validate_contract(contract,c.run(root))
    s=c.read_pinned(root,SPLIT,SPLIT_SHA)
    validate_split(s,contract)
    smoke=c.read_pinned(root,SMOKE,SMOKE_SHA)
    validate_smoke(smoke,s,contract)
    entries={**s["entradas_sha256"],SPLIT:SPLIT_SHA,SMOKE:SMOKE_SHA}
    # Exact allowlist, no iteration over any partition paths from Gold manifests.
    require(set(entries)==set(p.PINNED)|{c.MATRIX,c.ENGINEERING,g.CONTRACT,p.TRAIN,SPLIT,SMOKE},
            "Inventario de entradas divergente")
    for rel,h in entries.items():
        require(p.sha256(p.safe_path(root,rel))==h,"Entrada alterada: "+rel)
    return entries, p.historical_fingerprint(root), contract

def regression(root):
    import re
    folder=p.safe_path(root,p.REPORTS)
    folder.mkdir(parents=True,exist_ok=True)
    log=folder/f"regressao_etapa08_{uuid4().hex}.txt"
    with log.open("x",encoding="utf-8") as out:
        for test,n in TESTS.items():
            r=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",test,"-v"],
                             cwd=root,capture_output=True,text=True,errors="replace")
            content=r.stdout+"\n"+r.stderr
            out.write(f"\n===== {test} =====\n"+content); out.flush()
            require(r.returncode==0 and re.search(rf"(?m)^Ran {n} tests? in ",content)
                    and content.rstrip().endswith("\nOK"),f"Regressao reprovada: {test}; {log}")
            print(f"APROVADO: {test} | {n}",flush=True)
    return {"modulos":len(TESTS),"testes":sum(TESTS.values()),
            "log":log.relative_to(root).as_posix(),"sha256":p.sha256(log)}

def ci_attestation(root, url):
    # Remote CI is user-attested, not queried. This gate is not a verified remote signature.
    import re
    require(re.fullmatch(r"https://github\.com/Alan-Couto-Projetos/FIAP-Fase-3-Modeling-Machine-Learning/actions/runs/\d+/?",url),
            "Informe URL da execucao de CI aprovada")
    require(cmd(root,"git","branch","--show-current")=="main","Liberacao somente na main")
    require(cmd(root,"git","status","--porcelain")=="","Repositorio deve estar limpo")
    commit=cmd(root,"git","rev-parse","HEAD")
    require(commit==cmd(root,"git","rev-parse","origin/main"),"main local nao sincronizada")
    require(cmd(root,"git","ls-files","src/preprocessing/audit_ml_readiness.py")==
            "src/preprocessing/audit_ml_readiness.py","Gate ainda nao integrado")
    return {"commit_main":commit,"url_ci":url,"ci_aprovado_declarado_pelo_usuario":True,
            "ci_verificado_remotamente":False}

def run(root, ci_url=None):
    root=root.resolve()
    cmd(root,"git","check-ignore","-q","--",p.REPORTS+"/autorizacao_retrospetiva_verificacao.json")
    env=environment(root)
    entries,hist,contract=prior(root)
    code=code_fingerprint(root)
    ci=ci_attestation(root,ci_url) if ci_url else None
    reg=regression(root)
    require(prior(root)==(entries,hist,contract) and code_fingerprint(root)==code
            and environment(root)==env,"Entradas, ambiente ou arquivos alterados durante regressao")
    if ci: require(ci_attestation(root,ci_url)==ci,"Estado Git alterado")
    return {"status":"ok","run_id":p.RUN_ID,"ano":2023,"estrategia":"retrospectiva_controlada",
            "treino_autorizado":bool(ci),"escopo_autorizacao":"somente_experimentos_2023" if ci else "pendente_ci_merge_e_confirmacao",
            "features_aprovadas":[], "configuracoes_experimentais":contract["configuracoes_candidatas"],
            "configuracao_principal":"B_enriquecida","C_somente_sensibilidade":True,
            "particao_teste_lida":False,"teste_2024_autorizado":False,"uso_prospectivo_autorizado":False,
            "disponibilidade_historica_exata_comprovada":False,"classificadores_treinados":0,
            "folds_externos":5,"folds_internos":15,"smoke_real_anterior":6,
            "smoke_reexecutado":False,"auditoria_preprocessamento_todos_folds_pendente":True,
            "exige_ajuste_apenas_treino_e_transformacao_validacao":True,
            "registros":p.N,"municipios":p.M,"arquivos_operacionais_preservados":len(hist),
            "operacionais_sha256":hist,"entradas_sha256":entries,"codigo_sha256":code,
            "ambiente":env,"regressao":reg,"confirmacao_ci":ci,"falhas":[]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True,choices=[p.RUN_ID])
    parser.add_argument("--autorizar-apos-ci",metavar="URL_CI",help="Declaracao explicita do usuario apos merge e CI aprovado")
    args=parser.parse_args()
    try:
        root=Path.cwd().resolve(); result=run(root,args.autorizar_apos_ci)
        path=p.write_report(root,"autorizacao_retrospectiva_2023" if args.autorizar_apos_ci else "auditoria_preprocessamento_2023",result)
        print("ETAPA 08: APROVADA | treino autorizado:",result["treino_autorizado"])
        print("RELATORIO:",path)
        return 0
    except (Exception,KeyboardInterrupt) as exc:
        print("ETAPA 08: BLOQUEADA:",exc)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
