"""Recover one failed temporal assessment: verify signed industrial GVA at source."""
import argparse
import math
import re
from pathlib import Path
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from src.modeling import evaluate_holdout as h

p, a, c, f = h.p, h.a, h.c, h.f
require = h.require
DIAG = h.b.REPORTS + "/diagnostico_contexto_2024_2810c861f342417092aa079048e91c65.json"
DIAG_SHA = "9c816686f31d39d9510b1097aa25b14c63d3216d09f4dd95aa033d24acd82480"
FIRST = h.ATTEMPT + "/inicio.json"
FIRST_SHA = "84dac06fc83e1bd497f60e2ddb49ff146745e3029f51b03c53d3642656bcce53"
ORIGINAL_CODE = "src/modeling/evaluate_holdout.py"
ORIGINAL_SHA = "de104e36964ed89205f68c5e591826653e4359f6dafb7740e26848802c27cb8d"
HOLDOUT_SHA = "c3fb839f8b535b61a9e7bbed236e998aec09331a00bfb70df478af93fdbece07"
RECOVERY = h.ATTEMPT + "_recuperacao_01"
SOURCE = f"data/bronze_complementar/runs/{p.RUN_ID}/pib_municipal/data.parquet"
SIGNED = "cand_va_industria"
DERIVED = "der_participacao_va_industria"
M = 5517
TOKEN = "AUTORIZO_RECUPERACAO_RETROSPECTIVA_2024"
FLAGS = ("municipios_negativos","municipios_nao_finitos","municipios_divergentes",
         "municipios_parcialmente_nulos","municipios_integralmente_nulos","municipios_percentual_invalido")


def validate_diagnostic(d):
    require((d["ano"],d["holdout_sha256"],d["registros"],d["municipios"],d["atributos_analisados"]) ==
            (2024,HOLDOUT_SHA,sum(h.CLASSES),M,len(f.BASE)), "Diagnostico divergente")
    require(all(d[k] is False for k in ("alvo_consultado","modelo_reajustado","metricas_calculadas")),
            "Diagnostico fora do escopo")
    items = d["diagnostico"]
    require(len(items)==len(f.BASE) and [x["atributo"] for x in items]==f.BASE, "Inventario divergente")
    for item in items:
        require(set(item)=={"atributo",*FLAGS},"Flags divergentes")
        for flag in FLAGS:
            expected = int(item["atributo"]==SIGNED and flag=="municipios_negativos")
            require(type(item[flag]) is int and item[flag]==expected, "Anomalia imprevista")


def validate_first(first):
    require(first["autorizacao_explicita_declarada"] is True and
            first["modelo_sha256"]==h.MODEL_SHA and first["holdout_sha256_esperado"]==HOLDOUT_SHA
            and first["manifesto_congelamento_sha256"]==h.MANIFEST_SHA,"Tentativa original divergente")


def source_metadata(bronze):
    p.approved(bronze)
    require(bronze["publicado"] is True and bronze["run_id"]==p.RUN_ID,"Bronze divergente")
    entries=[e for e in bronze["consultas"] if e["fonte"]=="pib"]
    require(len(entries)==1,"Metadados PIB divergentes")
    e=entries[0]
    require(e["arquivo"]=="pib_municipal/data.parquet" and e["tabela"]=="basedosdados.br_ibge_pib.municipio"
            and e["sql_sha256"]==next(x["sql_sha256"] for x in p.SOURCES if x["fonte"]=="pib")
            and re.fullmatch("[0-9a-f]{64}",e["sha256"]) is not None,"Proveniencia PIB divergente")
    return e["sha256"]


def verify_source_rows(negative, origin):
    """A single negative, homogeneous contextual row must match its pinned source."""
    require(len(negative)==1,"Quantidade de municipios negativos divergente")
    year,key,lag_min,lag_max,n,valid,lag_valid,lo,hi=negative[0]
    require(year==2024 and isinstance(key,str) and re.fullmatch("[0-9]{7}",key)
            and lag_min==lag_max==2021 and type(n) is int and n>0 and valid==lag_valid==n
            and lo is not None and hi is not None and math.isfinite(lo) and math.isfinite(hi)
            and lo==hi and lo<0,"Valor negativo contextual invalido")
    require(len(origin)==1 and origin[0][0]==key and origin[0][1]==2021
            and origin[0][2] is not None and math.isfinite(origin[0][2]) and origin[0][2]==lo,
            "VA negativo nao reconciliado com extracao Bronze")
    return key,lo,n


