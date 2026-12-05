from google.cloud import bigquery
from pathlib import Path
from datetime import date, datetime, timezone
from dotenv import load_dotenv

import hashlib
import json
import os
import time
import uuid

from src.monitoring.logging_config import configurar_logger


RAIZ_PROJETO = Path(__file__).resolve().parents[2]

load_dotenv(RAIZ_PROJETO / ".env")

PROJECT_ID = os.getenv("PROJECT_ID")
BIGQUERY_LOCATION = os.getenv("BIGQUERY_LOCATION")
TABLE_ID_DICIONARIO = os.getenv("TABLE_ID_DICIONARIO")

BRONZE_ROOT = RAIZ_PROJETO / "data" / "bronze"
REPORTS = RAIZ_PROJETO / "reports" / "bigquery"

logging = configurar_logger(
    nome="logger.src.ingestion.bigQuery_dicionario",
    pasta="src_logger/ingestion_logger"
)


def now():
    return datetime.now(timezone.utc).isoformat()


def validar_configuracoes():

    configuracoes = {
        "PROJECT_ID": PROJECT_ID,
        "BIGQUERY_LOCATION": BIGQUERY_LOCATION,
        "TABLE_ID_DICIONARIO": TABLE_ID_DICIONARIO
    }

    ausentes = [
        nome
        for nome, valor in configuracoes.items()
        if not valor or not valor.strip()
    ]

    if ausentes:
        raise RuntimeError(
            f"Variáveis obrigatórias ausentes: {ausentes}"
        )


def calcular_sha256(path: Path) -> str:

    digest = hashlib.sha256()

    with path.open("rb") as arquivo:

        for bloco in iter(
            lambda: arquivo.read(1024 * 1024),
            b""
        ):
            digest.update(bloco)

    return digest.hexdigest()


def salvar_auditoria(audit: dict):

    REPORTS.mkdir(
        parents=True,
        exist_ok=True
    )

    run_id = audit["run_id"]

    arquivo_execucao = (
        REPORTS / f"bigquery_dicionario_{run_id}.json"
    )

    arquivo_historico = (
        REPORTS / "bigquery_dicionario_runs.jsonl"
    )

    arquivo_execucao.write_text(
        json.dumps(
            audit,
            ensure_ascii=False,
            indent=2,
            default=str
        ),
        encoding="utf-8"
    )

    with arquivo_historico.open(
        "a",
        encoding="utf-8"
    ) as arquivo:

        arquivo.write(
            json.dumps(
                audit,
                ensure_ascii=False,
                default=str
            ) + "\n"
        )

    logging.info(
        "Auditoria salva em: %s",
        arquivo_execucao
    )


