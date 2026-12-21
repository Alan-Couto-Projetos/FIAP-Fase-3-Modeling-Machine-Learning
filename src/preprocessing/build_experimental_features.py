"""Materializacao em memoria, exclusivamente desenvolvimento 2023."""
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
CONFIGS = {'A_contextual': ['cand_populacao', 'cand_pib', 'cand_va_agropecuaria', 'cand_va_industria', 'cand_va_servicos', 'cand_va_adespss', 'cand_escolas_publicas_ativas', 'cand_escolas_municipais_ativas', 'cand_pct_escolas_rurais', 'cand_pct_agua_potavel', 'cand_pct_energia_inexistente', 'cand_pct_esgoto_inexistente', 'cand_pct_banheiro', 'cand_pct_biblioteca_sala_leitura', 'cand_pct_laboratorio_informatica', 'cand_pct_quadra_esportes', 'cand_pct_internet', 'cand_pct_internet_alunos', 'cand_pct_internet_aprendizagem', 'cand_pct_banda_larga', 'cand_pct_alimentacao', 'cand_soma_quantidade_sala_utilizada', 'cand_soma_quantidade_matricula_educacao_basica', 'cand_soma_quantidade_matricula_fundamental_anos_iniciais'], 'B_enriquecida': ['cand_populacao', 'cand_pib', 'cand_va_agropecuaria', 'cand_va_industria', 'cand_va_servicos', 'cand_va_adespss', 'cand_escolas_publicas_ativas', 'cand_escolas_municipais_ativas', 'cand_pct_escolas_rurais', 'cand_pct_agua_potavel', 'cand_pct_energia_inexistente', 'cand_pct_esgoto_inexistente', 'cand_pct_banheiro', 'cand_pct_biblioteca_sala_leitura', 'cand_pct_laboratorio_informatica', 'cand_pct_quadra_esportes', 'cand_pct_internet', 'cand_pct_internet_alunos', 'cand_pct_internet_aprendizagem', 'cand_pct_banda_larga', 'cand_pct_alimentacao', 'cand_soma_quantidade_sala_utilizada', 'cand_soma_quantidade_matricula_educacao_basica', 'cand_soma_quantidade_matricula_fundamental_anos_iniciais', 'der_participacao_va_agropecuaria', 'der_participacao_va_industria', 'der_participacao_va_servicos', 'der_participacao_escolas_municipais', 'der_matriculas_por_sala_utilizada'], 'C_sensibilidade': ['cand_populacao', 'cand_pib', 'cand_va_agropecuaria', 'cand_va_industria', 'cand_va_servicos', 'cand_va_adespss', 'cand_escolas_publicas_ativas', 'cand_escolas_municipais_ativas', 'cand_pct_escolas_rurais', 'cand_pct_agua_potavel', 'cand_pct_energia_inexistente', 'cand_pct_esgoto_inexistente', 'cand_pct_banheiro', 'cand_pct_biblioteca_sala_leitura', 'cand_pct_laboratorio_informatica', 'cand_pct_quadra_esportes', 'cand_pct_internet', 'cand_pct_internet_alunos', 'cand_pct_internet_aprendizagem', 'cand_pct_banda_larga', 'cand_pct_alimentacao', 'cand_soma_quantidade_sala_utilizada', 'cand_soma_quantidade_matricula_educacao_basica', 'cand_soma_quantidade_matricula_fundamental_anos_iniciais', 'der_participacao_va_agropecuaria', 'der_participacao_va_industria', 'der_participacao_va_servicos', 'der_participacao_escolas_municipais', 'der_matriculas_por_sala_utilizada', 'der_pib_por_habitante_referencias_mistas']}
FORMULAS = {'der_pib_por_habitante_referencias_mistas': ('cand_pib', 'cand_populacao'), 'der_participacao_va_agropecuaria': ('cand_va_agropecuaria', 'cand_pib'), 'der_participacao_va_industria': ('cand_va_industria', 'cand_pib'), 'der_participacao_va_servicos': ('cand_va_servicos', 'cand_pib'), 'der_participacao_escolas_municipais': ('cand_escolas_municipais_ativas', 'cand_escolas_publicas_ativas'), 'der_matriculas_por_sala_utilizada': ('cand_soma_quantidade_matricula_educacao_basica', 'cand_soma_quantidade_sala_utilizada')}
SPLIT_FILE = 'divisoes_agrupadas_2023_4d65d780949342a2a867c6bb45015c14.json'
SPLIT_HASH = '16a0a5efe4a45ae5048361dc7125fdac25a067d4e65eb36eece5f20026958e29'
RUN = '60d74b02185e45d792e958871d670158'
BASE = CONFIGS['A_contextual']
KEYS = ['ano','id_municipio','alfabetizado']

