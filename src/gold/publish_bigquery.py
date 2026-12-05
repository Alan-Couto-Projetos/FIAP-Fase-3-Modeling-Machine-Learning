from __future__ import annotations
import json, os, tempfile, time, uuid
from datetime import datetime, timezone
from pathlib import Path
import logging
import duckdb
from google.cloud import bigquery
from google.api_core.exceptions import NotFound

from src.gold.config import GOLD_PRODUCTS
from src.gold.validate_gold import validate_gold
from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logger.src.gold.build_gold", pasta="src_logger/gold_logger")

ROOT = Path(__file__).resolve().parents[2]
GOLD_ROOT = Path(os.getenv("GOLD_ROOT", ROOT / "data" / "gold")).resolve()
REPORTS = ROOT / "reports" / "bigquery"
PROJECT = os.getenv("GCP_PROJECT_ID", "").strip()
DATASET = os.getenv("BIGQUERY_DATASET", "gold_alfabetizacao").strip()
LOCATION = os.getenv("BIGQUERY_LOCATION", "US").strip()
WRITE = os.getenv("BIGQUERY_WRITE_DISPOSITION", "WRITE_TRUNCATE").strip()
PARTITION_YEAR = os.getenv("BIGQUERY_PARTITION_BY_YEAR", "true").lower() in {"1", "true", "yes", "sim"}

def verificar_tabelas_bigquery(
    client: bigquery.Client,
) -> dict[str, bool]:

    resultados = {}

    for produto in GOLD_PRODUCTS:
        table_id = f"{PROJECT}.{DATASET}.{produto}"

        try:
            client.get_table(table_id)
            resultados[produto] = True

        except NotFound:
            resultados[produto] = False

    return resultados


def now(): return datetime.now(timezone.utc).isoformat()
def qstr(s): return "'" + str(s).replace("\\", "\\\\").replace("'", "''") + "'"

def bq_type(t: str) -> str:
    t = t.upper()
    if "BOOL" in t: return "BOOL"
    if "TIMESTAMP" in t: return "TIMESTAMP"
    if t == "DATE": return "DATE"
    if "DECIMAL" in t or "NUMERIC" in t: return "NUMERIC"
    if any(x in t for x in ("DOUBLE", "FLOAT", "REAL")): return "FLOAT64"
    if any(x in t for x in ("BIGINT", "INTEGER", "INT", "UBIGINT")): return "INT64"
    if "BLOB" in t: return "BYTES"
    return "STRING"  # IDs remain strings, preserving leading zeros.

def parquet_paths(product: str):
    folder = GOLD_ROOT / product
    return sorted(p for p in folder.rglob("*.parquet") if p.is_file()) if folder.exists() else []

def flatten_product(product: str, paths: list[Path], temp: Path):
    con = duckdb.connect(":memory:")
    con.execute("SET memory_limit='2GB'")
    con.execute("SET threads=2")
    path_list = "[" + ",".join(qstr(p) for p in map(str, paths)) + "]"
    rel = f"read_parquet({path_list}, hive_partitioning=true, union_by_name=true)"
    desc = con.execute(f"DESCRIBE SELECT * FROM {rel}").fetchall()
    if not desc: raise RuntimeError(f"Schema não identificado para {product}")
    schema = [bigquery.SchemaField(row[0], bq_type(row[1]), mode="NULLABLE") for row in desc]
    count = int(con.execute(f"SELECT COUNT(*) FROM {rel}").fetchone()[0])
    if count == 0: raise RuntimeError(f"Produto Gold vazio: {product}; carga bloqueada")
    target = temp / f"{product}.parquet"
    con.execute(f"COPY (SELECT * FROM {rel}) TO {qstr(target)} (FORMAT PARQUET, COMPRESSION ZSTD)")
    con.close()
    return target, schema, count

