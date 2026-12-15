"""Create a restricted, retrospective student ML candidate snapshot, not training data."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
from uuid import uuid4

import duckdb

from src.preprocessing import build_analytical_context as ctx
from src.preprocessing.audit_gold import CASE

REFERENCE = {
    2023: (1747439, 1502809, 625382, 877427),
    2024: (2120560, 1851852, 744733, 1107119),
}
TABLE = "gold_ml_alunos"
POP_FIELDS = ("populacao",)
PIB_FIELDS = ("pib", "va_agropecuaria", "va_industria", "va_servicos", "va_adespss")
SCHOOL_FIELDS = (
    "escolas_publicas_ativas", "escolas_municipais_ativas", "pct_escolas_rurais",
) + tuple("pct_" + name for name in ctx.BINARY) + tuple(
    "soma_" + name for name in ctx.QUANTITIES
)
QUALITY_FIELDS = tuple("n_validos_" + name for name in ctx.BINARY + ctx.QUANTITIES)
CANDIDATES = {
    "cand_serie": ("fact_alunos", "serie", None),
    "cand_rede": ("fact_alunos", "rede", None),
    **{"cand_" + col: ("contexto_municipal", col, 2) for col in POP_FIELDS},
    **{"cand_" + col: ("contexto_municipal", col, 3) for col in PIB_FIELDS},
    **{"cand_" + col: ("contexto_escolar", col, 2) for col in SCHOOL_FIELDS},
}
CONTROLS = (
    "ano", "id_aluno", "id_escola", "id_municipio", "conjunto",
    "data_corte_proposta", "ano_populacao", "ano_pib", "ano_contexto_escolar",
    "tem_contexto_populacao", "tem_contexto_pib", "tem_contexto_escolar",
) + tuple("controle_" + col for col in QUALITY_FIELDS)
EXPECTED_COLS = list(CONTROLS[:12]) + ["alfabetizado"] + list(CANDIDATES) + list(CONTROLS[12:])
FORBIDDEN = {
    "presenca", "preenchimento_caderno", "descricao_alfabetizado",
    "proficiencia", "caderno", "peso_aluno", "descricao_presenca",
    "descricao_preenchimento_caderno", "descricao_serie", "descricao_rede",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rows(con, sql):
    cur = con.execute(sql)
    names = [x[0] for x in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def policy():
    return {
        "finalidade": "candidata_retrospetiva_nao_liberada_para_treino",
        "momento_previsao_proposto": "01-01 do ano da avaliacao",
        "treino_autorizado": False,
        "features_aprovadas": [],
        "features_candidatas": [
            {"nome": name, "fonte": src, "coluna_origem": col, "defasagem_anos": lag,
             "status": "pendente_evidencia_disponibilidade_temporal"}
            for name, (src, col, lag) in CANDIDATES.items()
        ],
        "alvo": "alfabetizado", "controles_nao_features": list(CONTROLS),
        "colunas_excluidas": sorted(FORBIDDEN),
        "aviso": "Ano de referencia nao prova data de publicacao nem versao historica acessivel.",
    }


def approved_features(manifest):
    """Fail closed: downstream training must not consume this candidate manifest."""
    require(manifest.get("politica_ml", {}).get("treino_autorizado") is True,
            "Treinamento bloqueado: evidencias temporais pendentes")
    approved = manifest["politica_ml"].get("features_aprovadas", [])
    require(approved and len(approved) == len(set(approved))
            and set(approved) <= set(CANDIDATES), "Allowlist de features invalida")
    return approved


def open_inputs(con, root, run_id):
    folder = root / "data/gold_analitica/contextos/runs" / run_id
    manifest_path = folder / "manifest.json"
    require(manifest_path.is_file(), "Manifesto de contextos ausente")
    inputs = {manifest_path: ctx.sha256(manifest_path)}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(manifest.get("run_id_silver") == run_id and manifest.get("status") == "ok"
            and manifest.get("publicado") is True and manifest.get("falhas") == [],
            "Manifesto de contextos nao aprovado")
    require(manifest.get("integridade", {}).get("operacional_preservada") is True
            and manifest["integridade"].get("silver_preservada") is True, "Integridade divergente")
    sm = root / "data/silver_complementar/runs" / run_id / "manifest.json"
    require(sm.is_file() and ctx.sha256(sm) == manifest.get("manifesto_silver_sha256"),
            "Manifesto Silver divergente")
    inputs[sm] = ctx.sha256(sm)
    entries = manifest["datasets"]
    by_name = {x["dataset"]: x for x in entries}
    require(len(entries) == 2 and set(by_name) == set(ctx.OUTPUTS), "Contextos divergentes")
    for name in ctx.OUTPUTS:
        entry = by_name[name]
        rel = f"{name}/data.parquet"
        path = folder / rel
        require(entry["arquivo"] == rel and path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(folder.resolve()), "Arquivo de contexto invalido")
        inputs[path] = ctx.sha256(path)
        require(inputs[path] == entry["sha256"] and path.stat().st_size == entry["bytes_arquivo"],
                f"Hash/tamanho divergente: {name}")
        relation = f"read_parquet({ctx.quote(path)})"
        require(ctx.schema(con, relation) == entry["schema"]
                and ctx.count(con, relation) == entry["linhas"] == 33420,
                f"Schema/contagem divergente: {name}")
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM {relation}")
        ctx.keys(con, name, ("ano", "id_municipio"))
        coverage = dict(con.execute(
            f"SELECT ano, COUNT(*) FROM {name} GROUP BY ano").fetchall())
        require(coverage == dict.fromkeys(range(2019, 2025), 5570),
                f"Cobertura de contexto divergente: {name}")
    path = root / "data/gold/fact_alunos"
    files = sorted(path.rglob("*.parquet"))
    require({f.relative_to(path).as_posix() for f in files}
            == {f"ano={y}/data_0.parquet" for y in REFERENCE},
            "Particoes fact_alunos divergentes do snapshot auditado")
    for f in files:
        require(not f.is_symlink(), "Particao fact_alunos invalida")
        inputs[f] = ctx.sha256(f)
    relation = "read_parquet([" + ",".join(ctx.quote(f) for f in files) + "], hive_partitioning=true)"
    con.execute(f"CREATE VIEW fact_alunos AS SELECT * FROM {relation}")
    actual = dict(con.execute("SELECT ano, COUNT(*) FROM fact_alunos GROUP BY ano").fetchall())
    require(actual == {y: v[0] for y, v in REFERENCE.items()}, "Contagem fact_alunos divergente")
    return inputs


def build_year(con, year, expected):
    require(year in (2023, 2024), "Ano nao suportado")
    total, eligible, zero, one = expected
    require(ctx.scalar(con, f"SELECT COUNT(*) FROM fact_alunos WHERE ano={year}") == total,
            "Contagem de origem divergente")
    con.execute(f"""CREATE OR REPLACE TEMP VIEW eligible_alunos AS
        SELECT ano, id_aluno, id_escola, id_municipio, serie, rede, alfabetizado
        FROM fact_alunos WHERE ano = {year} AND ({CASE}) = 'elegivel'
    """)
    ctx.keys(con, "eligible_alunos", ("ano", "id_aluno"))
    require(tuple(con.execute("""SELECT COUNT(*),
        COUNT(*) FILTER (WHERE alfabetizado = 0),
        COUNT(*) FILTER (WHERE alfabetizado = 1) FROM eligible_alunos""").fetchone())
        == (eligible, zero, one), "Elegibilidade ou classes divergentes")
    fields = ["a.serie AS cand_serie", "a.rede AS cand_rede"]
    fields += [f"p.{c} AS cand_{c}" for c in POP_FIELDS]
    fields += [f"b.{c} AS cand_{c}" for c in PIB_FIELDS]
    fields += [f"e.{c} AS cand_{c}" for c in SCHOOL_FIELDS]
    fields += [f"e.{c} AS controle_{c}" for c in QUALITY_FIELDS]
    split = "treino_proposto" if year == 2023 else "teste_proposto"
    con.execute(f"""
        CREATE OR REPLACE TEMP VIEW {TABLE} AS
        SELECT CAST(a.ano AS INTEGER) AS ano,
            a.id_aluno, a.id_escola, a.id_municipio,
            '{split}' AS conjunto, DATE '{year}-01-01' AS data_corte_proposta,
            CAST(a.ano - 2 AS INTEGER) AS ano_populacao,
            CAST(a.ano - 3 AS INTEGER) AS ano_pib,
            CAST(a.ano - 2 AS INTEGER) AS ano_contexto_escolar,
            p.id_municipio IS NOT NULL AS tem_contexto_populacao,
            COALESCE(b.tem_pib, FALSE) AS tem_contexto_pib,
            e.id_municipio IS NOT NULL AS tem_contexto_escolar,
            a.alfabetizado, {", ".join(fields)}
        FROM eligible_alunos a
        LEFT JOIN gold_contexto_municipal p
           ON p.id_municipio = a.id_municipio AND p.ano = a.ano - 2
        LEFT JOIN gold_contexto_municipal b
           ON b.id_municipio = a.id_municipio AND b.ano = a.ano - 3
        LEFT JOIN gold_contexto_escolar e
           ON e.id_municipio = a.id_municipio AND e.ano = a.ano - 2
    """)
    validate_year(con, TABLE, year, expected)
    return TABLE


def validate_year(con, relation, year, expected):
    _, eligible, zero, one = expected
    names = [x["nome"] for x in ctx.schema(con, relation)]
    require(names == EXPECTED_COLS and not set(names) & FORBIDDEN, "Projecao fora do contrato")
    require(tuple(con.execute(f"""SELECT COUNT(*),
        COUNT(*) FILTER (WHERE alfabetizado = 0),
        COUNT(*) FILTER (WHERE alfabetizado = 1)
        FROM {relation}""").fetchone()) == (eligible, zero, one), "Cardinalidade/classes divergentes")
    ctx.keys(con, relation, ("ano", "id_aluno"))
    require(ctx.scalar(con, f"""SELECT COUNT(*) FROM {relation}
        WHERE ano IS DISTINCT FROM {year}
           OR ano_populacao IS DISTINCT FROM ano - 2
           OR ano_pib IS DISTINCT FROM ano - 3
           OR ano_contexto_escolar IS DISTINCT FROM ano - 2
           OR data_corte_proposta IS DISTINCT FROM DATE '{year}-01-01'
           OR tem_contexto_populacao IS DISTINCT FROM TRUE
           OR tem_contexto_pib IS DISTINCT FROM TRUE
           OR tem_contexto_escolar IS DISTINCT FROM TRUE
    """) == 0, "Cobertura ou defasagem divergente")


def export_year(con, staging, year, expected):
    path = staging / TABLE / f"ano={year}" / "data.parquet"
    path.parent.mkdir(parents=True)
    con.execute(f"COPY (SELECT * FROM {TABLE}) TO {ctx.quote(path)} "
                "(FORMAT PARQUET, COMPRESSION ZSTD)")
    relation = f"read_parquet({ctx.quote(path)}, hive_partitioning=false)"
    require(ctx.schema(con, relation) == ctx.schema(con, TABLE), "Schema Parquet divergente")
    validate_year(con, relation, year, expected)
    # Full, bidirectional multiset comparison in buckets limits peak memory.
    for bucket in range(8):
        for a, b in ((relation, TABLE), (TABLE, relation)):
            require(ctx.scalar(con, f"""SELECT COUNT(*) FROM (
                SELECT * FROM {a} WHERE hash(id_aluno) % 8 = {bucket}
                EXCEPT ALL
                SELECT * FROM {b} WHERE hash(id_aluno) % 8 = {bucket}
            )""") == 0, "Equivalencia logica Parquet divergente")
    nulls = rows(con, "SELECT " + ", ".join(
        f"COUNT(*) FILTER (WHERE {c} IS NULL) AS {c}" for c in CANDIDATES
    ) + f" FROM {relation}")[0]
    return {
        "ano": year, "arquivo": path.relative_to(staging).as_posix(),
        "linhas": expected[1], "classe_0": expected[2], "classe_1": expected[3],
        "colunas": len(EXPECTED_COLS), "schema": ctx.schema(con, relation),
        "bytes_arquivo": path.stat().st_size, "sha256": ctx.sha256(path),
        "nulos_por_candidato": nulls, "equivalencia_logica": True,
        "ano_populacao": year - 2, "ano_pib": year - 3, "ano_contexto_escolar": year - 2,
    }


def build(root, run_id, *, execute=False):
    root = Path(root).resolve()
    require(re.fullmatch(r"[a-f0-9]{32}", run_id), "Run ID invalido")
    base = root / "data/gold_analitica/ml"
    attempt = uuid4().hex
    target = base / "runs" / run_id
    staging = base / f".staging_{attempt}"
    lock = base / f".lock_{run_id}"
    report_path = root / "reports/analytics/gold_analitica" / f"ml_alunos_{attempt}.json"
    report = {"run_id_contextos": run_id, "tentativa": attempt,
              "inicio_utc": datetime.now(timezone.utc).isoformat(), "status": "incompleto",
              "modo": "execute" if execute else "validacao", "publicado": False,
              "dataset": TABLE, "particoes": [], "falhas": [], "politica_ml": policy(),
              "integridade": {}}
    con = None
    owns_lock = owns_staging = False
    try:
        base.mkdir(parents=True, exist_ok=True)
        lock.mkdir()
        owns_lock = True
        require(not target.exists(), "Snapshot ML ja existe")
        staging.mkdir()
        owns_staging = True
        before = ctx.operational_hashes(root)
        con = duckdb.connect(":memory:")
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        con.execute(f"SET temp_directory={ctx.quote(staging / '.spill')}")
        inputs = open_inputs(con, root, run_id)
        for year, expected in REFERENCE.items():
            print(f"[{year}] Construindo e validando particao candidata", flush=True)
            build_year(con, year, expected)
            report["particoes"].append(export_year(con, staging, year, expected))
        report["total_registros"] = sum(x["linhas"] for x in report["particoes"])
        report["manifesto_contextos_sha256"] = inputs[
            root / "data/gold_analitica/contextos/runs" / run_id / "manifest.json"]
        con.close()
        con = None
        spill = staging / ".spill"
        if spill.exists():
            shutil.rmtree(spill)
        report["integridade"] = {
            "operacional_preservada": ctx.operational_hashes(root) == before,
            "arquivos_operacionais": len(before),
            "entradas_preservadas": all(ctx.sha256(p) == h for p, h in inputs.items()),
        }
        require(report["integridade"]["operacional_preservada"]
                and report["integridade"]["entradas_preservadas"], "Entradas alteradas")
        report["status"] = "ok"
        if execute:
            target.parent.mkdir(parents=True, exist_ok=True)
            require(not target.exists(), "Snapshot ML ja existe")
            report["publicado"] = True
            report["snapshot"] = target.relative_to(root).as_posix()
            ctx.dump(staging / "manifest.json", report)
            staging.rename(target)
            owns_staging = False
    except (Exception, KeyboardInterrupt) as exc:
        report["status"] = "bloqueado"
        report["publicado"] = False
        report["falhas"].append({"tipo": type(exc).__name__, "mensagem": str(exc)})
    finally:
        if con is not None:
            con.close()
        if owns_staging:
            shutil.rmtree(staging)
        if owns_lock:
            lock.rmdir()
        ctx.dump(report_path, report)
    return report, report_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context-run-id", required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--root", default=Path.cwd(), type=Path)
    args = parser.parse_args()
    report, path = build(args.root, args.context_run_id, execute=args.execute)
    print(json.dumps(report, indent=2, ensure_ascii=True))
    print("RELATORIO:", path)
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
