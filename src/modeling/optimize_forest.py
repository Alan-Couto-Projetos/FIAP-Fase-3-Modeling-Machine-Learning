"""10.1: busca direcionada, calibracao e limiar, somente desenvolvimento 2023."""
import json, math, statistics
from pathlib import Path
from uuid import uuid4
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits
from src.modeling import audit_modeling as audit
rf,l,b,g,p,c,a,gate = audit.rf,audit.l,audit.b,audit.g,audit.p,audit.c,audit.a,audit.gate
require=p.require
GRID=((9,.005),(9,.0025),(12,.005),(12,.0025))
CONFIG='B_enriquecida'
RECEIPT=b.REPORTS+'/auditoria_modelagem_2023_5b39c8756a904a6ca02bd0643b4b7033.json'
SHA='0af35bc121de803715ddae9210a7f49669330392e0f11f26a06b47027f9bd3ed'
THRESHOLDS=(.35,.4,.45,.5,.55,.6,.65)

def predict(xt,xv,counts,params):
    require(params in GRID,'Grade invalida')
    require(np.isfinite(xt).all() and np.isfinite(xv).all() and np.isfinite(counts).all() and (counts>=0).all() and (counts==np.floor(counts)).all() and (counts.sum(axis=0)>0).all(),'Dados invalidos')
    w=counts.ravel(); mask=w>0
    model=RandomForestClassifier(n_estimators=64,bootstrap=False,max_features='sqrt',random_state=42,n_jobs=1,**rf.spec(params))
    with threadpool_limits(limits=1):
        model.fit(np.repeat(xt,2,axis=0)[mask],np.tile([0,1],len(xt))[mask],sample_weight=w[mask])
        prob=model.predict_proba(xv)[:,1]
    require(np.isfinite(prob).all() and list(model.classes_)==[0,1],'Predicao invalida')
    return np.clip(prob,rf.EPS,1-rf.EPS)

def calibrator(rows):
    rf.log_loss(rows)
    probs=np.array([r[2] for r in rows]); z=np.log(probs)-np.log1p(-probs)
    w=np.array([r[:2] for r in rows],dtype=float).ravel(); mask=w>0
    model=LogisticRegression(C=1,solver='lbfgs',max_iter=1000)
    model.fit(np.repeat(z,2).reshape(-1,1)[mask],np.tile([0,1],len(rows))[mask],sample_weight=w[mask])
    require(model.n_iter_[0]<1000,'Calibracao nao convergiu')
    return model

def apply_calibration(model,rows):
    probs=np.array([r[2] for r in rows]); z=np.log(probs)-np.log1p(-probs)
    pred=np.clip(model.predict_proba(z.reshape(-1,1))[:,1],rf.EPS,1-rf.EPS)
    return [(r[0],r[1],float(v)) for r,v in zip(rows,pred)]

def threshold_metrics(rows,t):
    rf.log_loss(rows)
    tn=fp=fn=tp=0
    for n0,n1,v in rows:
        if v>=t: fp+=n0; tp+=n1
        else: tn+=n0; fn+=n1
    return {'threshold':t,'balanced_accuracy':(tn/(tn+fp)+tp/(tp+fn))/2,'matriz_confusao':[[tn,fp],[fn,tp]]}

