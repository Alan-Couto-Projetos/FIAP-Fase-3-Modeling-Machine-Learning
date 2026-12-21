"""10.2: freeze retrospective model using 2023 only; never authorize holdout."""
import json, math, hashlib, os, shutil, tempfile
from pathlib import Path
from uuid import uuid4
import numpy as np
import joblib
from sklearn.ensemble import RandomForestClassifier
from threadpoolctl import threadpool_limits
from src.modeling import optimize_forest as o
from src.preprocessing.ml_preprocessing_pipeline import make_preprocessor
rf,l,b,g,p,c,a,gate=o.rf,o.l,o.b,o.g,o.p,o.c,o.a,o.gate
require=p.require
RECEIPT=b.REPORTS+'/otimizacao_2023_2df55e1b3e08455095042512e54ca41b.json'
SHA='818a877f68d35affc146526b7b96fcf87903e19309e29196cbaac29da841dd94'
CODE_SHA='cac9a891733a0b67eac87f42686f9d44fc0d1f378a72b440f0912cf9adad0a91'
PARAMS=(12,.0025)
THRESHOLD=.6

def validate(r):
    require(r['status']=='ok' and r['ano']==2023 and r['configuracao']==o.CONFIG and r['auditoria_sha256']==o.SHA,'Escopo invalido')
    for k in ('particao_teste_lida','teste_2024_autorizado','modelo_final_congelado','uso_prospectivo_autorizado'):
        require(r[k] is False,'Gate aberto: '+k)
    require((r['florestas'],r['calibradores'],r['arvores'])==(65,5,4160),'Contagens divergentes')
    folds=r['folds']; require([f['fold_externo'] for f in folds]==list(range(5)),'Folds invalidos')
    require(sum(f['registros'] for f in folds)==p.N,'Massa divergente')
    winners=[]
    for f in folds:
        losses={(z['max_depth'],z['min_weight_fraction_leaf']):z['log_loss'] for z in f['busca_interna']}
        require(set(losses)==set(o.GRID) and all(math.isfinite(v) and v>=0 for v in losses.values()),'Grade invalida')
        winner=min(o.GRID,key=lambda v:(losses[v],v[0],-v[1])); winners.append(winner)
        require(f['parametros']==rf.spec(winner) and f['limiar_ajustado']['threshold']==THRESHOLD,'Selecao divergente')
    require(winners.count(PARAMS)==4,'Maioria divergente')
    for kind in ('bruto','calibrado'):
        loss=sum(f[kind]['log_loss']*f['registros'] for f in folds)/p.N
        require(math.isclose(loss,r[kind+'_oof']['log_loss'],abs_tol=1e-12),'Perda divergente')
    require(r['calibrado_oof']['log_loss']<r['bruto_oof']['log_loss']<r['referencia_floresta_B'],'Ganho ausente')

def fit_final(x,groups,outer):
    keys=set(groups); require(set(outer)==keys and set(outer.values())==set(range(5)),'Mapa invalido')
    rows=[]
    for i in range(5):
        va={k for k in keys if outer[k]==i}; tr=keys-va
        xt,xv,counts,order,_=rf.preprocess(x,groups,tr,va,o.CONFIG)
        rows.extend(l.predicted_rows(groups,order,o.predict(xt,xv,counts,PARAMS)))
    require(len(rows)==len(keys) and sum(r[0]+r[1] for r in rows)==sum(sum(v) for v in groups.values()),'Cobertura invalida')
    cal=o.calibrator(rows)
    order=sorted(keys); cols=rf.f.CONFIGS[o.CONFIG]; frame=x.loc[order,cols]
    require(np.isfinite(frame.to_numpy(dtype=float)).all(),'Dados invalidos')
    prep=make_preprocessor(o.CONFIG,scale=False); z=prep.fit_transform(frame)
    counts=np.array([groups[k] for k in order],dtype=float); w=counts.ravel(); mask=w>0
    model=RandomForestClassifier(n_estimators=64,bootstrap=False,max_features='sqrt',random_state=42,n_jobs=1,**rf.spec(PARAMS))
    with threadpool_limits(limits=1):
        model.fit(np.repeat(z,2,axis=0)[mask],np.tile([0,1],len(order))[mask],sample_weight=w[mask])
    bundle={'preprocessor':prep,'model':model,'calibrator':cal,'features':cols,'threshold':THRESHOLD}
    return bundle,{'registros':int(w.sum()),'municipios':len(order),'calibracao_coef':float(cal.coef_[0,0]),'calibracao_intercept':float(cal.intercept_[0]),'florestas':6,'arvores':384,'calibradores':1}