def publish_product(product: str, client: bigquery.Client, tmp: Path, audit: dict) -> dict:
    """
    Publica um produto Gold específico no BigQuery.
    """
    t0 = time.perf_counter()
    paths = parquet_paths(product)
    if not paths: 
        raise FileNotFoundError(f"Parquet ausente: {GOLD_ROOT / product}")
    
    flat, schema, source_rows = flatten_product(product, paths, tmp)
    schema_json = [{"name": f.name, "type": f.field_type, "mode": f.mode} for f in schema]
    
    schema_dir = REPORTS / "schemas"
    schema_dir.mkdir(parents=True, exist_ok=True)
    (schema_dir / f"{product}.json").write_text(json.dumps(schema_json, indent=2), encoding="utf-8")
    
    table_id = f"{PROJECT}.{DATASET}.{product}"
    cfg = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET, 
        schema=schema, 
        write_disposition=WRITE, 
        create_disposition=bigquery.CreateDisposition.CREATE_IF_NEEDED
    )
    
    if PARTITION_YEAR and product in GOLD_PRODUCTS[2:] and any(f.name.lower() == "ano" and f.field_type in {"INT64", "INTEGER"} for f in schema):
        cfg.range_partitioning = bigquery.RangePartitioning(field="ano", range_=bigquery.PartitionRange(start=2000, end=2035, interval=1))
    
    with flat.open("rb") as stream:
        job = client.load_table_from_file(stream, table_id, job_config=cfg, location=LOCATION)
        audit.setdefault("submitted_jobs", {})[product] = {
            "job_id": job.job_id, "table_id": table_id, "location": LOCATION
        }
        job.result()
        
    table = client.get_table(table_id)
    dest_rows = int(table.num_rows)
    
    if WRITE != "WRITE_APPEND" and dest_rows != source_rows:
        raise RuntimeError(f"Contagem divergente {table_id}: origem={source_rows}, destino={dest_rows}, job={job.job_id}")
    
    table_result = {
        "table_id": table_id, 
        "job_id": job.job_id, 
        "source_rows": source_rows, 
        "destination_rows": dest_rows, 
        "schema": schema_json, 
        "duration_seconds": round(time.perf_counter() - t0, 3), 
        "source_parquet_files": len(paths), 
        "source_bytes": sum(p.stat().st_size for p in paths), 
        "status": "ok"
    }
    
    audit["tables"][product] = table_result
    return table_result


def publish_all_gold() -> list[dict]:
    """
    Publica os produtos Gold no BigQuery.
    Retorna o resultado quando todas as publicações terminam.
    Deve propagar exceções se alguma publicação falhar.
    """
    if not PROJECT: 
        raise RuntimeError("Defina GCP_PROJECT_ID")
    if WRITE != "WRITE_TRUNCATE":
        raise RuntimeError("Recuperação integral exige WRITE_TRUNCATE")

    run_id, start = str(uuid.uuid4()), time.perf_counter()
    audit = {
        "run_id": run_id, 
        "started_at_utc": now(), 
        "project_id": PROJECT, 
        "dataset_id": DATASET, 
        "location": LOCATION, 
        "write_disposition": WRITE, 
        "status": "running", 
        "tables": {}
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    
    resultados = []

    try:

        quality_report = validate_gold(
            gold_root=GOLD_ROOT,
            report_name=(
                f"gold_pre_publish_{run_id}.json"
            ),
        )

        audit["quality_gate"] = quality_report

        if quality_report["status"] != "ok":

            raise RuntimeError(
                "Publicação BigQuery bloqueada: "
                "camada Gold reprovada no Quality Gate."
            )

        logging.info(
            "Quality Gate aprovado. "
            "Iniciando publicação no BigQuery."
        )

        client = bigquery.Client(project=PROJECT)
        ds = bigquery.Dataset(f"{PROJECT}.{DATASET}")
        ds.location = LOCATION
        client.create_dataset(ds, exists_ok=True)
        
        with tempfile.TemporaryDirectory(prefix="gold_bq_") as tmpdir:
            tmp = Path(tmpdir)
            for produto in GOLD_PRODUCTS:
                resultado = publish_product(produto, client, tmp, audit)
                resultados.append(resultado)
                
        audit["status"] = "ok"
    except Exception as exc:
        audit["status"] = "error"
        audit["error"] = repr(exc)
        raise
    finally:
        audit["finished_at_utc"] = now()
        audit["duration_seconds"] = round(time.perf_counter() - start, 3)
        with (REPORTS / "bigquery_publish_runs.jsonl").open("a", encoding="utf-8") as f: 
            f.write(json.dumps(audit, ensure_ascii=False, default=str) + "\n")
        (REPORTS / f"bigquery_publish_{run_id}.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(json.dumps(audit, ensure_ascii=False, indent=2, default=str))
        
    return resultados


def main() -> int:
    try:
        publish_all_gold()
        return 0
    except Exception:
        logging.exception("Falha na publicação da camada Gold no BigQuery")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

