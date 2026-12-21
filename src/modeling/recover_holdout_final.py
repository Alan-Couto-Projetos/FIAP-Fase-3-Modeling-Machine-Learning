"""One controlled continuation after two pre-inference quality failures."""
import argparse
import math
import re
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from src.modeling import recover_holdout as r

h,p,a,c,f = r.h,r.p,r.a,r.c,r.f
require=r.require
TOKEN="AUTORIZO_RECUPERACAO_CONSOLIDADA_2024"
DEST=h.ATTEMPT+"_recuperacao_02"
SECOND=r.RECOVERY+"/inicio.json"
SECOND_SHA="985cada1190331d6f7fdafbb97ab41c66dc183e9330a006eef6097a87cc0b906"
DIAG2=h.b.REPORTS+"/diagnostico_derivadas_2024_340ac02984454426b12d2f4c74ed1704.json"
DIAG2_SHA="a27442aebc62acdde5e71c411d94649ddd1ff737569bc08818b2f11abdbac4a0"
REC_CODE="src/modeling/recover_holdout.py"
REC_SHA="59d9673863b4ad260ee94147211e52e8054ec95f8920236ab970f34abf9436a2"
KEY="5204250"
N=97
ECON={"cand_pib":69505000,"cand_va_agropecuaria":95420000,
      "cand_va_industria":-477324000,"cand_va_servicos":95657000}
DER={"der_participacao_va_agropecuaria":"cand_va_agropecuaria",
     "der_participacao_va_industria":"cand_va_industria",
     "der_participacao_va_servicos":"cand_va_servicos"}
FORMULAS={name:f.FORMULAS[name] for name in f.CONFIGS[h.CONFIG] if name in f.FORMULAS}


def validate_diagnostic(d):
    require((d["ano"],d["holdout_sha256"],d["municipios"],d["registros"])==
            (2024,r.HOLDOUT_SHA,r.M,sum(h.CLASSES)),"Diagnostico derivadas divergente")
    require(all(d[k] is False for k in ("alvo_consultado","inferencia_executada","modelo_reajustado")),
            "Diagnostico fora do escopo")
    items=d["diagnostico"]
    require([i["atributo"] for i in items]==list(FORMULAS),"Inventario derivadas divergente")
    for item in items:
        name=item["atributo"]
        above=int(name in DER and name!=r.DERIVED)
        negative=int(name==r.DERIVED)
        require((item["acima_de_um"],item["negativos"],item["denominador_zero"],item["nao_finitos"])==
                (above,negative,0,0),"Anomalia derivada inesperada: "+name)
        details=item["detalhes"]
        require(len(details)==above+negative,"Detalhes divergentes")
        if details:
            q=details[0]; num=ECON[DER[name]]; den=ECON["cand_pib"]
            require(q["id_municipio"]==KEY and q["registros_afetados"]==N
                    and q["numerador"]==num and q["denominador"]==den
                    and q["proporcao"]==num/den and q["origem_economica_conferida"] is True,
                    "Evidencia da razao divergente")


def validate_second(obj):
    require(obj["autorizacao_explicita_declarada"] is True
            and obj["tentativa_original"]==r.FIRST and obj["tentativa_original_sha256"]==r.FIRST_SHA
            and obj["diagnostico_sha256"]==r.DIAG_SHA and obj["holdout_sha256"]==r.HOLDOUT_SHA
            and obj["modelo_sha256"]==h.MODEL_SHA,"Recuperacao 01 divergente")


def validate_source(rows, key=KEY, economic=ECON):
    require(len(rows)==1,"Registro Bronze ausente ou duplicado")
    row=rows[0]
    require(row[:2]==(key,2021) and list(row[2:])==list(economic.values()),
            "Valores economicos nao coincidem com Bronze")
    return dict(economic)


def source_values(path):
    import duckdb
    with duckdb.connect(":memory:") as con:
        rows=con.execute("""
           SELECT id_municipio,ano,pib,va_agropecuaria,va_industria,va_servicos
           FROM read_parquet(?, hive_partitioning=false)
           WHERE id_municipio=? AND ano=2021
        """,[str(path),KEY]).fetchall()
    return validate_source(rows)