def sha(path):
    with open(path,'rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def require(ok, msg):
    if not ok: raise ValueError(msg)

def build(frame):
    require(set(frame.columns)==set(KEYS+BASE) and frame.columns.is_unique,'schema invalido')
    require(frame.ano.eq(2023).all() and len(frame)>0,'ano invalido')
    require(frame.alfabetizado.isin([0,1]).all(),'alvo invalido')
    require(frame.id_municipio.astype(str).str.fullmatch(r'\d{7}').all(),'municipio invalido')
    x=frame[BASE].astype('float64').copy()
    require(not np.isinf(x.to_numpy()).any(),'infinito')
    require(not (x<0).any().any(),'valor negativo')
    require(not (x.groupby(frame.id_municipio).nunique(dropna=False)>1).any().any(),'contexto divergente')
    for name,(a,b) in FORMULAS.items():
        x[name]=x[a]/x[b].where(x[b]>0)
        if 'participacao' in name: require(not (x[name]>1).any(),'proporcao invalida')
    require(not np.isinf(x.to_numpy()).any(),'derivada infinita')
    return x[CONFIGS['C_sensibilidade']]

def load(root):
    root=Path(root).resolve()
    report=root/'reports/analytics/preparacao_ml'/SPLIT_FILE
    require(sha(report)==SPLIT_HASH,'relatorio de splits alterado')
    s=json.loads(report.read_text(encoding='utf-8'))
    for rel,digest in s['entradas_sha256'].items():
        require('ano=2024' not in rel,'holdout proibido')
        require(sha(root/rel)==digest,'hash divergente: '+rel)
    from src.preprocessing.audit_feature_policy import historical_fingerprint
    require(len(historical_fingerprint(root))==29,'historico invalido')
    path=root/f'data/gold_analitica/ml/runs/{RUN}/gold_ml_alunos/ano=2023/data.parquet'
    import pyarrow.parquet as pq
    frame=pq.read_table(path,columns=KEYS+BASE).to_pandas().reset_index(drop=True)
    require(len(frame)==1502809 and frame.id_municipio.nunique()==4871,'cardinalidade')
    require(frame.alfabetizado.value_counts().to_dict()=={0:625382,1:877427},'classes divergentes')
    x=build(frame)
    require(not x.isna().any().any(),'nulos inesperados no snapshot aprovado')
    return x,frame.id_municipio.astype(str),frame.alfabetizado,s

def masks(groups,s,outer,inner=None):
    mapping={r['id_municipio']:r for r in s['atribuicoes']}
    require(len(mapping)==len(s['atribuicoes']) and set(mapping)==set(groups),'mapa divergente')
    require(outer in range(5) and (inner is None or inner in range(3)),'fold invalido')
    ext=groups.map({k:v['fold_externo'] for k,v in mapping.items()})
    require(ext.isin(range(5)).all(),'fold externo invalido')
    if inner is None: return ext.ne(outer),ext.eq(outer)
    eligible=ext.ne(outer)
    inn=groups.map({k:v['folds_internos'].get(str(outer)) for k,v in mapping.items()})
    require(inn[eligible].isin(range(3)).all() and inn[~eligible].isna().all(),'fold interno invalido')
    return eligible & inn.ne(inner),eligible & inn.eq(inner)