def main():

    run_id = str(uuid.uuid4())

    inicio = time.perf_counter()

    audit = {
        "run_id": run_id,
        "dataset": "dicionario",
        "started_at_utc": now(),
        "project_id": PROJECT_ID,
        "source_table": TABLE_ID_DICIONARIO,
        "location": BIGQUERY_LOCATION,
        "job_id": None,
        "job_state": None,
        "rows_extracted": None,
        "total_bytes_processed": None,
        "total_bytes_billed": None,
        "cache_hit": None,
        "output_file": None,
        "sha256": None,
        "schema": [],
        "status": "running"
    }

    arquivo_temporario = None
    client = None

    try:

        validar_configuracoes()

        client = bigquery.Client(
            project=PROJECT_ID,
            location=BIGQUERY_LOCATION
        )

        logging.info(
            "Iniciando extração do dicionário oficial"
        )

        logging.info("Run ID: %s", run_id)
        logging.info("Projeto: %s", PROJECT_ID)

        logging.info(
            "Tabela de origem: %s",
            TABLE_ID_DICIONARIO
        )

        logging.info(
            "Localização: %s",
            BIGQUERY_LOCATION
        )

        # Verifica a existência da tabela e obtém seu esquema.

        tabela = client.get_table(
            TABLE_ID_DICIONARIO
        )

        audit["schema"] = [
            {
                "name": campo.name,
                "type": campo.field_type,
                "mode": campo.mode,
                "description": campo.description
            }
            for campo in tabela.schema
        ]

        logging.info(
            "Tabela oficial localizada com sucesso"
        )

        logging.info(
            "Schema identificado:\n%s",
            json.dumps(
                audit["schema"],
                ensure_ascii=False,
                indent=2
            )
        )

        query = f"""
            SELECT *
            FROM `{TABLE_ID_DICIONARIO}`
        """

        # Executa a consulta no BigQuery.

        query_job = client.query(query)

        audit["job_id"] = query_job.job_id
        audit["job_project"] = query_job.project
        audit["job_location"] = query_job.location

        logging.info(
            "BigQuery Job ID: %s",
            query_job.job_id
        )

        try:

            resultado = query_job.result()

        finally:

            audit["job_state"] = query_job.state

            audit["job_error_result"] = (
                query_job.error_result
            )

            audit["job_started_at"] = query_job.started

            audit["job_finished_at"] = query_job.ended

            audit["total_bytes_processed"] = (
                query_job.total_bytes_processed
            )

            audit["total_bytes_billed"] = (
                query_job.total_bytes_billed
            )

            audit["cache_hit"] = query_job.cache_hit

            if query_job.started and query_job.ended:

                audit["query_duration_seconds"] = round(
                    (
                        query_job.ended - query_job.started
                    ).total_seconds(),
                    3
                )

        logging.info(
            "Status do job: %s",
            query_job.state
        )

        logging.info(
            "Bytes processados: %s",
            query_job.total_bytes_processed
        )

        logging.info(
            "Bytes faturados: %s",
            query_job.total_bytes_billed
        )

        logging.info(
            "Cache utilizado: %s",
            query_job.cache_hit
        )

        # Transfere o resultado para o ambiente local.

        logging.info(
            "Transferindo dicionário do BigQuery"
        )

        dataframe = resultado.to_dataframe()

        audit["rows_extracted"] = len(dataframe)

        audit["query_total_rows"] = (
            resultado.total_rows
        )

        audit["columns"] = list(dataframe.columns)

        # Validação bloqueante: dataset vazio.

        if dataframe.empty:

            raise RuntimeError(
                "O dicionário oficial está vazio. "
                "Ingestão bloqueada."
            )

        # Validação bloqueante: divergência de registros.

        if (
            resultado.total_rows is not None
            and len(dataframe) != resultado.total_rows
        ):

            raise RuntimeError(
                "Divergência entre a quantidade de registros "
                "retornados pelo BigQuery e extraídos "
                "localmente."
            )

        hoje = date.today().isoformat()

        output_dir = (
            BRONZE_ROOT / "dicionario" / hoje
        )

        output_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        output_file = output_dir / "dicionario.csv"

        arquivo_temporario = (
            output_dir / f"dicionario_{run_id}.tmp"
        )

        logging.info(
            "Convertendo dicionário para CSV"
        )

        # Preserva os dados e as colunas da fonte.

        dataframe.to_csv(
            arquivo_temporario,
            index=False,
            encoding="utf-8"
        )

        # Calcula o hash antes de disponibilizar o CSV.

        audit["sha256"] = calcular_sha256(
            arquivo_temporario
        )

        audit["output_bytes"] = (
            arquivo_temporario.stat().st_size
        )

        # Disponibiliza o CSV somente após a escrita completa.

        os.replace(
            arquivo_temporario,
            output_file
        )

        audit["output_file"] = str(output_file)

        audit["status"] = "ok"

        logging.info(
            "Registros extraídos: %s",
            len(dataframe)
        )

        logging.info(
            "Colunas identificadas: %s",
            list(dataframe.columns)
        )

        logging.info(
            "SHA-256: %s",
            audit["sha256"]
        )

        logging.info(
            "Arquivo salvo na Bronze: %s",
            output_file
        )

        logging.info(
            "Ingestão do dicionário concluída com sucesso"
        )

    except Exception as exc:

        audit["status"] = "error"

        audit["error"] = repr(exc)

        logging.exception(
            "Falha durante a extração do dicionário oficial"
        )

        raise

    finally:

        if (
            arquivo_temporario is not None
            and arquivo_temporario.exists()
        ):

            arquivo_temporario.unlink()

        if client is not None:
            client.close()

        audit["finished_at_utc"] = now()

        audit["duration_seconds"] = round(
            time.perf_counter() - inicio,
            3
        )

        salvar_auditoria(audit)

        logging.info(
            "Resultado da execução:\n%s",
            json.dumps(
                audit,
                ensure_ascii=False,
                indent=2,
                default=str
            )
        )


if __name__ == "__main__":
    main()