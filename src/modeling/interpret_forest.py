"""Explain the immutable 2023 model on its development municipalities only."""
import hashlib
import html
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import joblib
import numpy as np
from threadpoolctl import threadpool_limits
from src.modeling import evaluate_holdout as h, audit_temporal as previous
from scripts import configurar_ci_etapa11 as ci

p,a,c,z,g,l,gate = h.p,h.a,h.c,h.z,h.g,h.l,h.gate
require = p.require
RECEIPT = h.b.REPORTS+"/auditoria_temporal_2024_4e7751cd11804237957915b136a24164.json"
RECEIPT_SHA = "03e4ac4dad8b3648892f6ef9522f87a98730ab4300e1a5ca7497e4d2da86d75d"
SEED=42
REPEATS=5
TESTS={**previous.TESTS,ci.TEST:18}
CODE=("src/modeling/interpret_forest.py","scripts/configurar_ci_etapa11.py",
      "scripts/validar_etapa11.ps1","tests/"+ci.TEST)


def validate_receipt(r):
    require(r["status"]=="ok" and r["falhas"]==[] and r["run_id"]==p.RUN_ID
            and r["ano_treino"]==2023 and r["ano_teste"]==2024
            and r["escopo"]=="auditoria_de_recibos_sem_recalculo_de_predicoes"
            and r["ci_configurado"] is True
            and r["particao_teste_avaliada_anteriormente"] is True
            and r["particao_teste_relida_nesta_auditoria"] is False
            and r["inferencia_real_executada"] is False
            and r["modelos_reais_ajustados"]==0 and r["uso_prospectivo_autorizado"] is False
            and r["arquivos_operacionais_preservados"]==29
            and (r["regressao"]["modulos"],r["regressao"]["testes"])==(31,424)
            and r["entradas_sha256"][h.MODEL]==h.MODEL_SHA
            and r["entradas_sha256"][h.MANIFEST]==h.MANIFEST_SHA,"Auditoria 10 divergente")


def trace_check(root,trace,old):
    require(set(trace)==set(old),"Rastreabilidade divergente")
    for k in trace:
        if k!="codigo_stage08_sha256":
            require(trace[k]==old[k],"Rastreabilidade divergente: "+k)
    current=trace["codigo_stage08_sha256"]; prior=old["codigo_stage08_sha256"]
    require(set(current)==set(prior),"Inventario divergente")
    for rel,digest in prior.items():
        if rel!=gate.WORKFLOW:
            require(gate.same_text_hash(p.safe_path(root,rel).read_bytes(),digest),
                    "Codigo anterior alterado: "+rel)


def preflight(root):
    r=c.read_pinned(root,RECEIPT,RECEIPT_SHA)
    validate_receipt(r)
    workflow=p.safe_path(root,gate.WORKFLOW).read_bytes()
    require(workflow.decode("utf-8").replace("\r\n","\n")==ci.BASE
            and gate.same_text_hash(workflow,r["workflow_sha256"]),"CI integrado 10 divergente")
    # Verify previous code as committed to main, not just locally copied.
    a.cmd(root,"git","merge-base","--is-ancestor","origin/main","HEAD")
    for rel,digest in r["codigo_sha256"].items():
        require(gate.same_text_hash(p.safe_path(root,rel).read_bytes(),digest),"Codigo 10 alterado: "+rel)
        committed=subprocess.check_output(["git","show","origin/main:"+rel],cwd=root)
        require(gate.same_text_hash(committed,digest),"Codigo 10 ausente da main: "+rel)
    reg=r["regressao"]
    require(p.sha256(p.safe_path(root,reg["log"]))==reg["sha256"],"Log 10 alterado")
    # Reconcile prior receipts (including temporal metadata) without reading the 2024 dataset.
    for rel,digest in r["entradas_sha256"].items():
        require(rel!=h.HOLDOUT,"Inventario indevido de holdout")
        require(p.sha256(p.safe_path(root,rel))==digest,"Entrada 10 alterada: "+rel)
    frozen=c.read_pinned(root,h.MANIFEST,h.MANIFEST_SHA)
    h.validate_manifest(frozen)
    trace,contract=gate.verify(root)
    trace_check(root,trace,frozen["rastreabilidade"])
    require(contract["configuracoes_candidatas"]==h.f.CONFIGS,"Contrato divergente")
    opt=c.read_pinned(root,z.RECEIPT,z.SHA)
    z.validate(opt)
    prior=c.read_pinned(root,z.o.RECEIPT,z.o.SHA)
    p.approved(prior)
    trace_check(root,trace,prior["rastreabilidade"])
    for rel,digest in {**prior["codigo_sha256"],**frozen["codigo_sha256"]}.items():
        require(gate.same_text_hash(p.safe_path(root,rel).read_bytes(),digest),"Codigo alterado: "+rel)
    for rel,digest in z.o.audit.PINS.items():
        c.read_pinned(root,rel,digest)
    return frozen,trace,workflow


