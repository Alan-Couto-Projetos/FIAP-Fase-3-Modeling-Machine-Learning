"""Etapa 07.4: contrato retrospectivo, sem abrir dados individuais ou treinar."""
import argparse
import json
import math
from pathlib import Path

from src.preprocessing import audit_feature_policy as p
from src.preprocessing import engineer_features as e

MATRIX = f"{p.REPORTS}/matriz_elegibilidade_4615b987ec3e40be8f8380a659da5629.json"
ENGINEERING = f"{p.REPORTS}/engenharia_2023_8d5766ef46e14446bfb54cac8dcc6903.json"
MATRIX_SHA = "202eb8b5442379b7b0711fc3c9c6a1b5fa3a35b0a152438581ec8fb8ae98c680"
ENGINEERING_SHA = "66ef831f0917d511176cff58ec154552f3615e725678eb3e1ef0822feb7f214d"
MIXED = "der_pib_por_habitante_referencias_mistas"
EXTRA = tuple(k for k in e.FORMULAS if k != MIXED)


def read_pinned(root, relative, expected):
    path = p.safe_path(root, relative)
    raw = path.read_bytes()
    import hashlib
    p.require(hashlib.sha256(raw).hexdigest() == expected, f"Hash divergente: {relative}")
    return json.loads(raw)


def check_closed(report):
    p.approved(report)
    p.closed(report)
    for flag in ("disponibilidade_historica_exata_comprovada", "uso_prospectivo_autorizado",
                 "particao_teste_lida", "alvo_lido"):
        p.require(report[flag] is False, f"Flag invalida: {flag}")
    p.require(report["run_id"] == p.RUN_ID and report["ano"] == 2023 and
              report["estrategia"] == "retrospectiva_controlada" and
              report["arquivos_operacionais_preservados"] == 29, "Escopo divergente")


def check_stats(stats, total):
    p.require(stats["total"] == stats["validos"] == total and stats["nulos"] == 0,
              "Cobertura de derivada divergente")
    p.require(type(stats["distintos_nao_nulos"]) is int and
              1 < stats["distintos_nao_nulos"] <= p.M and
              stats["status"] == "variavel_observada", "Variabilidade divergente")
    bounds = [stats[k] for k in ("minimo", "media", "maximo")]
    p.require(all(type(v) in (int,float) and math.isfinite(v) for v in bounds) and
              bounds[0] <= bounds[1] <= bounds[2] and bounds[0] < bounds[2],
              "Estatisticas invalidas")


def validate_reports(matrix, eng):
    for report in (matrix, eng):
        check_closed(report)
    p.require(matrix["candidatos_total"] == 27 and matrix["excluidos"] == 2 and
              matrix["bloqueados"] == 1 and matrix["elegiveis_preparacao"] == list(p.ELIGIBLE),
              "Matriz de elegibilidade divergente")
    p.require(eng["matriz_elegibilidade_sha256"] == MATRIX_SHA and
              matrix["entradas_sha256"] == p.PINNED and
              eng["entradas_sha256"] == {**p.PINNED, p.TRAIN:p.TRAIN_HASH, MATRIX:MATRIX_SHA},
              "Cadeia SHA256 divergente")
    p.require(eng["registros_aluno_ano"] == p.N and eng["municipios_representados"] == p.M and
              eng["candidatos_contextuais"] == 24 and eng["derivadas_propostas"] == 6 and
              eng["base_ml_publicada"] is False and eng["imputacao"] is False,
              "Contrato de engenharia divergente")
    rows = eng["derivadas"]
    p.require(len(rows) == 6 and {r["atributo"] for r in rows} == set(e.FORMULAS),
              "Derivadas duplicadas, ausentes ou desconhecidas")
    for r in rows:
        name = r["atributo"]
        a,b = e.FORMULAS[name]
        p.require((r["numerador"],r["denominador"]) == (a,b) and
                  (r["referencia_numerador"],r["referencia_denominador"]) ==
                  (2023-p.CANDIDATES[a][2],2023-p.CANDIDATES[b][2]) and
                  r["referencias_mistas"] is (name == MIXED),
                  "Formula ou referencia divergente")
        p.require(r["denominador_zero_municipios"] == 0 and r["operandos_nulos_municipios"] == 0
                  and r["status"] == "hipotese_nao_selecionada" and
                  r["treino_autorizado"] is False, "Derivada nao elegivel")
        m,s = r["municipio"], r["aluno_ano"]
        check_stats(m,p.M); check_stats(s,p.N)
        p.require(all(m[k] == s[k] for k in ("minimo","maximo","distintos_nao_nulos")),
                  "Distribuicoes nao reconciliadas")
        if "participacao" in name:
            p.require(r["fora_0_1_municipios"] == 0 and 0 <= m["minimo"] <= m["maximo"] <= 1,
                      "Participacao fora de dominio")
        else:
            p.require(r["fora_0_1_municipios"] is None and m["minimo"] >= 0,
                      "Razao invalida")