def verify_provenance(holdout, bronze):
    """No target, probability or score in either provenance query."""
    import duckdb
    with duckdb.connect(":memory:") as con:
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        negative=con.execute("""
        SELECT ano,id_municipio,MIN(ano_pib),MAX(ano_pib),COUNT(*),
               COUNT(cand_va_industria),COUNT(ano_pib),MIN(cand_va_industria),MAX(cand_va_industria)
        FROM read_parquet(?, hive_partitioning=false)
        GROUP BY ano,id_municipio HAVING MIN(cand_va_industria)<0
        """,[str(holdout)]).fetchall()
        require(len(negative)==1,"Quantidade de municipios negativos divergente")
        origin=con.execute("""
        SELECT id_municipio,ano,va_industria FROM read_parquet(?, hive_partitioning=false)
        WHERE id_municipio=? AND ano=2021
        """,[str(bronze),negative[0][1]]).fetchall()
    return verify_source_rows(negative,origin)


def prepare_context(rows, approved, expected_classes=h.CLASSES, expected_m=M):
    """Original mathematical formulas; signed GVA accepted only with exact source proof."""
    key_approved, value_approved, count_approved = approved
    groups, records, signed = {}, {}, 0
    for row in rows:
        require(len(row)==5+3*len(f.BASE),"Projecao divergente")
        year,key,n,n0,n1=row[:5]
        require(type(year) is int and year==2024,"Ano invalido")
        require(isinstance(key,str) and re.fullmatch("[0-9]{7}",key) and key not in groups,
                "Municipio invalido ou duplicado")
        require(all(type(v) is int and v>=0 for v in (n,n0,n1)) and n>0 and n0+n1==n,"Alvo invalido")
        groups[key]=(n0,n1)
        record={}
        for i,col in enumerate(f.BASE):
            lo,hi,valid=row[5+3*i:8+3*i]
            # Every original feature was complete in the pinned diagnostic.
            require(type(valid) is int and valid==n and lo is not None and hi is not None
                    and math.isfinite(lo) and math.isfinite(hi) and lo==hi,"Contexto invalido: "+col)
            if lo<0:
                require(col==SIGNED and key==key_approved and lo==value_approved and n==count_approved,
                        "Valor negativo nao autorizado: "+col)
                signed+=1
            if col.startswith("cand_pct_"):
                require(lo<=100,"Percentual invalido")
            record[col]=float(lo)
        records[key]=record
    require(len(groups)==expected_m and h.g.totals(groups)==tuple(expected_classes) and signed==1,
            "Cobertura, classes ou excecao divergentes")
    x=pd.DataFrame.from_dict(records,orient="index",columns=f.BASE).sort_index()
    for name in f.CONFIGS[h.CONFIG][len(f.BASE):]:
        num,den=f.FORMULAS[name]
        x[name]=x[num]/x[den].where(x[den]>0)
        if "participacao" in name:
            require(not (x[name]>1).any(),"Proporcao invalida")
    # A negative ratio is the unchanged original signed numerator / positive GDP.
    require(x.loc[key_approved,"cand_pib"]>0 and x.loc[key_approved,DERIVED]<0,
            "Denominador ou sinal da razao industrial invalido")
    require(list(x.columns)==f.CONFIGS[h.CONFIG] and not np.isinf(x.to_numpy()).any(),
            "Features divergentes")
    return groups,x


