"""EDA descritiva, somente desenvolvimento 2023, duas unidades de analise."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
from uuid import uuid4

from src.analysis import profile_eda as initial

NUMERIC_SOURCES = {"contexto_municipal", "contexto_escolar"}
MUNICIPIOS = 4871
BINS = 20


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def identifier(name):
    require(re.fullmatch(r"cand_[a-z0-9_]+", name), "Atributo invalido")
    return '"' + name + '"'


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]


def load_profile(root, path, run_id, inputs):
    digest = initial.read_checked(path, root)
    data = json.loads(path.read_text(encoding="utf-8"))
    require(data.get("run_id") == run_id and data.get("status") == "ok"
            and data.get("falhas") == [] and data.get("particao_teste_lida") is False
            and data.get("treino_autorizado") is False
            and data.get("features_aprovadas") == [], "Perfil anterior nao aprovado")
    require(data["entradas_sha256"] == {p.relative_to(root).as_posix(): h for p, h in inputs.items()},
            "Perfil anterior nao corresponde as entradas")
    require(data["perfil"]["ano"] == 2023
            and data["perfil"]["registros"] == initial.REFERENCE[0]
            and data["perfil"]["municipios_distintos"] == MUNICIPIOS,
            "Cardinalidade anterior divergente")
    return data["perfil"], digest


def municipality_view(con, view, names, expected):
    """Uma observacao por municipio presente na amostra, nao por valor distinto."""
    require(bool(names) and len(names) == len(set(names)), "Campos municipais invalidos")
    cols = [identifier(n) for n in names]
    require(scalar(con, f"""SELECT COUNT(*) FROM {view}
        WHERE id_municipio IS NULL OR trim(id_municipio)=''""") == 0, "Municipio ausente")
    mixed = " OR ".join(
        f"COUNT(DISTINCT {c}) > 1 OR (COUNT({c}) > 0 AND COUNT({c}) < COUNT(*))"
        for c in cols)
    require(scalar(con, f"""SELECT COUNT(*) FROM (
        SELECT id_municipio FROM {view} GROUP BY id_municipio HAVING {mixed}
        )""") == 0, "Contexto nao constante dentro do municipio")
    values = ", ".join(f"MIN({c}) AS {c}" for c in cols)
    con.execute(f"""CREATE TEMP TABLE municipios AS
        SELECT id_municipio, COUNT(*) AS registros_aluno, {values}
        FROM {view} GROUP BY id_municipio""")
    require(scalar(con, "SELECT COUNT(*) FROM municipios") == expected,
            "Quantidade de municipios divergente")


def numeric_summary(con, view, name):
    col = identifier(name)
    fields = ("total", "validos", "distintos", "minimo", "maximo", "media",
              "desvio_padrao_amostral", "p01", "p05", "q1", "mediana", "q3", "p95", "p99")
    values = con.execute(f"""SELECT COUNT(*), COUNT({col}), COUNT(DISTINCT {col}),
        MIN({col}), MAX({col}), AVG(CAST({col} AS DOUBLE)), STDDEV_SAMP(CAST({col} AS DOUBLE)),
        QUANTILE_CONT(CAST({col} AS DOUBLE), 0.01),
        QUANTILE_CONT(CAST({col} AS DOUBLE), 0.05),
        QUANTILE_CONT(CAST({col} AS DOUBLE), 0.25),
        QUANTILE_CONT(CAST({col} AS DOUBLE), 0.50),
        QUANTILE_CONT(CAST({col} AS DOUBLE), 0.75),
        QUANTILE_CONT(CAST({col} AS DOUBLE), 0.95),
        QUANTILE_CONT(CAST({col} AS DOUBLE), 0.99)
        FROM {view}""").fetchone()
    data = dict(zip(fields, values))
    data["nulos"] = data["total"] - data["validos"]
    require(all(not isinstance(x, float) or math.isfinite(x) for x in values),
            f"Estatistica nao finita: {name}")
    data["histograma"] = []
    data["iqr"] = None
    data["limites_iqr"] = None
    data["fora_iqr"] = None
    if not data["validos"]:
        data["status"] = "integralmente_nula"
        return data
    data["status"] = "constante_observada" if data["distintos"] == 1 else "variavel_observada"
    q1, q3 = data["q1"], data["q3"]
    iqr = q3 - q1
    data["iqr"] = iqr
    if iqr > 0:
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        data["limites_iqr"] = [lower, upper]
        data["fora_iqr"] = con.execute(f"""SELECT
            COUNT(*) FILTER (WHERE {col} < ? OR {col} > ?) FROM {view}
            """, [lower, upper]).fetchone()[0]
    lo, hi = float(data["minimo"]), float(data["maximo"])
    if hi > lo:
        width = (hi - lo) / BINS
        counts = dict(con.execute(f"""SELECT
            LEAST({BINS - 1}, GREATEST(0,
                CAST(FLOOR((CAST({col} AS DOUBLE) - ?) / ?) AS INTEGER))) AS faixa,
            COUNT(*) FROM {view} WHERE {col} IS NOT NULL GROUP BY faixa
            """, [lo, width]).fetchall())
        data["histograma"] = [
            {"inicio": lo + i * width, "fim": hi if i == BINS - 1 else lo + (i + 1) * width,
             "registros": counts.get(i, 0)}
            for i in range(BINS)]
        require(sum(x["registros"] for x in data["histograma"]) == data["validos"],
                "Histograma nao reconciliado")
    return data


def categorical_summary(con, view, name):
    col = identifier(name)
    groups = con.execute(f"SELECT {col}, COUNT(*) FROM {view} GROUP BY {col} ORDER BY {col}").fetchall()
    total = scalar(con, f"SELECT COUNT(*) FROM {view}")
    require(sum(n for _, n in groups) == total, "Frequencias nao reconciliadas")
    return [{"codigo": code, "registros": n, "percentual": 100 * n / total}
            for code, n in groups]


def run(root, run_id, audit, previous, con):
    path, entry, candidates, inputs = initial.prepare(root, run_id, audit)
    profile, digest = load_profile(root, previous, run_id, inputs)
    inputs[previous] = digest
    con.execute(f"CREATE VIEW desenvolvimento AS SELECT * FROM "
                f"read_parquet({initial.quote(path)}, hive_partitioning=false)")
    require(initial.describe(con, "desenvolvimento") == entry["schema"], "Schema divergente")
    require(tuple(con.execute("""SELECT COUNT(*),
        COUNT(*) FILTER (WHERE alfabetizado=0),
        COUNT(*) FILTER (WHERE alfabetizado=1),
        COUNT(*) FILTER (WHERE ano IS DISTINCT FROM 2023
                          OR conjunto IS DISTINCT FROM 'treino_proposto')
        FROM desenvolvimento""").fetchone()) == (*initial.REFERENCE, 0),
        "Particao ou alvo divergente")
    numeric = [c["nome"] for c in candidates if c["fonte"] in NUMERIC_SOURCES]
    categorical = [c["nome"] for c in candidates if c["nome"] in initial.CATEGORICAL]
    require(len(numeric) == 25 and set(categorical) == initial.CATEGORICAL
            and set(numeric) | set(categorical) == {c["nome"] for c in candidates},
            "Inventario analitico divergente")
    municipality_view(con, "desenvolvimento", numeric, MUNICIPIOS)
    require(scalar(con, "SELECT SUM(registros_aluno) FROM municipios") == initial.REFERENCE[0],
            "Total de alunos por municipio divergente")
    old = {c["atributo"]: c for c in profile["candidatos"]}
    statistics = []
    for name in numeric:
        print(f"[descritiva] {name}", flush=True)
        aluno = numeric_summary(con, "desenvolvimento", name)
        municipio = numeric_summary(con, "municipios", name)
        require(aluno["validos"] == old[name]["validos"] and aluno["nulos"] == old[name]["nulos"]
                and aluno["distintos"] == old[name]["distintos_nao_nulos"],
                "Perfil numerico divergente")
        require(aluno["distintos"] == municipio["distintos"], "Dominio municipal divergente")
        statistics.append({"atributo": name, "aluno_ano": aluno, "municipio": municipio})
    frequencies = []
    for name in categorical:
        values = categorical_summary(con, "desenvolvimento", name)
        require(sum(x["registros"] for x in values if x["codigo"] is not None)
                == old[name]["validos"]
                and sum(x["codigo"] is not None for x in values) == old[name]["distintos_nao_nulos"],
                "Perfil categorico divergente")
        frequencies.append({"atributo": name, "frequencias": values})
    require(all(initial.sha256(p) == h for p, h in inputs.items()), "Entrada alterada")
    return {"run_id": run_id, "status": "ok", "falhas": [],
            "ano": 2023, "registros_aluno_ano": initial.REFERENCE[0],
            "municipios_representados": MUNICIPIOS, "particao_teste_lida": False,
            "treino_autorizado": False, "features_aprovadas": [],
            "numericas": statistics, "categoricas": frequencies,
            "entradas_sha256": {p.relative_to(root).as_posix(): h for p, h in inputs.items()},
            "metodo": {"quantis": "exatos_interpolacao_linear_DOUBLE", "histograma": "20_faixas_largura_igual",
                       "iqr": "sinalizacao_sem_remocao_se_iqr_maior_que_zero",
                       "municipio": "uma_linha_por_municipio_representado_sem_peso_amostral"}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--audit-report", type=Path, required=True)
    parser.add_argument("--profile-report", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    paths = [p if p.is_absolute() else root / p for p in (args.audit_report, args.profile_report)]
    attempt = uuid4().hex
    start = datetime.now(timezone.utc).isoformat()
    con = None
    try:
        import duckdb
        con = duckdb.connect(":memory:")
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        report = run(root, args.run_id, *paths, con)
    except (Exception, KeyboardInterrupt) as exc:
        report = {"run_id": args.run_id, "status": "bloqueado",
                  "falhas": [{"tipo": type(exc).__name__, "mensagem": str(exc)}]}
    finally:
        if con is not None:
            con.close()
    report.update(tentativa=attempt, inicio_utc=start,
                  fim_utc=datetime.now(timezone.utc).isoformat())
    dest = root / "reports/analytics/eda" / f"descritiva_2023_{attempt}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=True, allow_nan=False)
        stream.write("\n")
    print("STATUS:", report["status"])
    print("FALHAS:", report["falhas"])
    print("RELATORIO:", dest)
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