def prepare_context(rows, economic, key=KEY, count=N, expected_classes=h.CLASSES, expected_m=r.M):
    # All raw feature invariants remain unchanged; only the one signed VA is allowed.
    require(set(economic)==set(ECON) and economic["cand_pib"]>0
            and economic["cand_va_industria"]<0 and
            economic["cand_va_agropecuaria"]>economic["cand_pib"] and
            economic["cand_va_servicos"]>economic["cand_pib"],"Excecao economica invalida")
    groups,records,signed={},{},0
    for row in rows:
        require(len(row)==5+3*len(f.BASE),"Projecao divergente")
        year,k,n,n0,n1=row[:5]
        require(type(year) is int and year==2024,"Ano invalido")
        require(isinstance(k,str) and re.fullmatch("[0-9]{7}",k) and k not in groups,
                "Municipio invalido ou duplicado")
        require(all(type(v) is int and v>=0 for v in (n,n0,n1)) and n>0 and n0+n1==n,"Alvo invalido")
        groups[k]=(n0,n1); record={}
        for i,col in enumerate(f.BASE):
            lo,hi,valid=row[5+3*i:8+3*i]
            require(type(valid) is int and valid==n and lo is not None and hi is not None
                    and math.isfinite(lo) and math.isfinite(hi) and lo==hi,"Contexto invalido: "+col)
            if lo<0:
                require(k==key and col==r.SIGNED and lo==economic[col] and n==count,
                        "Valor negativo nao autorizado: "+col)
                signed+=1
            if col.startswith("cand_pct_"): require(lo<=100,"Percentual invalido")
            if k==key and col in economic:
                require(lo==economic[col] and n==count,"Valor economico nao reconciliado: "+col)
            record[col]=float(lo)
        records[k]=record
    require(len(groups)==expected_m and h.g.totals(groups)==tuple(expected_classes)
            and signed==1 and key in groups,"Cobertura, classes ou excecao divergentes")
    x=pd.DataFrame.from_dict(records,orient="index",columns=f.BASE).sort_index()
    # No new feature transformation: use exact original formulas; diagnostic proved all denominators positive.
    for name,(num,den) in FORMULAS.items():
        require((x[den]>0).all(),"Denominador invalido: "+name)
        x[name]=x[num]/x[den].where(x[den]>0)
        require(np.isfinite(x[name].to_numpy()).all(),"Razao nao finita: "+name)
        negative=set(x.index[x[name]<0])
        above=set(x.index[x[name]>1]) if "participacao" in name else set()
        require(negative==({key} if name==r.DERIVED else set()),"Sinal inesperado: "+name)
        require(above==({key} if name in DER and name!=r.DERIVED else set()),
                "Proporcao inesperada: "+name)
        if name in DER:
            require(x.loc[key,name]==economic[DER[name]]/economic["cand_pib"],
                    "Razao economica nao reconciliada")
    require(list(x.columns)==f.CONFIGS[h.CONFIG] and np.isfinite(x.to_numpy()).all(),"Features divergentes")
    return groups,x