def run(root,token):
    require(token==TOKEN,"Autorizacao de recuperacao ausente")
    root=Path(root).resolve()
    dest=p.safe_path(root,RECOVERY)
    require(not dest.exists() and not p.safe_path(root,h.ATTEMPT+"/manifest.json").exists(),
            "Avaliacao concluida ou recuperacao existente; nao repetir")
    require(h.gate.same_text_hash(p.safe_path(root,ORIGINAL_CODE).read_bytes(),ORIGINAL_SHA),
            "Codigo original de avaliacao alterado")
    validate_first(c.read_pinned(root,FIRST,FIRST_SHA))
    validate_diagnostic(c.read_pinned(root,DIAG,DIAG_SHA))
    r,trace,digest=h.preflight(root)
    require(digest==HOLDOUT_SHA,"Holdout divergente")
    source_digest=source_metadata(c.read_pinned(root,p.BRONZE,p.PINNED[p.BRONZE]))
    source=p.safe_path(root,SOURCE)
    holdout=p.safe_path(root,h.HOLDOUT)
    require(p.sha256(source)==source_digest and p.sha256(holdout)==digest,"Artefato alterado")
    a.cmd(root,"git","check-ignore","-q","--",(dest/"manifest.json").relative_to(root).as_posix())
    dest.mkdir(exist_ok=False)
    h.write_json(dest/"inicio.json",{"autorizacao_explicita_declarada":True,
        "inicio_utc":datetime.now(timezone.utc).isoformat(),"tentativa_original":FIRST,
        "tentativa_original_sha256":FIRST_SHA,"diagnostico_sha256":DIAG_SHA,
        "holdout_sha256":digest,"modelo_sha256":h.MODEL_SHA,
        "motivo":"validacao de dominio do VA industrial; sem ajuste"})
    approved=verify_provenance(holdout,source)
    groups,x=prepare_context(h.read_rows(holdout),approved)
    require(p.sha256(holdout)==digest and p.sha256(source)==source_digest,"Entradas alteradas")
    require(p.sha256(p.safe_path(root,h.MODEL))==h.MODEL_SHA,"Modelo alterado antes da inferencia")
    bundle=h.joblib.load(p.safe_path(root,h.MODEL))
    h.validate_bundle(bundle,r)
    result=h.score(groups,x,bundle)
    require(h.gate.verify(root)[0]==trace and p.sha256(holdout)==digest and p.sha256(source)==source_digest
            and p.sha256(p.safe_path(root,h.MODEL))==h.MODEL_SHA
            and p.sha256(p.safe_path(root,h.MANIFEST))==h.MANIFEST_SHA
            and p.sha256(p.safe_path(root,FIRST))==FIRST_SHA
            and p.sha256(p.safe_path(root,DIAG))==DIAG_SHA,"Entradas modificadas")
    result.update(status="ok",ano=2024,ano_treino=2023,run_id=p.RUN_ID,
        estrategia="retrospectiva_controlada",configuracao=h.CONFIG,limiar=h.THRESHOLD,
        classe_0=h.CLASSES[0],classe_1=h.CLASSES[1],registros=sum(h.CLASSES),municipios=len(groups),
        prior_2023=h.PRIOR,metrica_primaria="log_loss",teste_2024_autorizado=True,
        particao_teste_lida=True,modelos_ajustados=0,preprocessamentos_ajustados=0,
        calibradores_ajustados=0,uso_prospectivo_autorizado=False,
        arquivos_operacionais_preservados=len(trace["operacionais_sha256"]),
        modelo_sha256=h.MODEL_SHA,congelamento_sha256=h.MANIFEST_SHA,holdout_sha256=digest,
        codigo_sha256=p.sha256(p.safe_path(root,"src/modeling/recover_holdout.py")),
        recuperacao={"tentativa_original":FIRST,"tentativa_original_sha256":FIRST_SHA,
            "diagnostico_sha256":DIAG_SHA,"bronze_pib_sha256":source_digest,
            "valor_va_industria_conferido_na_extracao":True,"ano_referencia_pib":2021,
            "municipios_negativos":1,"registros_afetados":approved[2],
            "valores_modificados":0,"municipios_excluidos":0,"formula_alterada":False,
            "codigo_original_sha256_logico":ORIGINAL_SHA,"metricas_anteriores_reportadas":False},
        fim_utc=datetime.now(timezone.utc).isoformat(),falhas=[])
    h.write_json(dest/"manifest.json",result)
    print("AVALIACAO TEMPORAL RECUPERADA | SEM REAJUSTE")
    print("LOG LOSS:",result["modelo"]["metricas_limiar_050"]["log_loss"])
    print("GANHO BASELINE:",result["ganho_log_loss"])
    print("RELATORIO:",dest/"manifest.json")
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--autorizar-recuperacao",required=True,choices=[TOKEN])
    run(Path.cwd(),cli.parse_args().autorizar_recuperacao)