def transform(bundle,frame):
    names=list(bundle["features"])
    require(list(frame.columns)==names and frame.index.is_unique
            and np.isfinite(frame.to_numpy(dtype=float)).all(),"Frame divergente")
    selector=bundle["preprocessor"].named_steps["numeric"].named_transformers_["values"].named_steps["constant"]
    mask=np.asarray(selector.get_support(),dtype=bool)
    require(mask.shape==(len(names),),"Mascara divergente")
    kept=np.asarray(names)[mask].tolist()
    matrix=np.asarray(bundle["preprocessor"].transform(frame),dtype=float)
    require(matrix.shape==(len(frame),len(kept)) and len(kept)>0
            and np.isfinite(matrix).all() and bundle["model"].n_features_in_==len(kept),"Transformacao divergente")
    return kept,matrix


def calibrated(bundle, raw):
    eps=z.rf.EPS
    require(np.isfinite(raw).all() and ((raw>=0)&(raw<=1)).all(),"Probabilidade bruta invalida")
    raw=np.clip(raw,eps,1-eps)
    logits=np.log(raw)-np.log1p(-raw)
    pred=np.clip(bundle["calibrator"].predict_proba(logits.reshape(-1,1))[:,1],eps,1-eps)
    require(np.isfinite(pred).all() and ((pred>0)&(pred<1)).all(),"Calibracao invalida")
    return pred


def weights(groups,order):
    require(len(order)==len(set(order)) and set(order)==set(groups),"Cobertura divergente")
    counts=np.array([groups[k] for k in order],dtype=float)
    require(counts.shape==(len(order),2) and np.isfinite(counts).all()
            and (counts>=0).all() and (counts%1==0).all()
            and (counts.sum(axis=1)>0).all() and (counts.sum(axis=0)>0).all(),"Contagens invalidas")
    return counts


def losses(counts,prob):
    require(prob.shape==(len(counts),) and np.isfinite(prob).all()
            and ((prob>0)&(prob<1)).all(),"Probabilidades invalidas")
    n=counts.sum(axis=1)
    local=-(counts[:,0]*np.log1p(-prob)+counts[:,1]*np.log(prob))/n
    return np.array([np.average(local,weights=n),local.mean()])


def importance(model,names,kept):
    values=np.asarray(model.feature_importances_,dtype=float)
    require(values.shape==(len(kept),) and np.isfinite(values).all()
            and (values>=0).all() and math.isclose(float(values.sum()),1.,abs_tol=1e-10),"MDI invalida")
    mapped=dict(zip(kept,values))
    return [{"atributo":n,"mantido":n in mapped,"mdi":float(mapped.get(n,0))} for n in names]


def blocks(names):
    # The approved deterministic ratios are within these two blocks.
    economic=[n for n in names if n in ("cand_populacao","cand_pib","cand_va_agropecuaria",
              "cand_va_industria","cand_va_servicos","cand_va_adespss") or n.startswith("der_participacao_va_")]
    school=[n for n in names if n not in economic]
    require(bool(economic) and bool(school),"Blocos invalidos")
    return {"territorial_economico":economic,"escolar":school}


