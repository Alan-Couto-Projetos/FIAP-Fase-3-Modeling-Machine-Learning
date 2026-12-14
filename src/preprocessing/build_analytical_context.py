"""Materialize descriptive Gold contexts without modifying operational sources."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
from uuid import uuid4

import duckdb


SOURCES = {
    "populacao": "populacao_municipal",
    "pib": "pib_municipal",
    "escola": "censo_escolar",
    "dicionario_censo": "dicionario_censo",
}
BINARY = (
    "agua_potavel", "energia_inexistente", "esgoto_inexistente",
    "banheiro", "biblioteca_sala_leitura", "laboratorio_informatica",
    "quadra_esportes", "internet", "internet_alunos",
    "internet_aprendizagem", "banda_larga", "alimentacao",
)
QUANTITIES = (
    "quantidade_sala_utilizada", "quantidade_matricula_educacao_basica",
    "quantidade_matricula_fundamental_anos_iniciais",
    "quantidade_matricula_fundamental_2_ano",
)
OUTPUTS = ("gold_contexto_municipal", "gold_contexto_escolar")


class ContextError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise ContextError(message)


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def quote(path):
    return "'" + Path(path).resolve().as_posix().replace("'", "''") + "'"


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=True, allow_nan=False) + "\n",
                    encoding="utf-8")


def operational_hashes(root):
    files = {}
    for name in ("silver", "gold", "gold_streaming"):
        folder = root / "data" / name
        require(folder.is_dir(), f"Diretorio operacional ausente: {name}")
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                files[path.relative_to(root).as_posix()] = sha256(path)
    require(files, "Base operacional vazia")
    return files


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]


def count(con, table):
    return scalar(con, f"SELECT COUNT(*) FROM {table}")


def schema(con, relation):
    return [{"nome": x[0], "tipo_duckdb": x[1]} for x in con.execute(
        f"DESCRIBE SELECT * FROM {relation}").fetchall()]


def keys(con, table, columns):
    missing = " OR ".join(
        f"{c} IS NULL OR TRIM(CAST({c} AS VARCHAR)) = ''" for c in columns
    )
    by = ", ".join(columns)
    require(scalar(con, f"SELECT COUNT(*) FROM {table} WHERE {missing}") == 0,
            f"Chave ausente: {table}")
    require(scalar(con, f"""SELECT COUNT(*) FROM (
        SELECT {by} FROM {table} GROUP BY {by} HAVING COUNT(*) > 1
        )""") == 0, f"Chave duplicada: {table}")


def load_inputs(con, root, run_id):
    folder = root / "data/silver_complementar/runs" / run_id
    manifest = folder / "manifest.json"
    require(manifest.is_file() and not manifest.is_symlink(), "Manifesto Silver ausente")
    hashes = {manifest: sha256(manifest)}
    data = json.loads(manifest.read_text(encoding="utf-8"))
    require(data.get("status") == "ok" and data.get("publicado") is True
            and data.get("falhas") == [] and data.get("run_id_bronze") == run_id,
            "Manifesto Silver nao aprovado")
    items = data["datasets"]
    by_name = {x["fonte"]: x for x in items}
    require(len(items) == len(SOURCES) and set(by_name) == set(SOURCES),
            "Fontes Silver divergentes")
    for name, subfolder in SOURCES.items():
        item = by_name[name]
        relative = f"{subfolder}/data.parquet"
        path = folder / relative
        require(item["arquivo"] == relative and path.is_file()
                and not path.is_symlink()
                and path.resolve().is_relative_to(folder.resolve()),
                f"Caminho Silver invalido: {name}")
        hashes[path] = sha256(path)
        require(hashes[path] == item["sha256"]
                and path.stat().st_size == item["bytes_arquivo"],
                f"Hash/tamanho divergente: {name}")
        relation = f"read_parquet({quote(path)})"
        require(schema(con, relation) == item["schema"]
                and count(con, relation) == item["linhas"] > 0,
                f"Schema/contagem divergente: {name}")
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM {relation}")
    dimension = root / "data/gold/dim_municipio/data.parquet"
    require(dimension.is_file(), "Dimensao municipal ausente")
    con.execute(f"CREATE VIEW dim_municipio AS SELECT * FROM read_parquet({quote(dimension)})")
    return hashes


def build_tables(con):
    """Create contexts from approved views; no temporal imputation or student data."""
    for table, cols in (
        ("populacao", ("ano", "id_municipio")),
        ("pib", ("ano", "id_municipio")),
        ("escola", ("ano", "id_escola")),
        ("dim_municipio", ("id_municipio",)),
    ):
        keys(con, table, cols)
    require(scalar(con, """SELECT COUNT(*) FROM populacao
        WHERE populacao IS NULL OR populacao <= 0
          OR sigla_uf IS NULL OR TRIM(sigla_uf) = ''""") == 0, "Populacao invalida")
    require(scalar(con, """SELECT COUNT(*) FROM pib
        WHERE pib IS NULL OR pib <= 0""") == 0, "PIB invalido")
    for name in ("pib", "escola"):
        require(scalar(con, f"""SELECT COUNT(*) FROM {name} s
            LEFT JOIN populacao p USING (ano, id_municipio)
            WHERE p.id_municipio IS NULL""") == 0, f"Municipio sem ancora: {name}")
    require(scalar(con, """SELECT COUNT(*) FROM escola e
        JOIN populacao p USING (ano, id_municipio)
        WHERE e.sigla_uf IS DISTINCT FROM p.sigla_uf
           OR e.rede IS NULL OR e.rede NOT IN ('1','2','3','4')
           OR e.tipo_localizacao IS NULL OR e.tipo_localizacao NOT IN ('1','2')
           OR e.tipo_situacao_funcionamento IS NULL
           OR e.tipo_situacao_funcionamento NOT IN ('1','2','3','4')
        """) == 0, "Dominio ou UF escolar invalido")
    for col in BINARY:
        require(scalar(con, f"""SELECT COUNT(*) FROM escola
            WHERE {col} IS NOT NULL AND {col} NOT IN (0,1)""") == 0,
                f"Dominio binario invalido: {col}")
    for col in QUANTITIES:
        require(scalar(con, f"""SELECT COUNT(*) FROM escola
            WHERE {col} < 0""") == 0, f"Quantidade negativa: {col}")
    con.execute("""
        CREATE TABLE gold_contexto_municipal AS
        SELECT p.ano, p.id_municipio, p.sigla_uf, d.nome_municipio,
               d.id_municipio IS NOT NULL AS tem_dimensao_operacional,
               p.populacao, b.pib, b.va_agropecuaria, b.va_industria,
               b.va_servicos, b.va_adespss,
               b.id_municipio IS NOT NULL AS tem_pib
        FROM populacao p
        LEFT JOIN pib b USING (ano, id_municipio)
        LEFT JOIN dim_municipio d ON p.id_municipio = d.id_municipio
    """)
    # Counts describe the public active subset. Denominators exclude nulls;
    # an empty subset has zero observed schools and NULL percentages/sums.
    metrics = [
        "COUNT(*) AS escolas_publicas_ativas",
        "COUNT(*) FILTER (WHERE rede = '3') AS escolas_municipais_ativas",
        "COUNT(*) FILTER (WHERE tipo_localizacao = '2') AS escolas_rurais",
        "100.0 * COUNT(*) FILTER (WHERE tipo_localizacao = '2') / COUNT(*) AS pct_escolas_rurais",
    ]
    for col in BINARY:
        metrics.extend([
            f"COUNT({col}) AS n_validos_{col}",
            f"COUNT(*) FILTER (WHERE {col} = 1) AS n_com_{col}",
            f"100.0 * COUNT(*) FILTER (WHERE {col} = 1) / "
            f"NULLIF(COUNT({col}), 0) AS pct_{col}",
        ])
    for col in QUANTITIES:
        metrics.extend([f"COUNT({col}) AS n_validos_{col}",
                        f"CAST(SUM({col}) AS BIGINT) AS soma_{col}"])
    con.execute(f"""
        CREATE TEMP TABLE escola_publica_agregada AS
        SELECT ano, id_municipio, {", ".join(metrics)}
        FROM escola
        WHERE tipo_situacao_funcionamento = '1' AND rede IN ('1','2','3')
        GROUP BY ano, id_municipio
    """)
    names = [x["nome"] for x in schema(con, "escola_publica_agregada")]
    expressions = []
    for col in names[2:]:
        expressions.append(
            f"COALESCE(e.{col}, 0) AS {col}"
            if col.startswith(("escolas_", "n_")) else f"e.{col}"
        )
    con.execute(f"""
        CREATE TABLE gold_contexto_escolar AS
        SELECT p.ano, p.id_municipio, p.sigla_uf,
               {", ".join(expressions)}
        FROM populacao p
        LEFT JOIN escola_publica_agregada e USING (ano, id_municipio)
    """)
    for table in OUTPUTS:
        keys(con, table, ("ano", "id_municipio"))
        require(count(con, table) == count(con, "populacao"),
                f"Cardinalidade divergente: {table}")
    expected = scalar(con, """SELECT COUNT(*) FROM escola
        WHERE rede IN ('1','2','3') AND tipo_situacao_funcionamento = '1'""")
    require(scalar(con, "SELECT SUM(escolas_publicas_ativas) FROM gold_contexto_escolar")
            == expected, "Escolas publicas ativas nao reconciliadas")
    for col in BINARY:
        require(scalar(con, f"""SELECT COUNT(*) FROM gold_contexto_escolar
            WHERE n_com_{col} > n_validos_{col}
               OR n_validos_{col} > escolas_publicas_ativas
               OR (n_validos_{col} = 0 AND pct_{col} IS NOT NULL)
               OR (n_validos_{col} > 0 AND
                   (pct_{col} IS NULL OR pct_{col} < 0 OR pct_{col} > 100))
        """) == 0, f"Agregacao invalida: {col}")


def export(con, table, staging):
    path = staging / table / "data.parquet"
    path.parent.mkdir()
    con.execute(f"COPY (SELECT * FROM {table} ORDER BY ano, id_municipio) "
                f"TO {quote(path)} (FORMAT PARQUET, COMPRESSION ZSTD)")
    relation = f"read_parquet({quote(path)})"
    require(schema(con, relation) == schema(con, table)
            and count(con, relation) == count(con, table),
            f"Parquet divergente: {table}")
    for a, b in ((relation, table), (table, relation)):
        require(scalar(con, f"""SELECT COUNT(*) FROM (
            SELECT * FROM {a} EXCEPT ALL SELECT * FROM {b}
        )""") == 0, f"Equivalencia divergente: {table}")
    return {
        "dataset": table, "arquivo": f"{table}/data.parquet",
        "linhas": count(con, relation), "schema": schema(con, relation),
        "sha256": sha256(path), "bytes_arquivo": path.stat().st_size,
        "cobertura_anual": {str(y): n for y, n in con.execute(
            f"SELECT ano, COUNT(*) FROM {relation} GROUP BY ano ORDER BY ano"
        ).fetchall()},
    }


def build(root, run_id, *, execute=False):
    root = Path(root).resolve()
    require(re.fullmatch(r"[a-f0-9]{32}", run_id), "Run ID invalido")
    base = root / "data/gold_analitica/contextos"
    attempt = uuid4().hex
    target = base / "runs" / run_id
    staging = base / f".staging_{attempt}"
    lock = base / f".lock_{run_id}"
    report_path = root / "reports/analytics/gold_analitica" / f"contextos_{attempt}.json"
    report = {"run_id_silver": run_id, "tentativa": attempt,
              "inicio_utc": datetime.now(timezone.utc).isoformat(),
              "status": "incompleto", "publicado": False,
              "modo": "execute" if execute else "validacao",
              "datasets": [], "falhas": [], "integridade": {},
              "uso_ml": "pendente_validacao_disponibilidade_temporal"}
    con = None
    owns_lock = owns_staging = False
    try:
        base.mkdir(parents=True, exist_ok=True)
        lock.mkdir()
        owns_lock = True
        require(not target.exists(), "Snapshot de contextos ja existe")
        staging.mkdir()
        owns_staging = True
        before = operational_hashes(root)
        con = duckdb.connect(":memory:")
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        con.execute(f"SET temp_directory={quote(staging / '.spill')}")
        inputs = load_inputs(con, root, run_id)
        print("[contextos] Construindo tabelas", flush=True)
        build_tables(con)
        report["datasets"] = [export(con, t, staging) for t in OUTPUTS]
        report["diagnostico"] = {
            "municipios_ano_sem_dimensao": scalar(con,
                "SELECT COUNT(*) FROM gold_contexto_municipal WHERE NOT tem_dimensao_operacional"),
            "municipios_ano_sem_pib": scalar(con,
                "SELECT COUNT(*) FROM gold_contexto_municipal WHERE NOT tem_pib"),
            "escolas_publicas_ativas": scalar(con,
                "SELECT SUM(escolas_publicas_ativas) FROM gold_contexto_escolar"),
            "municipios_ano_sem_escola_publica_ativa": scalar(con,
                "SELECT COUNT(*) FROM gold_contexto_escolar WHERE escolas_publicas_ativas = 0"),
        }
        con.close()
        con = None
        spill = staging / ".spill"
        if spill.exists():
            shutil.rmtree(spill)
        report["integridade"] = {
            "operacional_preservada": operational_hashes(root) == before,
            "arquivos_operacionais": len(before),
            "silver_preservada": all(sha256(p) == h for p, h in inputs.items()),
        }
        require(report["integridade"]["operacional_preservada"]
                and report["integridade"]["silver_preservada"], "Entrada alterada durante build")
        report["manifesto_silver_sha256"] = inputs[
            root / "data/silver_complementar/runs" / run_id / "manifest.json"]
        report["status"] = "ok"
        if execute:
            target.parent.mkdir(parents=True, exist_ok=True)
            require(not target.exists(), "Snapshot ja existe")
            report["publicado"] = True
            report["snapshot"] = target.relative_to(root).as_posix()
            dump(staging / "manifest.json", report)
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
        dump(report_path, report)
    return report, report_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--silver-run-id", required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    report, path = build(args.root, args.silver_run_id, execute=args.execute)
    print(json.dumps(report, indent=2, ensure_ascii=True))
    print("RELATORIO:", path)
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