def experiment(x,groups,outer,inner):
    keys=set(groups); require(set(outer)==keys and set(outer.values())==set(range(g.EXTERNAL)) and set(inner)==set(range(g.EXTERNAL)),'Mapa invalido')
    raw_all=[]; cal_all=[]; folds=[]
    for i in range(g.EXTERNAL):
        va={k for k in keys if outer[k]==i}; tr=keys-va
        require(set(inner[i])==tr and set(inner[i].values())==set(range(g.INTERNAL)),'Mapa interno invalido')
        candidates={v:[] for v in GRID}
        for j in range(g.INTERNAL):
            iv={k for k in tr if inner[i][k]==j}; it=tr-iv
            xt,xv,counts,order,_=rf.preprocess(x,groups,it,iv,CONFIG)
            for v in GRID:
                candidates[v].extend(l.predicted_rows(groups,order,predict(xt,xv,counts,v)))
        losses={v:rf.log_loss(rows) for v,rows in candidates.items()}
        best=min(GRID,key=lambda v:(losses[v],v[0],-v[1]))
        model=calibrator(candidates[best]); calibrated_inner=apply_calibration(model,candidates[best])
        # Calibration and threshold are fitted on inner OOF only; external labels never tune them.
        t=max(THRESHOLDS,key=lambda t:(threshold_metrics(calibrated_inner,t)['balanced_accuracy'],-abs(t-.5),-t))
        xt,xv,counts,order,_=rf.preprocess(x,groups,tr,va,CONFIG)
        raw=l.predicted_rows(groups,order,predict(xt,xv,counts,best)); cal=apply_calibration(model,raw)
        folds.append({'fold_externo':i,'parametros':rf.spec(best),'busca_interna':[dict(rf.spec(v),log_loss=losses[v]) for v in GRID], 'calibracao':{'coef':float(model.coef_[0,0]),'intercept':float(model.intercept_[0])},'bruto':b.evaluate(raw),'calibrado':b.evaluate(cal),'limiar_ajustado':threshold_metrics(cal,t),'registros':sum(r[0]+r[1] for r in raw)})
        raw_all.extend(raw); cal_all.extend(cal)
        print('Fold',i,'bruto',folds[-1]['bruto']['log_loss'],'calibrado',folds[-1]['calibrado']['log_loss'],flush=True)
    require(len(raw_all)==len(keys) and sum(r[0]+r[1] for r in raw_all)==sum(sum(v) for v in groups.values()),'Cobertura divergente')
    return {'folds':folds,'bruto_oof':b.evaluate(raw_all),'calibrado_oof':b.evaluate(cal_all),'municipal_bruto':b.municipal_errors(raw_all),'municipal_calibrado':b.municipal_errors(cal_all),'florestas':g.EXTERNAL*(g.INTERNAL*len(GRID)+1),'calibradores':g.EXTERNAL,'arvores':64*g.EXTERNAL*(g.INTERNAL*len(GRID)+1)}

def run(root):
    a.cmd(root,'git','merge-base','--is-ancestor','73d2946','HEAD')
    before,contract=gate.verify(root)
    receipt=c.read_pinned(root,RECEIPT,SHA); p.approved(receipt)
    require(receipt['regressao']['testes']==358 and receipt['particao_teste_lida'] is False and receipt['teste_2024_autorizado'] is False and receipt['rastreabilidade']==before,'Auditoria divergente')
    for rel,digest in receipt['codigo_sha256'].items():
        require(gate.same_text_hash(p.safe_path(root,rel).read_bytes(),digest),'Codigo alterado: '+rel)
    for rel,digest in audit.PINS.items(): c.read_pinned(root,rel,digest)
    splits=c.read_pinned(root,a.SPLIT,a.SPLIT_SHA); a.validate_split(splits,contract)
    baseline=l.baseline_receipt(root,before)
    require(contract['configuracoes_candidatas']==rf.f.CONFIGS,'Contrato divergente')
    groups,x=l.prepare_context(l.read_context(root)); outer,inner=b.reconcile(groups,splits)
    l.reconcile_baseline(baseline,groups,outer,inner)
    result=experiment(x,groups,outer,inner)
    require(gate.verify(root)==(before,contract),'Entradas alteradas')
    result.update(status='ok',ano=2023,configuracao=CONFIG,particao_teste_lida=False,teste_2024_autorizado=False,modelo_final_congelado=False,uso_prospectivo_autorizado=False,auditoria_sha256=SHA,referencia_floresta_B=.665149561587464,escopo='desenvolvimento; selecao definitiva pendente')
    path=p.safe_path(root,b.REPORTS+'/otimizacao_2023_'+uuid4().hex+'.json')
    a.cmd(root,'git','check-ignore','-q','--',path.relative_to(root).as_posix())
    with path.open('x',encoding='utf-8') as out: json.dump(result,out,indent=2,allow_nan=False)
    print('RELATORIO:',path)

if __name__=='__main__': run(Path.cwd().resolve())
