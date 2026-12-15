"""Gold analitica: metas declaradas nas fontes Silver, sem projecoes ou imputacao."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import shutil
from uuid import uuid4

YEARS = tuple(range(2024, 2031))
TARGET_COLUMNS = tuple(f"meta_alfabetizacao_{year}" for year in YEARS)
SCOPES = {
    "municipio": ("id_municipio", "Municipal", {2023: 5352, 2024: 5352}),
    "uf": ("sigla_uf", "Pública", {2023: 27, 2024: 27}),
    "brasil": (None, "Pública", {2023: 1, 2024: 1, 2025: 1}),
}
UFS = set("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split())
SCHEMA = {
    "abrangencia": "VARCHAR", "id_geografia": "VARCHAR", "rede": "VARCHAR",
    "ano_referencia": "INTEGER", "ano_alvo": "INTEGER",
    "meta_percentual": "DECIMAL(18,8)", "meta_informada": "BOOLEAN",
    "alvo_posterior_referencia": "BOOLEAN",
}
DATASET = "gold_metas_futuras"
KEYS = tuple(list(SCHEMA)[:5])


class MetaError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise MetaError(message)


def expected_columns(scope):
    geo = SCOPES[scope][0]
    return set(("ano", "rede", "taxa_alfabetizacao", "percentual_participacao",
                *TARGET_COLUMNS)) | ({geo} if geo else set()) | (
                    {"nivel_alfabetizacao"} if scope == "municipio" else set())


def parse_meta(raw):
    if raw is None or not str(raw).strip():
        return None
    try:
        value = Decimal(str(raw).strip())
        require(value.is_finite() and 0 <= value <= 100, "Meta fora do intervalo 0-100")
        require(value == value.quantize(Decimal("0.00000001")),
                "Precisao da meta excede oito casas decimais")
        return value.quantize(Decimal("0.00000001"))
    except InvalidOperation as exc:
        raise MetaError(f"Meta nao numerica: {raw!r}") from exc


def transform(scope, columns, rows, *, check_snapshot=True):
    """Preserva uma linha para cada celula de meta, inclusive nulos."""
    require(scope in SCOPES, "Abrangencia desconhecida")
    require(len(columns) == len(set(columns)) and set(columns) == expected_columns(scope),
            f"Schema de entrada divergente: {scope}")
    geo_col, network, expected = SCOPES[scope]
    seen = set()
    counts, missing = Counter(), Counter()
    result = []
    for row in rows:
        require(set(row) == set(columns), "Registro com colunas divergentes")
        year_text = row["ano"]
        require(year_text is not None and str(year_text) in {str(y) for y in expected},
                f"Ano de referencia invalido: {scope}")
        year = int(year_text)
        geo = row[geo_col] if geo_col else "BR"
        require(isinstance(geo, str) and bool(geo), f"Identificador ausente: {scope}")
        if scope == "municipio":
            require(re.fullmatch(r"[0-9]{7}", geo), "Identificador municipal invalido")
        elif scope == "uf":
            require(geo in UFS, "Sigla UF invalida")
        require(row["rede"] == network, f"Rede inesperada: {scope}")
        key = (geo, network, year)
        require(key not in seen, f"Chave duplicada: {scope}/{key}")
        seen.add(key)
        counts[year] += 1
        for target, column in zip(YEARS, TARGET_COLUMNS):
            meta = parse_meta(row[column])
            if meta is None:
                missing[year, target] += 1
            result.append((scope, geo, network, year, target, meta,
                           meta is not None, target > year))
    require(bool(result), f"Fonte vazia: {scope}")
    if check_snapshot:
        require(counts == expected, f"Cobertura de referencia divergente: {scope}")
        for year in expected:
            for target in YEARS:
                known = (120 if target == 2024 else 0) if scope == "municipio" else (
                    (3 if target == 2024 else 1) if scope == "uf" else 0)
                require(missing[year, target] == known,
                        f"Nulos divergentes: {scope}/{year}/{target}")
    return result


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(root):
    result = {}
    for folder in ("silver", "gold", "gold_streaming"):
        base = root / "data" / folder
        require(base.is_dir(), f"Diretorio operacional ausente: {folder}")
        for path in sorted(base.rglob("*")):
            if path.is_file():
                result[path.relative_to(root).as_posix()] = sha256(path)
    require(bool(result), "Base operacional vazia")
    return result


def quote(path):
    return "'" + Path(path).resolve().as_posix().replace("'", "''") + "'"


def dump(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=True, allow_nan=False) + "\n",
                    encoding="utf-8")


def source_path(root, scope):
    name = f"meta_alfabetizacao_{scope}"
    return root / "data/silver" / name / f"{name}.csv"


def schema(con, relation):
    return [{"nome": r[0], "tipo_duckdb": r[1]} for r in con.execute(
        f"DESCRIBE SELECT * FROM {relation}").fetchall()]


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]


def materialize(con, rows, staging):
    # CSV apenas temporario: tipos finais explicitos, sem inferencia numerica.
    temp = staging / "transformacao.csv"
    with temp.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(SCHEMA)
        writer.writerows(rows)
    relation = f"read_csv_auto({quote(temp)}, header=true, all_varchar=true)"
    projection = ", ".join(f'CAST("{col}" AS {typ}) AS "{col}"'
                           for col, typ in SCHEMA.items())
    con.execute(f"CREATE TABLE metas AS SELECT {projection} FROM {relation}")
    temp.unlink()
    expected_schema = [{"nome": c, "tipo_duckdb": t} for c, t in SCHEMA.items()]
    require(schema(con, "metas") == expected_schema, "Schema final divergente")
    actual = con.execute("SELECT * FROM metas").fetchall()
    require(Counter(actual) == Counter(rows), "Transformacao nao reconciliada")
    key = ", ".join(KEYS)
    require(scalar(con, f"SELECT COUNT(*) FROM (SELECT {key} FROM metas "
                   f"GROUP BY {key} HAVING COUNT(*) > 1)") == 0, "Chave final duplicada")
    out = staging / DATASET / "data.parquet"
    out.parent.mkdir()
    con.execute(f"COPY (SELECT * FROM metas ORDER BY {key}) TO {quote(out)} "
                "(FORMAT PARQUET, COMPRESSION ZSTD)")
    parquet = f"read_parquet({quote(out)})"
    require(schema(con, parquet) == expected_schema, "Schema Parquet divergente")
    for a, b in [(parquet, "metas"), ("metas", parquet)]:
        require(scalar(con, f"SELECT COUNT(*) FROM (SELECT * FROM {a} "
                       f"EXCEPT ALL SELECT * FROM {b})") == 0, "Parquet divergente")
    coverage = [
        {"abrangencia": s, "ano_referencia": r, "ano_alvo": a,
         "registros": n, "ausentes": m}
        for s, r, a, n, m in con.execute(
            "SELECT abrangencia, ano_referencia, ano_alvo, COUNT(*), "
            "COUNT(*) FILTER (WHERE NOT meta_informada) FROM metas "
            "GROUP BY ALL ORDER BY ALL").fetchall()
    ]
    return {"dataset": DATASET, "arquivo": f"{DATASET}/data.parquet",
            "linhas": len(rows), "schema": expected_schema,
            "sha256": sha256(out), "bytes_arquivo": out.stat().st_size,
            "metas_ausentes": sum(r[5] is None for r in rows),
            "equivalencia_logica": True, "cobertura": coverage}


def build(root, run_id, *, execute=False, check_snapshot=True):
    root = Path(root).resolve()
    require(re.fullmatch(r"[a-f0-9]{32}", run_id), "Run ID invalido")
    base = root / "data/gold_analitica/metas"
    attempt = uuid4().hex
    target = base / "runs" / run_id
    staging = base / f".staging_{attempt}"
    lock = base / f".lock_{run_id}"
    path = root / "reports/analytics/gold_analitica" / f"metas_{attempt}.json"
    report = {"run_id_referencia": run_id, "tentativa": attempt,
              "inicio_utc": datetime.now(timezone.utc).isoformat(),
              "status": "incompleto", "publicado": False,
              "modo": "execute" if execute else "validacao", "datasets": [],
              "fontes": [], "falhas": [], "integridade": {},
              "finalidade": "metas_declaradas_nao_projecoes_nao_features"}
    con = None
    owns_lock = owns_staging = False
    try:
        import duckdb
        base.mkdir(parents=True, exist_ok=True)
        lock.mkdir()
        owns_lock = True
        require(not target.exists(), "Snapshot de metas ja existe")
        staging.mkdir()
        owns_staging = True
        before = fingerprint(root)
        if check_snapshot:
            require(len(before) == 29, "Inventario operacional divergente")
        con = duckdb.connect(":memory:")
        con.execute("SET threads=2")
        con.execute("SET memory_limit='1GB'")
        con.execute(f"SET temp_directory={quote(staging / '.spill')}")
        rows = []
        for scope in SCOPES:
            source = source_path(root, scope)
            require(source.is_file() and not source.is_symlink(), f"Fonte ausente: {scope}")
            relative = source.relative_to(root).as_posix()
            relation = f"read_csv_auto({quote(source)}, header=true, all_varchar=true)"
            cursor = con.execute(f"SELECT * FROM {relation}")
            fields = [c[0] for c in cursor.description]
            raw = [dict(zip(fields, r)) for r in cursor.fetchall()]
            rows.extend(transform(scope, fields, raw, check_snapshot=check_snapshot))
            report["fontes"].append({"abrangencia": scope, "arquivo": relative,
                                     "linhas": len(raw), "sha256": before[relative]})
            print(f"[{scope}] Metas transformadas", flush=True)
        dataset = materialize(con, rows, staging)
        report["datasets"] = [dataset]
        if check_snapshot:
            require(dataset["linhas"] == 75327 and dataset["metas_ausentes"] == 258,
                    "Totais de referencia divergentes")
        con.close()
        con = None
        if (staging / ".spill").exists():
            shutil.rmtree(staging / ".spill")
        report["integridade"] = {"operacional_preservada": fingerprint(root) == before,
                                 "arquivos_operacionais": len(before)}
        require(report["integridade"]["operacional_preservada"], "Entrada operacional alterada")
        report["status"] = "ok"
        if execute:
            target.parent.mkdir(parents=True, exist_ok=True)
            require(not target.exists(), "Snapshot de metas ja existe")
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
        dump(path, report)
    return report, path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-run-id", required=True)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    report, path = build(args.root, args.reference_run_id, execute=args.execute)
    print(json.dumps(report, indent=2, ensure_ascii=True))
    print("RELATORIO:", path)
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