def permutation(bundle, matrix, kept, counts, base, names, repeats=REPEATS):
    require(len(matrix)==len(counts) and type(repeats) is int and repeats>=2,"Permutacao invalida")
    rng=np.random.default_rng(SEED)
    orders=[rng.permutation(len(matrix)) for _ in range(repeats)]
    groups={n:[n] for n in names}
    groups.update(blocks(names))
    out=[]
    model=bundle["model"]
    for name,cols in groups.items():
        idx=[kept.index(n) for n in cols if n in kept]
        deltas=[]
        for order in orders:
            if idx:
                modified=matrix.copy()
                modified[:,idx]=matrix[order][:,idx]
                prob=calibrated(bundle,model.predict_proba(modified)[:,1])
                deltas.append(losses(counts,prob)-base)
            else:
                deltas.append(np.zeros(2))
        arr=np.array(deltas)
        out.append({"atributo_ou_bloco":name,"atributos":cols,"mantidos":len(idx),
                    "deltas_ponderados":arr[:,0].tolist(),"deltas_municipais":arr[:,1].tolist(),
                    "media_ponderada":float(arr[:,0].mean()),"dp_ponderado":float(arr[:,0].std(ddof=1)),
                    "media_municipal":float(arr[:,1].mean()),"dp_municipal":float(arr[:,1].std(ddof=1))})
    return out


def path_contributions(model,matrix):
    """Exact telescoping of uncalibrated class-1 probability along tree paths."""
    n,d=matrix.shape
    out=np.zeros((n,d))
    baseline=0.
    require(list(model.classes_)==[0,1] and len(model.estimators_)>0,"Floresta invalida")
    for estimator in model.estimators_:
        tree=estimator.tree_
        v=tree.value[:,0,:]
        require(v.shape[1]==2 and (v.sum(axis=1)>0).all(),"No invalido")
        prob=v[:,1]/v.sum(axis=1)
        baseline+=float(prob[0])
        # Iterate nodes with the row membership of the parent. Match sklearn float32 threshold semantics.
        stack=[(0,np.arange(n))]
        x=matrix.astype(np.float32,copy=False)
        while stack:
            node,idx=stack.pop()
            if not len(idx) or tree.children_left[node]==tree.children_right[node]:
                continue
            feature=tree.feature[node]
            require(0<=feature<d,"Indice de feature invalido")
            mask=x[idx,feature].astype(np.float64)<=tree.threshold[node]
            for child,selected in ((tree.children_left[node],idx[mask]),(tree.children_right[node],idx[~mask])):
                out[selected,feature]+=prob[child]-prob[node]
                stack.append((child,selected))
    baseline/=len(model.estimators_)
    out/=len(model.estimators_)
    raw=model.predict_proba(matrix)[:,1]
    error=float(np.max(np.abs(baseline+out.sum(axis=1)-raw)))
    require(error<=1e-10,"Decomposicao das arvores divergente")
    return baseline,out,raw,error


