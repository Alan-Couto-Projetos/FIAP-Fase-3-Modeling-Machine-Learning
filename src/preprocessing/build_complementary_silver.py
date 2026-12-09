"""Build a local, versioned complementary Silver snapshot from approved Bronze."""
from __future__ import annotations

import argparse
from pathlib import Path
import json
import re
import shutil
from uuid import uuid4

from src.ingestion.complementary_sources import (
    SOURCES, data_fingerprint, now, sha256, write_json,
)
from src.preprocessing import complementary_silver as transform

TABLES = {
    "populacao": "silver_populacao",
    "pib": "silver_pib",
    "dicionario_censo": "silver_dicionario",
    "escola": "silver_escola",
}
TYPES = {"INTEGER": "BIGINT", "INT64": "BIGINT", "STRING": "VARCHAR"}


class SilverBuildError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise SilverBuildError(message)


def quote(path):
    return "'" + str(path.resolve()).replace("\\", "/").replace("'", "''") + "'"


def projection(columns):
    return ", ".join('"' + col.replace('"', '""') + '"' for col in columns)


def describe(con, relation):
    return [(row[0], row[1]) for row in con.execute(
        f"DESCRIBE SELECT * FROM {relation}"
    ).fetchall()]


def count(con, relation):
    return con.execute(f"SELECT COUNT(*) FROM {relation}").fetchone()[0]


def snapshot_inputs(root, run_id):
    require(re.fullmatch(r"[a-f0-9]{32}", run_id), "Run ID invalido")
    folder = root / "data/bronze_complementar/runs" / run_id
    manifest = folder / "manifest.json"
    require(manifest.is_file() and not manifest.is_symlink(), "Manifesto ausente ou invalido")
    digest = sha256(manifest)
    report = json.loads(manifest.read_text(encoding="utf-8"))
    require(report.get("run_id") == run_id and report.get("status") == "ok"
            and report.get("publicado") is True and report.get("falhas") == [],
            "Manifesto Bronze nao aprovado")
    entries = report["consultas"]
    items = {x["fonte"]: x for x in entries}
    require(len(entries) == len(SOURCES) and set(items) == set(SOURCES),
            "Fontes Bronze divergentes ou duplicadas")
    files = {}
    for name, (table, subfolder, columns, _, _) in SOURCES.items():
        entry = items[name]
        relative = f"{subfolder}/data.parquet"
        path = folder / relative
        require(entry["tabela"] == table and entry["arquivo"] == relative,
                f"Contrato de caminho/tabela divergente: {name}")
        require(path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(folder.resolve()),
                f"Parquet ausente ou fora do snapshot: {name}")
        require(path.stat().st_size == entry["bytes_arquivo"]
                and sha256(path) == entry["sha256"], f"Hash/tamanho divergente: {name}")
        require([x["nome"] for x in entry["schema"]] == columns
                and all(x["tipo"] in TYPES for x in entry["schema"]),
                f"Schema do manifesto invalido: {name}")
        require(type(entry["linhas"]) is int and entry["linhas"] > 0,
                f"Contagem do manifesto invalida: {name}")
        files[name] = path
    require(sha256(manifest) == digest, "Manifesto alterado durante leitura")
    return manifest, digest, items, files


def verify_input(con, name, entry, path):
    _, _, columns, _, years = SOURCES[name]
    relation = f"read_parquet({quote(path)})"
    require(describe(con, relation) == [(x["nome"], TYPES[x["tipo"]])
                                       for x in entry["schema"]],
            f"Schema fisico divergente: {name}")
    require(count(con, relation) == entry["linhas"], f"Contagem divergente: {name}")
    if years:
        coverage = {str(y): n for y, n in con.execute(
            f"SELECT ano, COUNT(*) FROM {relation} GROUP BY ano"
        ).fetchall()}
        require(set(coverage) == {str(y) for y in years}
                and coverage == entry["cobertura_anual"], f"Cobertura divergente: {name}")
    return relation


def differences(con, a, b, columns, years):
    """Compare multisets by year to limit peak memory; NULLs are preserved."""
    cols = projection(columns)
    total = 0
    for year in sorted(years) if years else [None]:
        where = "" if year is None else f" WHERE ano = {int(year)}"
        total += con.execute(f"""
            SELECT COUNT(*) FROM (
                SELECT {cols} FROM {a}{where}
                EXCEPT ALL
                SELECT {cols} FROM {b}{where}
            )
        """).fetchone()[0]
    return total


