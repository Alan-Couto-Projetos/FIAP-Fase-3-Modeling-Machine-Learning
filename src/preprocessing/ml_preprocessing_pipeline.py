"""Transformacoes ajustadas apenas no treino; nenhum classificador."""
import json
from pathlib import Path
from uuid import uuid4
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.feature_selection import VarianceThreshold
from sklearn.preprocessing import StandardScaler
from .build_experimental_features import CONFIGS,load,masks,require,RUN

def make_preprocessor(config,scale=True):
    cols=CONFIGS[config]
    steps=[('imputer',SimpleImputer(strategy='median',keep_empty_features=True)),('constant',VarianceThreshold())]
    if scale: steps.append(('scale',StandardScaler()))
    return Pipeline([('numeric',ColumnTransformer([('values',Pipeline(steps),cols)],remainder='drop'))])

def audit_fold(x,g,y,s,config,outer,inner=None,scale=True):
    tr,va=masks(g,s,outer,inner)
    require(not set(g[tr]) & set(g[va]),'sobreposicao')
    require(set(y[tr])=={0,1} and set(y[va])=={0,1},'classe ausente')
    cols=CONFIGS[config]
    train=x.loc[tr,cols]; val=x.loc[va,cols]
    require(not train.isna().all().any(),'atributo totalmente nulo no treino')
    p=make_preprocessor(config,scale)
    p.fit(train)
    # Transformar em blocos limita memoria; nenhum ajuste na validacao.
    for subset in (train,val):
        for start in range(0,len(subset),100000):
            require(np.isfinite(p.transform(subset.iloc[start:start+100000])).all(),'saida invalida')
    fitted=p.named_steps['numeric'].named_transformers_['values']
    kept=np.array(cols)[fitted.named_steps['constant'].get_support()].tolist()
    corr=train.corr().abs(); pairs=[(a,b) for i,a in enumerate(cols) for b in cols[i+1:] if corr.loc[a,b]>=.95]
    return dict(config=config,outer=outer,inner=inner,scale=scale,treino=int(tr.sum()),validacao=int(va.sum()),atributos_mantidos=kept,pares_correlacao_alta=pairs)

def main():
    root=Path.cwd(); x,g,y,s=load(root)
    results=[]
    # Smoke real: todas as configuracoes, uma divisao externa e uma interna.
    for config in CONFIGS:
        for inner in (None,0):
            results.append(audit_fold(x,g,y,s,config,0,inner))
    from .audit_feature_policy import historical_fingerprint
    require(len(historical_fingerprint(root))==29,'historico invalido')
    out=root/'reports/analytics/preparacao_ml'/f'preprocessamento_2023_{uuid4().hex}.json'
    out.write_text(json.dumps(dict(status='ok',run_id=RUN,registros=len(x),municipios=g.nunique(),auditorias=results,treino_autorizado=False,particao_teste_lida=False),indent=2),encoding='utf-8')
    print('ETAPAS 08.2 E 08.3: APROVADAS | 6 auditorias | treino bloqueado'); print(out)
if __name__=='__main__': main()