def configurations():
    base = list(p.ELIGIBLE)
    p.validate_predictors(base)
    result = {"A_contextual":base, "B_enriquecida":base+list(EXTRA),
              "C_sensibilidade":base+list(EXTRA)+[MIXED]}
    p.require([len(v) for v in result.values()] == [24,29,30] and
              all(len(v)==len(set(v)) for v in result.values()), "Configuracoes divergentes")
    return result


def build_contract(matrix, eng):
    validate_reports(matrix,eng)
    return {"status":"ok","run_id":p.RUN_ID,"ano":2023,
            "estrategia":"retrospectiva_controlada",
            "registros_desenvolvimento":p.N,"municipios_desenvolvimento":p.M,
            "alvo":"alfabetizado","classe_positiva":1,
            "risco":"1 - P(alfabetizado=1)",
            "unidade":"aluno_ano_elegivel","contexto_preditores":"municipio_ano",
            "configuracoes_candidatas":configurations(),
            "hipotese_principal":"B_enriquecida",
            "validacao_proposta":{"ano_desenvolvimento":2023,"grupo":"id_municipio",
                                 "folds_externos":5,"folds_internos":3,"seed":42,
                                 "estratificacao":"aproximada_por_classe_com_grupos",
                                 "grupos_disjuntos":True,
                                 "ajuste_preprocessamento":"apenas_treino_de_cada_fold",
                                 "ano_teste_temporal_final":2024,
                                 "teste_temporal_apenas_apos_congelamento":True},
            "avaliacao_proposta":{"classificador_referencia":"prior_da_classe_no_treino",
                                  "metrica_primaria":"log_loss",
                                  "metricas_secundarias":["roc_auc","average_precision","brier",
                                                          "balanced_accuracy","f1","recall","precision"],
                                  "diagnostico_adicional":["calibracao","erro_taxas_municipais",
                                                           "distribuicao_por_municipio"],
                                  "limiar":"definir_apenas_no_desenvolvimento",
                                  "sem_escolha_com_teste_temporal":True},
            "controles_nao_features":p.CONTROLS,"colunas_excluidas":p.EXCLUDED,
            "atributos_bloqueados_ou_excluidos":list(p.DECISIONS),
            "features_aprovadas":[],"treino_autorizado":False,
            "uso_prospectivo_autorizado":False,"disponibilidade_historica_exata_comprovada":False,
            "particao_teste_lida":False,"alvo_lido":False,"base_ml_publicada":False,
            "arquivos_operacionais_preservados":29,
            "entradas_sha256":{**p.PINNED,MATRIX:MATRIX_SHA,ENGINEERING:ENGINEERING_SHA},
            "falhas":[]}


def run(root):
    before=p.run(root)
    matrix=read_pinned(root,MATRIX,MATRIX_SHA)
    eng=read_pinned(root,ENGINEERING,ENGINEERING_SHA)
    e.validate_matrix_report(matrix,before)
    result=build_contract(matrix,eng)
    p.require(p.run(root)==before,"Entradas ou operacionais alterados")
    p.require(p.sha256(p.safe_path(root,MATRIX))==MATRIX_SHA and
              p.sha256(p.safe_path(root,ENGINEERING))==ENGINEERING_SHA,"Relatorios alterados")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True,choices=[p.RUN_ID])
    parser.add_argument("--root",type=Path,default=Path.cwd())
    args=parser.parse_args()
    root=args.root.resolve()
    try:
        result=run(root)
        path=p.write_report(root,"contrato_modelagem",result)
        print("CONTRATO: APROVADO | A=24 | B=29 | C=30 | treino bloqueado")
        print("RELATORIO:",path)
        return 0
    except (Exception,KeyboardInterrupt) as exc:
        print("CONTRATO: BLOQUEADO:",exc)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