def run(root,token):
    require(token==TOKEN,"Autorizacao de recuperacao ausente")
    root=Path(root).resolve()
    dest=p.safe_path(root,DEST)
    require(not dest.exists() and all(not p.safe_path(root,d+"/manifest.json").exists()
                    for d in (h.ATTEMPT,r.RECOVERY)),"Avaliacao concluida ou recuperacao existente")
    for path,digest in ((r.ORIGINAL_CODE,r.ORIGINAL_SHA),(REC_CODE,REC_SHA)):
        require(h.gate.same_text_hash(p.safe_path(root,path).read_bytes(),digest),"Codigo anterior alterado")
    r.validate_first(c.read_pinned(root,r.FIRST,r.FIRST_SHA))
    r.validate_diagnostic(c.read_pinned(root,r.DIAG,r.DIAG_SHA))
    validate_second(c.read_pinned(root,SECOND,SECOND_SHA))
    validate_diagnostic(c.read_pinned(root,DIAG2,DIAG2_SHA))
    frozen,trace,digest=h.preflight(root)
    require(digest==r.HOLDOUT_SHA,"Holdout divergente")
    source_digest=r.source_metadata(c.read_pinned(root,p.BRONZE,p.PINNED[p.BRONZE]))
    source=p.safe_path(root,r.SOURCE); holdout=p.safe_path(root,h.HOLDOUT)
    require(p.sha256(source)==source_digest and p.sha256(holdout)==digest,"Artefato alterado")
    a.cmd(root,"git","check-ignore","-q","--",(dest/"manifest.json").relative_to(root).as_posix())
    dest.mkdir(exist_ok=False)
    evidence={r.FIRST:r.FIRST_SHA,r.DIAG:r.DIAG_SHA,SECOND:SECOND_SHA,DIAG2:DIAG2_SHA}
    h.write_json(dest/"inicio.json",{"autorizacao_explicita_declarada":True,
        "inicio_utc":datetime.now(timezone.utc).isoformat(),"evidencias_sha256":evidence,
        "holdout_sha256":digest,"modelo_sha256":h.MODEL_SHA,"motivo":"correcao de dominio economico comprovado"})
    economic=source_values(source)
    require(r.verify_provenance(holdout,source)==(KEY,ECON[r.SIGNED],N),"Proveniencia e defasagem divergentes")
    groups,x=prepare_context(h.read_rows(holdout),economic)
    require(p.sha256(holdout)==digest and p.sha256(source)==source_digest
            and p.sha256(p.safe_path(root,h.MODEL))==h.MODEL_SHA,"Entradas alteradas")
    bundle=h.joblib.load(p.safe_path(root,h.MODEL))
    h.validate_bundle(bundle,frozen)
    h.write_json(dest/"validacao_contexto.json",{
        "status":"ok","municipios":len(groups),"registros":sum(h.CLASSES),
        "origem_economica_conferida":True,"registros_excecao":N,
        "valores_modificados":0,"formula_alterada":False,"inferencia_iniciada":False})
    h.write_json(dest/"inicio_inferencia.json",{"inicio_utc":datetime.now(timezone.utc).isoformat(),
        "modelo_sha256":h.MODEL_SHA,"holdout_sha256":digest})
    result=h.score(groups,x,bundle)
    require(h.gate.verify(root)[0]==trace and p.sha256(holdout)==digest and p.sha256(source)==source_digest
            and p.sha256(p.safe_path(root,h.MODEL))==h.MODEL_SHA
            and p.sha256(p.safe_path(root,h.MANIFEST))==h.MANIFEST_SHA
            and all(p.sha256(p.safe_path(root,k))==v for k,v in evidence.items()),"Entradas modificadas")
    result.update(status="ok",ano=2024,ano_treino=2023,run_id=p.RUN_ID,
        estrategia="retrospectiva_controlada",configuracao=h.CONFIG,limiar=h.THRESHOLD,
        classe_0=h.CLASSES[0],classe_1=h.CLASSES[1],registros=sum(h.CLASSES),municipios=len(groups),
        prior_2023=h.PRIOR,metrica_primaria="log_loss",teste_2024_autorizado=True,
        particao_teste_lida=True,modelos_ajustados=0,preprocessamentos_ajustados=0,
        calibradores_ajustados=0,uso_prospectivo_autorizado=False,
        arquivos_operacionais_preservados=len(trace["operacionais_sha256"]),
        modelo_sha256=h.MODEL_SHA,congelamento_sha256=h.MANIFEST_SHA,holdout_sha256=digest,
        codigo_sha256=p.sha256(p.safe_path(root,"src/modeling/recover_holdout_final.py")),
        recuperacao={"evidencias_sha256":evidence,"bronze_pib_sha256":source_digest,
            "ano_referencia_pib":2021,"municipios_excecao":1,"registros_afetados":N,
            "atributos_derivados_excecao":list(DER),"valores_modificados":0,
            "municipios_excluidos":0,"formula_alterada":False,
            "metricas_anteriores_reportadas":False,"origem_economica_conferida":True},
        fim_utc=datetime.now(timezone.utc).isoformat(),falhas=[])
    h.write_json(dest/"manifest.json",result)
    print("AVALIACAO TEMPORAL CONCLUIDA | SEM REAJUSTE")
    print("LOG LOSS:",result["modelo"]["metricas_limiar_050"]["log_loss"])
    print("GANHO BASELINE:",result["ganho_log_loss"])
    print("RELATORIO:",dest/"manifest.json")
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--autorizar-recuperacao",required=True,choices=[TOKEN])
    run(Path.cwd(),cli.parse_args().autorizar_recuperacao)
