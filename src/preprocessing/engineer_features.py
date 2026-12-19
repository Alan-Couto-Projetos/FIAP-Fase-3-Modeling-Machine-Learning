"""Calcula e audita seis hipoteses de engenharia apenas no desenvolvimento 2023."""
import argparse
import json
import math
from pathlib import Path

from src.preprocessing import audit_feature_policy as policy

FORMULAS = {
    "der_pib_por_habitante_referencias_mistas": ("cand_pib", "cand_populacao"),
    "der_participacao_va_agropecuaria": ("cand_va_agropecuaria", "cand_pib"),
    "der_participacao_va_industria": ("cand_va_industria", "cand_pib"),
    "der_participacao_va_servicos": ("cand_va_servicos", "cand_pib"),
    "der_participacao_escolas_municipais": ("cand_escolas_municipais_ativas", "cand_escolas_publicas_ativas"),
    "der_matriculas_por_sala_utilizada": ("cand_soma_quantidade_matricula_educacao_basica",
                                        "cand_soma_quantidade_sala_utilizada"),
}
KEYS = ("id_municipio", "ano", "ano_populacao", "ano_pib", "ano_contexto_escolar",
        "data_corte_proposta")
PREDICTORS = policy.ELIGIBLE


def ratio(numerator, denominator):
    for value in (numerator, denominator):
        policy.require(value is None or (type(value) in (int, float) and math.isfinite(value)),
                       "Operando nao numerico ou nao finito")
    if numerator is None or denominator is None or denominator == 0:
        return None
    policy.require(denominator > 0, "Denominador negativo")
    result = numerator / denominator
    policy.require(math.isfinite(result), "Razao nao finita")
    return result


def projection():
    policy.validate_predictors(PREDICTORS)
    for operands in FORMULAS.values():
        policy.validate_predictors(operands)
    cols = ", ".join(f'"{k}"' for k in (*KEYS, *PREDICTORS))
    return cols


def group_query(relation):
    # Relacao somente definida internamente (view local da particao explicita).
    policy.require(relation in ("desenvolvimento", "read_parquet(?, hive_partitioning=false)"),
                   "Relacao nao autorizada")
    cols = projection()
    return f"SELECT {cols}, COUNT(*) AS peso FROM {relation} GROUP BY {cols}"