def explain(bundle,frame,groups):
    names=list(bundle["features"]); kept,matrix=transform(bundle,frame)
    counts=weights(groups,list(frame.index))
    with threadpool_limits(limits=1):
        baseline,paths,raw,error=path_contributions(bundle["model"],matrix)
        prob=calibrated(bundle,raw)
        require(np.allclose(prob,z.probabilities(bundle,frame),rtol=0,atol=1e-12),"Inferencia divergente")
        base=losses(counts,prob)
        perm=permutation(bundle,matrix,kept,counts,base,names)
    w=counts.sum(axis=1)
    global_paths=[]
    for name in names:
        values=paths[:,kept.index(name)] if name in kept else np.zeros(len(frame))
        global_paths.append({"atributo":name,"media_abs_municipal":float(np.abs(values).mean()),
                            "media_abs_ponderada":float(np.average(np.abs(values),weights=w)),
                            "media_assinada_municipal":float(values.mean()),
                            "media_assinada_ponderada":float(np.average(values,weights=w))})
    # Three representative contexts selected by calibrated probability rank, not outcome.
    order=np.argsort(prob,kind="stable")
    examples=[]
    for label,i in zip(("baixo","mediano","alto"),(order[0],order[len(order)//2],order[-1])):
        values={name:float(paths[i,kept.index(name)]) if name in kept else 0. for name in names}
        examples.append({"perfil":label,"probabilidade_bruta":float(raw[i]),
                         "probabilidade_calibrada":float(prob[i]),"contribuicoes":values})
    return {"exemplos_contextuais":examples,"atributos":names,"atributos_mantidos":kept,"mdi":importance(bundle["model"],names,kept),
            "permutacao":perm,"contribuicoes":global_paths,"referencia_bruta_arvores":baseline,
            "erro_maximo_aditividade":error,"log_loss_desenvolvimento_ponderado":float(base[0]),
            "log_loss_desenvolvimento_municipal":float(base[1]),
            "probabilidade_media_bruta":float(np.average(raw,weights=w)),
            "probabilidade_media_calibrada":float(np.average(prob,weights=w))}


def validate_results(res):
    names=res["atributos"]; kept=res["atributos_mantidos"]
    require(names==h.f.CONFIGS[h.CONFIG] and len(kept)==len(set(kept)) and set(kept)<=set(names),"Atributos divergentes")
    require([r["atributo"] for r in res["mdi"]]==names and
            [r["atributo"] for r in res["contribuicoes"]]==names,"Inventario divergente")
    for row in res["mdi"]:
        require(row["mantido"]==(row["atributo"] in kept)
                and 0<=row["mdi"]<=1 and (row["mantido"] or row["mdi"]==0),"MDI divergente")
    require(math.isclose(sum(r["mdi"] for r in res["mdi"]),1.,abs_tol=1e-10),"Soma MDI divergente")
    expected={n:[n] for n in names}; expected.update(blocks(names))
    require([r["atributo_ou_bloco"] for r in res["permutacao"]]==list(expected),"Permutacao incompleta")
    for row in res["permutacao"]:
        cols=expected[row["atributo_ou_bloco"]]
        require(row["atributos"]==cols and row["mantidos"]==len(set(cols)&set(kept)),"Blocos divergentes")
        for suffix in ("ponderados","municipais"):
            vals=np.array(row["deltas_"+suffix])
            sing="ponderado" if suffix=="ponderados" else "municipal"
            require(vals.shape==(REPEATS,) and np.isfinite(vals).all()
                    and math.isclose(float(vals.mean()),row["media_"+("ponderada" if sing=="ponderado" else sing)],abs_tol=1e-12)
                    and math.isclose(float(vals.std(ddof=1)),row["dp_"+sing],abs_tol=1e-12),"Permutacao divergente")
    for row in res["contribuicoes"]:
        for s in ("municipal","ponderada"):
            require(0<=row["media_abs_"+s]<=1 and abs(row["media_assinada_"+s])<=row["media_abs_"+s]+1e-12,
                    "Contribuicao invalida")
    require(0<=res["erro_maximo_aditividade"]<=1e-10,"Aditividade divergente")
    examples=res["exemplos_contextuais"]
    require([x["perfil"] for x in examples]==["baixo","mediano","alto"],"Exemplos divergentes")
    for item in examples:
        vals=item["contribuicoes"]
        require(list(vals)==names and all(math.isfinite(v) for v in vals.values())
                and 0<=item["probabilidade_bruta"]<=1 and 0<item["probabilidade_calibrada"]<1
                and math.isclose(res["referencia_bruta_arvores"]+sum(vals.values()),
                                 item["probabilidade_bruta"],abs_tol=1e-10),"Exemplo nao reconciliado")
    equal=res["referencia_bruta_arvores"]+sum(r["media_assinada_ponderada"] for r in res["contribuicoes"])
    require(math.isclose(equal,res["probabilidade_media_bruta"],abs_tol=1e-10),"Media bruta divergente")


def render(res):
    def table(title,items,key,label):
        ranked=sorted(items,key=lambda v:-v[key])
        scale=max(abs(v[key]) for v in ranked) or 1.
        rows=[]
        for row in ranked:
            value=row[key]; width=abs(value)/scale*100
            rows.append(f'<tr><td>{html.escape(row[label])}</td><td>{value:.6f}</td><td><div style="width:{width:.4f}%;height:12px;background:{"#b45309" if value<0 else "#2563eb"}"></div></td></tr>')
        return "<h2>"+title+"</h2><table><tr><th>Atributo</th><th>Valor</th><th>Magnitude (laranja: negativo)</th></tr>"+"".join(rows)+"</table>"
    return ('<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Interpretabilidade 2023</title>'
            '<style>body{font:15px system-ui;max-width:1100px;margin:32px auto;padding:0 20px;color:#172033}table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:left}td:last-child{width:34%}</style>'
            '<h1>Interpretabilidade da Random Forest — 2023</h1><p>Modelo congelado, desenvolvimento in-sample. '
            'Importancias descritivas, nao causais; contribuicoes em probabilidade bruta (nao SHAP). '
            'Permutar atributos isolados pode romper relacoes entre variaveis. Nao representa desempenho independente.</p>'
            +table("Importancia por impureza",res["mdi"],"mdi","atributo")
            +table("Aumento medio de Log Loss — permutacao municipal ponderada",res["permutacao"],"media_ponderada","atributo_ou_bloco")
            +table("Contribuicao absoluta media — probabilidade bruta",res["contribuicoes"],"media_abs_ponderada","atributo")
            + "".join(table("Perfil "+item["perfil"]+" — prob. bruta "+format(item["probabilidade_bruta"],".4f")
                          +" / calibrada "+format(item["probabilidade_calibrada"],".4f"),
                          [{"atributo":k,"valor":v} for k,v in item["contribuicoes"].items()],
                          "valor","atributo") for item in res["exemplos_contextuais"])+"</html>")


def regression(root,log):
    with log.open("x",encoding="utf-8") as out:
        for name,n in TESTS.items():
            result=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p",name,"-v"],
                                  cwd=root,capture_output=True,text=True,errors="replace")
            txt=result.stdout+"\n"+result.stderr
            out.write("\n===== "+name+" =====\n"+txt); out.flush()
            require(result.returncode==0 and re.search(rf"(?m)^Ran {n} tests? in ",txt)
                    and txt.rstrip().endswith("\nOK"),"Regressao reprovada: "+name)
            print(f"APROVADO: {name} | {n}",flush=True)
    return {"modulos":len(TESTS),"testes":sum(TESTS.values()),"log":log.relative_to(root).as_posix(),"sha256":p.sha256(log)}


def run(root):
    root=Path(root).resolve()
    frozen,trace,before=preflight(root)
    code={k:p.sha256(p.safe_path(root,k)) for k in CODE}
    bundle=joblib.load(p.safe_path(root,h.MODEL))
    h.validate_bundle(bundle,frozen)
    groups,x=l.prepare_context(l.read_context(root))
    frame=x.loc[sorted(groups),h.f.CONFIGS[h.CONFIG]]
    require(len(frame)==p.M and g.totals(groups)==tuple(g.CLASSES),"Cobertura divergente")
    res=explain(bundle,frame,groups); validate_results(res)
    print("INTERPRETABILIDADE CALCULADA | 2023 | sem reajuste",flush=True)
    attempt=uuid4().hex
    folder=p.safe_path(root,h.b.REPORTS+"/interpretabilidade_2023_"+attempt)
    for name in ("manifest.json","index.html","regressao.txt"):
        a.cmd(root,"git","check-ignore","-q","--",(folder/name).relative_to(root).as_posix())
    folder.mkdir(exist_ok=False)
    graph=folder/"index.html"; graph.write_text(render(res),encoding="utf-8")
    reg=regression(root,folder/"regressao.txt")
    require(preflight(root)==(frozen,trace,before) and all(p.sha256(p.safe_path(root,k))==v for k,v in code.items()),"Invariancia divergente")
    after=ci.patch(before.decode("utf-8")).encode("utf-8")
    p.safe_path(root,gate.WORKFLOW).write_bytes(after)
    report={"status":"ok","falhas":[],"run_id":p.RUN_ID,"ano":2023,"configuracao":h.CONFIG,
            "registros":p.N,"municipios":p.M,"classes":list(g.CLASSES),"escopo":"explicacao_in_sample",
            "modelo_sha256":h.MODEL_SHA,"congelamento_sha256":h.MANIFEST_SHA,
            "auditoria_etapa10_sha256":RECEIPT_SHA,"desenvolvimento_sha256":p.TRAIN_HASH,
            "particao_teste_lida":False,"modelos_reais_ajustados":0,"uso_prospectivo_autorizado":False,
            "arquivos_operacionais_preservados":len(trace["operacionais_sha256"]),
            "repeticoes_permutacao":REPEATS,"semente":SEED,"metodo_local":"contribuicoes_aditivas_por_caminho_nao_SHAP",
            "resultados":res,"regressao":reg,"html_sha256":p.sha256(graph),
            "codigo_sha256":code,"workflow_sha256":hashlib.sha256(after).hexdigest(),
            "ci_configurado":True,"ci_remoto_confirmado":False,"merge_confirmado":False,
            "etapa10_merge_ci_declarados_pelo_usuario":True}
    h.write_json(folder/"manifest.json",report)
    print("ETAPA 11: APROVADA | 2024 NAO RELIDO | SEM REAJUSTE")
    print("RELATORIO:",folder/"manifest.json")
    print("LOG:",folder/"regressao.txt")
    print("HTML:",graph)
    return report

if __name__=="__main__":
    run(Path.cwd())
