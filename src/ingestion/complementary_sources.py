"""Read-only BigQuery ingestion into versioned complementary Bronze snapshots."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import re
from pathlib import Path
import shutil
import sys
from uuid import uuid4

MIB = 1024**2
LIMIT = 2 * 1024**3
PRICE = 6.25
PAGE_SIZE = 10000

# Public source contracts: explicit projection, no SELECT *.
SOURCES = {
    "populacao": (
        "basedosdados.br_ibge_populacao.municipio", "populacao_municipal",
        "ano sigla_uf id_municipio populacao".split(),
        ("ano", "id_municipio"), set(range(2019, 2025)),
    ),
    "pib": (
        "basedosdados.br_ibge_pib.municipio", "pib_municipal",
        "ano id_municipio pib va_agropecuaria va_industria va_servicos va_adespss".split(),
        ("ano", "id_municipio"), set(range(2019, 2024)),
    ),
    "escola": (
        "basedosdados.br_inep_censo_escolar.escola", "censo_escolar",
        ("ano sigla_uf id_municipio id_escola rede tipo_localizacao "
         "tipo_situacao_funcionamento agua_potavel energia_inexistente "
         "esgoto_inexistente banheiro biblioteca_sala_leitura "
         "laboratorio_informatica quadra_esportes internet internet_alunos "
         "internet_aprendizagem banda_larga quantidade_computador_aluno "
         "quantidade_sala_utilizada quantidade_matricula_educacao_basica "
         "quantidade_matricula_fundamental_anos_iniciais "
         "quantidade_matricula_fundamental_2_ano alimentacao").split(),
        ("ano", "id_escola"), set(range(2019, 2025)),
    ),
    "dicionario_censo": (
        "basedosdados.br_inep_censo_escolar.dicionario", "dicionario_censo",
        "id_tabela nome_coluna chave cobertura_temporal valor".split(),
        (), set(),
    ),
}


class IngestionError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise IngestionError(message)


def now():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024**2), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sql(name):
    table, _, columns, _, years = SOURCES[name]
    projection = ",\n    ".join(f"`{column}`" for column in columns)
    return (f"SELECT\n    {projection}\nFROM `{table}`\n"
            + ("WHERE ano BETWEEN 2019 AND 2024\n" if years else "")
            + ";\n")


def load_sql(root, name):
    path = root / "src" / "ingestion" / "sql_complementar" / f"{name}.sql"
    sql = path.read_text(encoding="utf-8-sig")
    require(sql.split() == canonical_sql(name).split(),
            f"SQL fora do contrato: {name}")
    return sql, sha256(path)


def budget(estimate):
    # Conservative allowance for billing rounding and modest estimate drift.
    require(type(estimate) is int and estimate >= 0, "Estimativa invalida")
    return max(10 * MIB, ((estimate + MIB - 1) // MIB + 10) * MIB)


def estimate_cost(amount):
    return round(amount / 1024**4 * PRICE, 8)


def schema_info(fields):
    return [{"nome": f.name, "tipo": f.field_type, "modo": f.mode}
            for f in fields]


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False,
                                        default=str) + "\n", encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def write_parquet(path, fields, batches):
    import pyarrow as pa
    import pyarrow.parquet as pq

    kinds = {"INTEGER": pa.int64(), "INT64": pa.int64(),
             "STRING": pa.string(), "BOOLEAN": pa.bool_(), "BOOL": pa.bool_(),
             "FLOAT": pa.float64(), "FLOAT64": pa.float64(),
             "NUMERIC": pa.decimal128(38, 9)}
    schema = pa.schema([
        pa.field(f.name, kinds[f.field_type.upper()],
                 nullable=f.mode.upper() != "REQUIRED")
        for f in fields
    ])
    with pq.ParquetWriter(path, schema, compression="snappy") as writer:
        for rows in batches:
            writer.write_table(pa.Table.from_pylist(rows, schema=schema))
    file = pq.ParquetFile(path)
    require(file.schema_arrow.equals(schema), "Schema Parquet divergente")
    return file.metadata.num_rows


def data_fingerprint(root):
    """Read-only hash of the operational Phase 2 datasets, not the new Bronze."""
    result = {}
    for name in ("silver", "gold", "gold_streaming"):
        folder = root / "data" / name
        require(folder.is_dir(), f"Diretorio operacional ausente: {name}")
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                result[path.relative_to(root).as_posix()] = sha256(path)
    require(bool(result), "Nenhum arquivo operacional encontrado")
    return result


def extract(client, config_factory, location, root, *, execute=False,
            writer=write_parquet, fingerprint=data_fingerprint,
            resume_run_id=None, allow_missing=(), not_found=(), rpc_retry=None):
    """Always preflight all sources before submitting any billed query."""
    run_id = resume_run_id or uuid4().hex
    require(re.fullmatch(r"[a-f0-9]{32}", run_id), "Run ID invalido")
    require(not resume_run_id or execute, "Recuperacao exige --execute")
    require(not allow_missing or resume_run_id, "allow_missing exige recuperacao")
    require(set(allow_missing) <= SOURCES.keys(), "Fonte desconhecida")
    attempt = uuid4().hex
    reports = root / "reports" / "analytics" / "ingestion"
    report_path = reports / (
        f"ingestao_complementar_{run_id}_recovery_{attempt}.json"
        if resume_run_id else f"ingestao_complementar_{run_id}.json"
    )
    base = root / "data" / "bronze_complementar"
    original = base / f".staging_{run_id}"
    staging = (base / f".recovery_{run_id}_{attempt}" if resume_run_id else original)
    destination = base / "runs" / run_id
    report = {
        "run_id": run_id, "inicio_utc": now(), "modo": "execute" if execute else "dry_run",
        "status": "incompleto", "limite_bytes": LIMIT, "preco_referencia_usd_tib": PRICE,
        "consultas": [], "falhas": [], "publicado": False,
        "recuperacao": bool(resume_run_id), "tentativa": attempt,
    }
    current = "preflight"
    before = None
    def checkpoint():
        write_json(report_path, report)

    def progress(message):
        print(message, flush=True)

    rpc = {"retry": rpc_retry} if rpc_retry is not None else {}
    recovered_jobs = {}
    try:
        require(not destination.exists(), "Snapshot desse run ja publicado")
        if resume_run_id:
            require(original.is_dir() or (reports / f"ingestao_complementar_{run_id}.json").is_file(),
                    "Execucao original nao localizada")
        queries = {}
        for name in SOURCES:
            current = name
            sql, digest = load_sql(root, name)
            queries[name] = sql
            job_id = f"complementary_{run_id}_{name}"
            existing = None
            if resume_run_id:
                progress(f"[{name}] Consultando Job ID existente")
                try:
                    existing = client.get_job(job_id, location=location, timeout=30, **rpc)
                except not_found:
                    require(name in allow_missing,
                            f"Job ausente sem autorizacao para consulta nova: {name}")
                if existing is not None:
                    require(existing.job_id == job_id and existing.job_type == "query",
                            "Identidade ou tipo do job divergente")
                    require(existing.state == "DONE" and not existing.error_result,
                            f"Job existente nao concluido com sucesso: {name}")
                    require(existing.query.split() == sql.split(), "SQL do job divergente")
                    require(existing.destination is not None, "Job sem destino")
                    estimate = existing.total_bytes_processed
                    cap = existing.maximum_bytes_billed
                    require(type(estimate) is int and estimate >= 0, "Processamento ausente")
                    require(type(cap) is int and cap > 0, "Limite original do job ausente")
                    require(type(existing.total_bytes_billed) is int
                            and 0 <= existing.total_bytes_billed <= cap,
                            "Faturamento original fora do limite")
                    recovered_jobs[name] = existing
            if existing is None:
                job = client.query(sql, location=location, timeout=60, **rpc,
                                   job_config=config_factory(dry_run=True, use_query_cache=False))
                estimate = job.total_bytes_processed
                cap = budget(estimate)
            report["consultas"].append({
                "fonte": name, "tabela": SOURCES[name][0],
                "sql_sha256": digest, "bytes_estimados": estimate,
                "origem_estimativa": "processamento_job_existente" if existing else "dry_run",
                "maximum_bytes_billed": cap,
                "job_id": job_id,
                "job_reutilizado": existing is not None,
                **({"bytes_processados": existing.total_bytes_processed,
                    "bytes_faturados": existing.total_bytes_billed} if existing else {}),
            })
            checkpoint()
        total = sum(x["bytes_estimados"] for x in report["consultas"])
        caps = sum(x["maximum_bytes_billed"] for x in report["consultas"])
        report.update(total_bytes_estimados=total, total_limites_bytes=caps,
                      custo_estimado_usd=estimate_cost(total))
        current = "orcamento"
        require(total <= LIMIT and caps <= LIMIT, "Limite agregado excedido")
        if not execute:
            report["status"] = "ok"
            return report, report_path

        current = "integridade_inicial"
        progress("[integridade] Calculando hashes iniciais")
        before = fingerprint(root)
        report["integridade"] = {"arquivos": len(before), "preservados": None,
                                 "escopo": "tentativa_atual"}
        checkpoint()
        # Metadata is captured before extraction; modification timestamps do not
        # prove historical availability or guarantee a cross-table snapshot.
        for item in report["consultas"]:
            current = item["fonte"]
            table = client.get_table(item["tabela"], timeout=30, **rpc)
            fields = {f.name: f for f in table.schema}
            columns = SOURCES[current][2]
            require(all(c in fields for c in columns), "Coluna de origem ausente")
            item["origem_metadata"] = {
                "modificada_em": str(table.modified), "etag": table.etag,
                "observada_em_utc": now(),
                "schema": schema_info([fields[c] for c in columns]),
            }

        staging.mkdir(parents=True, exist_ok=False)
        for item in report["consultas"]:
            current = name = item["fonte"]
            _, folder, columns, keys, years = SOURCES[name]
            job_id = f"complementary_{run_id}_{name}"
            item["job_id"] = job_id
            checkpoint()
            job = recovered_jobs.get(name)
            if job is None:
                progress(f"[{name}] Submetendo consulta autorizada")
                job = client.query(
                    queries[name], location=location, job_id=job_id, job_retry=None,
                    timeout=60, **rpc,
                    job_config=config_factory(use_query_cache=False,
                                              maximum_bytes_billed=item["maximum_bytes_billed"]))
            else:
                progress(f"[{name}] Reutilizando resultado: {job_id}")
            rows = job.result(page_size=PAGE_SIZE, job_retry=None, timeout=120, **rpc)
            item["bytes_processados"] = job.total_bytes_processed
            item["bytes_faturados"] = job.total_bytes_billed
            billed = item["bytes_faturados"]
            require(type(billed) is int and 0 <= billed <= item["maximum_bytes_billed"],
                    "Faturamento ausente ou acima do limite")
            checkpoint()
            progress(f"[{name}] Download: {rows.total_rows} registros esperados")
            fields = list(rows.schema)
            require([f.name for f in fields] == columns, "Schema de resultado divergente")
            require([(f.name, f.field_type) for f in fields] ==
                    [(f["nome"], f["tipo"]) for f in item["origem_metadata"]["schema"]],
                    "Tipos de resultado divergentes da origem")
            require(all(f.mode.upper() != "REPEATED" for f in fields),
                    "Schema repetido nao suportado")
            path = staging / folder / "data.parquet"
            path.parent.mkdir()
            counts = Counter()
            null_keys = 0
            count = 0

            def batches():
                nonlocal null_keys, count
                for page in rows.pages:
                    batch = [dict(row.items()) for row in page]
                    for row in batch:
                        count += 1
                        if years:
                            counts[row["ano"]] += 1
                        if any(row[k] is None or not str(row[k]).strip() for k in keys):
                            null_keys += 1
                    if batch:
                        yield batch
                        item["linhas_recebidas"] = count
                        progress(f"[{name}] {count}/{rows.total_rows} registros gravados")
                        checkpoint()

            written = writer(path, fields, batches())
            require(count > 0 and count == written == rows.total_rows,
                    "Contagem de linhas divergente ou fonte vazia")
            require(not years or (years <= set(counts) <= set(range(2019, 2025))),
                    "Cobertura temporal inesperada")
            require(null_keys == 0, "Chaves obrigatorias ausentes")
            item.update(linhas=count, cobertura_anual=dict(sorted(counts.items())),
                        chaves_ausentes=null_keys, arquivo=f"{folder}/data.parquet",
                        bytes_arquivo=path.stat().st_size, sha256=sha256(path),
                        schema=schema_info(fields))
            checkpoint()
            progress(f"[{name}] Parquet validado: {count} registros")
        current = "integridade_final"
        progress("[integridade] Comparando hashes finais")
        report["integridade"]["preservados"] = fingerprint(root) == before
        require(report["integridade"]["preservados"], "Dados operacionais alterados")
        report["total_bytes_faturados"] = sum(x["bytes_faturados"] for x in report["consultas"])
        report["custo_referencia_bytes_faturados_usd"] = estimate_cost(report["total_bytes_faturados"])
        report.update(status="ok", publicado=True,
                      snapshot=destination.relative_to(root).as_posix(), fim_utc=now())
        current = "publicacao"
        write_json(staging / "manifest.json", report)
        destination.parent.mkdir(parents=True, exist_ok=True)
        staging.rename(destination)
    except KeyboardInterrupt:
        report.update(status="interrompido", publicado=False)
        report.pop("snapshot", None)
        report["falhas"].append({"etapa": current, "tipo": "KeyboardInterrupt",
                                 "mensagem": "Interrompido; staging preservado."})
    except Exception as error:
        # Avoid persisting credential-bearing third-party exception text.
        report.update(status="bloqueado", publicado=False)
        report.pop("snapshot", None)
        report["falhas"].append({"etapa": current, "tipo": type(error).__name__,
                                 "mensagem": str(error) if isinstance(error, IngestionError)
                                 else "Consulte a etapa e o tipo de erro."})
    finally:
        # A cancellation must not start a second expensive hash pass.
        if (before is not None and report["integridade"]["preservados"] is None
                and report["status"] != "interrompido"):
            try:
                report["integridade"]["preservados"] = fingerprint(root) == before
            except KeyboardInterrupt:
                report["status"] = "interrompido"
                report["falhas"].append({"etapa": "integridade_final", "tipo": "KeyboardInterrupt"})
            except (OSError, IngestionError):
                report["integridade"]["preservados"] = None
        report["fim_utc"] = report.get("fim_utc", now())
        checkpoint()
        if staging.exists() and report["status"] != "interrompido" and not resume_run_id:
            shutil.rmtree(staging)
    return report, report_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true",
                        help="Autoriza consultas reais; padrao: somente dry-run")
    parser.add_argument("--resume", metavar="RUN_ID", help="Reutiliza jobs de execucao anterior")
    parser.add_argument("--allow-missing", action="append", choices=tuple(SOURCES),
                        default=[], help="Autoriza nova consulta somente se o job desta fonte nao existir")
    args = parser.parse_args(argv)
    if args.resume and not args.execute:
        parser.error("--resume exige --execute")
    if args.allow_missing and not args.resume:
        parser.error("--allow-missing exige --resume")
    root = Path(__file__).resolve().parents[2]
    import os
    from dotenv import load_dotenv
    from google.cloud import bigquery
    from google.api_core.exceptions import NotFound
    from google.api_core.retry import Retry

    load_dotenv(root / ".env")
    project = os.getenv("PROJECT_ID")
    location = os.getenv("BIGQUERY_LOCATION") or "US"
    if not project:
        print("PROJECT_ID nao configurado.", file=sys.stderr)
        return 1
    client = bigquery.Client(project=project, location=location)
    try:
        report, path = extract(client, bigquery.QueryJobConfig, location, root,
                               execute=args.execute, resume_run_id=args.resume,
                               allow_missing=args.allow_missing, not_found=(NotFound,),
                               rpc_retry=Retry(deadline=120))
    finally:
        client.close()
    print(json.dumps(report, indent=2, ensure_ascii=True))
    print(f"RELATORIO: {path}")
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