def probabilities(bundle,frame):
    z=bundle['preprocessor'].transform(frame.loc[:,bundle['features']]); raw=np.clip(bundle['model'].predict_proba(z)[:,1],rf.EPS,1-rf.EPS)
    logits=np.log(raw)-np.log1p(-raw)
    return np.clip(bundle['calibrator'].predict_proba(logits.reshape(-1,1))[:,1],rf.EPS,1-rf.EPS)

def run(root):
    a.cmd(root,'git','merge-base','--is-ancestor','73d2946','HEAD')
    before,contract=gate.verify(root)
    receipt=c.read_pinned(root,RECEIPT,SHA); validate(receipt)
    require(gate.same_text_hash(p.safe_path(root,'src/modeling/optimize_forest.py').read_bytes(),CODE_SHA),'Codigo otimizacao alterado')
    prior=c.read_pinned(root,o.RECEIPT,o.SHA); p.approved(prior)
    require(prior['rastreabilidade']==before,'Rastreabilidade divergente')
    for rel,digest in prior['codigo_sha256'].items():
        require(gate.same_text_hash(p.safe_path(root,rel).read_bytes(),digest),'Codigo alterado: '+rel)
    for rel,digest in o.audit.PINS.items(): c.read_pinned(root,rel,digest)
    splits=c.read_pinned(root,a.SPLIT,a.SPLIT_SHA); a.validate_split(splits,contract)
    baseline=l.baseline_receipt(root,before)
    groups,x=l.prepare_context(l.read_context(root)); outer,inner=b.reconcile(groups,splits)
    l.reconcile_baseline(baseline,groups,outer,inner)
    bundle,stats=fit_final(x,groups,outer)
    require(stats['registros']==p.N and stats['municipios']==p.M,'Cobertura divergente')
    require(gate.verify(root)==(before,contract),'Entradas alteradas')
    folder=p.safe_path(root,b.REPORTS); name='congelamento_2023_'+uuid4().hex
    dest=folder/name; a.cmd(root,'git','check-ignore','-q','--',(dest/'modelo.joblib').relative_to(root).as_posix())
    temp=Path(tempfile.mkdtemp(prefix='.freeze_',dir=folder))
    try:
        model=temp/'modelo.joblib'; joblib.dump(bundle,model,compress=3)
        sample=x.iloc[:20]; require(np.array_equal(probabilities(bundle,sample),probabilities(joblib.load(model),sample)),'Roundtrip divergente')
        report=dict(stats,status='ok',ano=2023,configuracao=o.CONFIG,parametros=rf.spec(PARAMS),limiar=THRESHOLD,modelo_final_congelado=True,particao_teste_lida=False,teste_2024_autorizado=False,uso_prospectivo_autorizado=False,otimizacao_sha256=SHA,modelo_sha256=p.sha256(model),modelo_relativo=(dest/'modelo.joblib').relative_to(root).as_posix(),rastreabilidade=before,protocolo={'ano_teste':2024,'metrica_primaria':'log_loss','classe_positiva':1,'sem_reajuste':True,'baseline':'prior de 2023','avaliacao_municipal':True,'autorizacao_explicita_necessaria':True})
        report['codigo_sha256']={rel:p.sha256(p.safe_path(root,rel)) for rel in ('src/modeling/freeze_forest.py','src/modeling/optimize_forest.py')}
        (temp/'manifest.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
        os.rename(temp,dest)
    finally:
        if temp.exists(): shutil.rmtree(temp)
    print('MODELO CONGELADO | 2024 BLOQUEADO'); print('RELATORIO:',dest/'manifest.json')

if __name__=='__main__': run(Path.cwd().resolve())