def build(root, run_id, *, execute=False, fingerprint=data_fingerprint):
    """Default mode performs the complete build without publishing a snapshot."""
    import duckdb

    root = Path(root).resolve()
    require(re.fullmatch(r"[a-f0-9]{32}", run_id), "Run ID invalido")
    attempt = uuid4().hex
    base = root / "data/silver_complementar"
    destination = base / "runs" / run_id
    staging = base / f".staging_{run_id}_{attempt}"
    lock = base / f".lock_{run_id}"
    report_path = (root / "reports/analytics/silver_complementar"
                   / f"build_{run_id}_{attempt}.json")
    report = {
        "run_id_bronze": run_id, "tentativa": attempt, "inicio_utc": now(),
        "modo": "execute" if execute else "validacao",
        "status": "incompleto", "publicado": False, "falhas": [],
        "datasets": [], "integridade": {"preservados": None, "bronze_preservada": None},
    }
    before = None
    con = None
    owns_lock = False
    owns_staging = False
    stage = "preflight"
    try:
        base.mkdir(parents=True, exist_ok=True)
        lock.mkdir()
        owns_lock = True
        require(not destination.exists(), "Snapshot Silver desse run ja existe")
        manifest, digest, items, files = snapshot_inputs(root, run_id)
        report["manifesto_bronze_sha256"] = digest
        print("[integridade] Calculando hashes operacionais", flush=True)
        before = fingerprint(root)
        report["integridade"]["arquivos"] = len(before)
        staging.mkdir()
        owns_staging = True
        spill = staging / ".spill"
        con = duckdb.connect(":memory:")
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        con.execute(f"SET temp_directory={quote(spill)}")
        relations = {}
        for name in TABLES:
            stage = f"entrada_{name}"
            relations[name] = verify_input(con, name, items[name], files[name])

        for name, fn in (
            ("populacao", transform.transformar_populacao),
            ("pib", transform.transformar_pib),
            ("dicionario_censo", transform.transformar_dicionario),
            ("escola", transform.transformar_escola),
        ):
            stage = f"transformacao_{name}"
            print(f"[{name}] Transformando", flush=True)
            result = fn(con, files[name])
            require(result["status"] == "ok" and result["linhas"] == items[name]["linhas"],
                    f"Transformacao divergente: {name}")
            report[name] = result
        stage = "relacionamentos"
        report["integracao_pib"] = transform.validar_integracao(con)
        report["integracao_escola"] = transform.validar_integracao_escolar(con)
        for name, integration in (("pib", report["integracao_pib"]),
                                  ("escola", report["integracao_escola"])):
            require(integration["status"] == "ok"
                    and integration["correspondentes"] == items[name]["linhas"]
                    and integration["sem_correspondencia"] == 0
                    and integration.get("divergencias_uf", 0) == 0,
                    f"Relacionamento divergente: {name}")

        for name, table in TABLES.items():
            stage = f"exportacao_{name}"
            print(f"[{name}] Exportando e verificando Parquet", flush=True)
            _, folder, columns, _, years = SOURCES[name]
            output = staging / folder / "data.parquet"
            output.parent.mkdir()
            require(count(con, table) == items[name]["linhas"], f"Contagem Silver: {name}")
            schema = describe(con, table)
            names = [x[0] for x in schema]
            require(len(names) == len(columns) + (3 if name == "escola" else 0)
                    and set(columns) <= set(names), f"Colunas Silver divergentes: {name}")
            a = differences(con, relations[name], table, columns, years)
            b = differences(con, table, relations[name], columns, years)
            require(a == b == 0, f"Equivalencia Bronze/Silver divergente: {name}")
            con.execute(f"COPY (SELECT * FROM {table}) TO {quote(output)} "
                        "(FORMAT PARQUET, COMPRESSION ZSTD)")
            persisted = f"read_parquet({quote(output)})"
            require(describe(con, persisted) == schema and
                    count(con, persisted) == items[name]["linhas"],
                    f"Schema/contagem do Parquet Silver divergente: {name}")
            c = differences(con, table, persisted, names, years)
            d = differences(con, persisted, table, names, years)
            require(c == d == 0, f"Equivalencia Parquet Silver divergente: {name}")
            report["datasets"].append({
                "fonte": name, "arquivo": f"{folder}/data.parquet",
                "linhas": items[name]["linhas"], "schema": [
                    {"nome": n, "tipo_duckdb": t} for n, t in schema],
                "bytes_arquivo": output.stat().st_size, "sha256": sha256(output),
                "bronze_menos_silver": a, "silver_menos_bronze": b,
                "tabela_menos_parquet": c, "parquet_menos_tabela": d,
            })
        con.close()
        con = None
        if spill.exists():
            shutil.rmtree(spill)

        stage = "integridade_final"
        print("[integridade] Verificando Bronze e base operacional", flush=True)
        report["integridade"]["bronze_preservada"] = (
            sha256(manifest) == digest
            and all(sha256(path) == items[name]["sha256"] for name, path in files.items())
        )
        report["integridade"]["preservados"] = fingerprint(root) == before
        require(all(report["integridade"][key] is True
                    for key in ("preservados", "bronze_preservada")),
                "Dados de entrada ou operacionais alterados")
        require(all(sha256(staging / x["arquivo"]) == x["sha256"]
                    for x in report["datasets"]), "Parquet Silver alterado antes da publicacao")
        report["total_registros"] = sum(x["linhas"] for x in report["datasets"])
        report.update(status="ok", fim_utc=now())
        if execute:
            stage = "publicacao"
            require(not destination.exists(), "Snapshot Silver ja existe")
            destination.parent.mkdir(parents=True, exist_ok=True)
            published = dict(report, publicado=True,
                             snapshot=destination.relative_to(root).as_posix())
            write_json(staging / "manifest.json", published)
            staging.rename(destination)
            owns_staging = False
            report = published
    except (Exception, KeyboardInterrupt) as error:
        report.update(status="interrompido" if isinstance(error, KeyboardInterrupt)
                      else "bloqueado", publicado=False)
        report["falhas"].append({"etapa": stage, "tipo": type(error).__name__,
                                 "mensagem": str(error)})
    finally:
        if con is not None:
            con.close()
        if owns_staging and staging.exists():
            shutil.rmtree(staging)
        if owns_lock:
            lock.rmdir()
        report.setdefault("fim_utc", now())
        write_json(report_path, report)
    return report, report_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bronze-run-id", required=True)
    parser.add_argument("--execute", action="store_true", help="Publicar snapshot validado")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-f0-9]{32}", args.bronze_run_id):
        parser.error("Run ID invalido")
    report, path = build(Path(__file__).resolve().parents[2], args.bronze_run_id,
                         execute=args.execute)
    print(json.dumps(report, indent=2, ensure_ascii=True))
    print(f"RELATORIO: {path}")
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