def read_groups(path):
    # O unico caminho possivel e a particao 2023, verificada antes de abrir.
    import duckdb
    con = duckdb.connect(":memory:")
    try:
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        # Mesmo padrao parametrizado usado na EDA, sem glob.
        cursor = con.execute(group_query("read_parquet(?, hive_partitioning=false)"), [str(path)])
        columns = [d[0] for d in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        con.close()


def summarize(pairs):
    total = sum(w for _, w in pairs)
    valued = [(v,w) for v,w in pairs if v is not None]
    valid = sum(w for _,w in valued)
    return {"total": total, "validos": valid, "nulos": total-valid,
            "distintos_nao_nulos": len({v for v,_ in valued}),
            "minimo": min((v for v,_ in valued), default=None),
            "maximo": max((v for v,_ in valued), default=None),
            "media": math.fsum(v*w for v,w in valued)/valid if valid else None,
            "status": ("integralmente_nula" if not valid else
                       "constante" if len({v for v,_ in valued}) == 1 else "variavel_observada")}


def analyze(groups, expected_n=policy.N, expected_m=policy.M):
    seen = set()
    weights = {}
    values = {name: [] for name in FORMULAS}
    zero = {name: 0 for name in FORMULAS}
    null_operand = {name: 0 for name in FORMULAS}
    for row in groups:
        policy.require(set(row) == set(KEYS + PREDICTORS + ("peso",)), "Projecao divergente")
        muni = row["id_municipio"]
        policy.require(isinstance(muni, str) and len(muni) == 7 and muni.isascii()
                       and muni.isdigit() and muni not in seen, "Municipio ausente, invalido ou conflitante")
        seen.add(muni)
        policy.require((row["ano"], row["ano_populacao"], row["ano_pib"], row["ano_contexto_escolar"])
                       == (2023, 2021, 2020, 2021), "Ano ou defasagem divergente")
        policy.require(str(row["data_corte_proposta"]) == "2023-01-01", "Corte divergente")
        w = row["peso"]
        policy.require(type(w) is int and w > 0, "Peso de expansao invalido")
        weights[muni] = w
        for k in PREDICTORS:
            v = row[k]
            policy.require(type(v) in (int, float) and math.isfinite(v), f"Valor ausente/invalido: {k}")
            if k.startswith("cand_pct_"):
                policy.require(0 <= v <= 100, f"Percentual fora de dominio: {k}")
            elif not k.startswith("cand_va_"):
                policy.require(v >= 0, f"Quantidade negativa: {k}")
        policy.require(row["cand_escolas_municipais_ativas"] <= row["cand_escolas_publicas_ativas"],
                       "Escolas municipais excedem escolas publicas")
        for name, (a,b) in FORMULAS.items():
            num, den = row[a], row[b]
            v = ratio(num, den)
            values[name].append((v,w))
            zero[name] += int(den == 0)
            null_operand[name] += int(num is None or den is None)
    policy.require(len(seen) == expected_m and sum(weights.values()) == expected_n,
                   "Cardinalidade de desenvolvimento divergente")
    result = []
    for name, (a,b) in FORMULAS.items():
        pairs = values[name]
        family = "participacao" in name
        result.append({"atributo": name, "numerador": a, "denominador": b,
                       "referencia_numerador": 2023-policy.CANDIDATES[a][2],
                       "referencia_denominador": 2023-policy.CANDIDATES[b][2],
                       "referencias_mistas": policy.CANDIDATES[a][2] != policy.CANDIDATES[b][2],
                       "denominador_zero_municipios": zero[name],
                       "operandos_nulos_municipios": null_operand[name],
                       "fora_0_1_municipios": sum(v is not None and not 0 <= v <= 1 for v,_ in pairs)
                       if family else None,
                       "municipio": summarize([(v,1) for v,_ in pairs]),
                       "aluno_ano": summarize(pairs), "treino_autorizado": False,
                       "status": "hipotese_nao_selecionada"})
    return result


def validate_matrix_report(report, fresh):
    actual = dict(report)
    policy.require("data_utc" in actual, "Relatorio de politica incompleto")
    actual.pop("data_utc")
    policy.require(actual == fresh, "Matriz de politica divergente da auditoria atual")


def run(root, matrix_path):
    # Auditoria novamente antes do acesso aos dados; nenhuma confianca em flags isoladas.
    initial = policy.run(root)
    path = policy.safe_path(root, matrix_path)
    policy.require(path.parent == root / policy.REPORTS and
                   path.name.startswith("matriz_elegibilidade_") and path.suffix == ".json",
                   "Relatorio de politica fora do contrato")
    h = policy.sha256(path)
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    validate_matrix_report(report, initial)
    train = policy.safe_path(root, policy.TRAIN)
    policy.require(policy.sha256(train) == policy.TRAIN_HASH, "Parquet de 2023 alterado")
    rows = read_groups(train)
    stats = analyze(rows)
    policy.require(policy.sha256(train) == policy.TRAIN_HASH and policy.sha256(path) == h,
                   "Entrada alterada durante engenharia")
    final = policy.run(root)
    policy.require(initial == final, "Politica ou operacionais alterados")
    return {"status": "ok", "run_id": policy.RUN_ID, "ano": 2023,
            "estrategia": "retrospectiva_controlada",
            "registros_aluno_ano": policy.N, "municipios_representados": policy.M,
            "candidatos_contextuais": len(PREDICTORS), "derivadas_propostas": len(FORMULAS),
            "derivadas": stats, "matriz_elegibilidade_sha256": h,
            "entradas_sha256": {**policy.PINNED, policy.TRAIN: policy.TRAIN_HASH,
                                path.relative_to(root).as_posix(): h},
            "arquivos_operacionais_preservados": len(final["operacionais_sha256"]),
            "disponibilidade_historica_exata_comprovada": False,
            "uso_prospectivo_autorizado": False, "particao_teste_lida": False,
            "alvo_lido": False, "treino_autorizado": False, "features_aprovadas": [],
            "base_ml_publicada": False, "imputacao": False, "falhas": []}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True, choices=[policy.RUN_ID])
    parser.add_argument("--policy-report", required=True, type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        report = run(root, args.policy_report)
        path = policy.write_report(root, "engenharia_2023", report)
        print("ENGENHARIA: APROVADA | 6 hipoteses | treino bloqueado")
        print("RELATORIO:", path)
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        print("ENGENHARIA: BLOQUEADA:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
