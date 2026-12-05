from google.cloud import bigquery
from pathlib import Path
from datetime import date, datetime, timezone
from dotenv import load_dotenv

import json
import os
import time
import uuid

from src.monitoring.logging_config import configurar_logger


RAIZ_PROJETO = Path(__file__).resolve().parents[2]

load_dotenv(RAIZ_PROJETO / ".env")

PROJECT_ID = os.getenv("PROJECT_ID")
BIGQUERY_LOCATION = os.getenv("BIGQUERY_LOCATION")
TABLE_ID = os.getenv("TABLE_ID")

BRONZE_ROOT = RAIZ_PROJETO / "data" / "bronze"
REPORTS = RAIZ_PROJETO / "reports" / "bigquery"

logging = configurar_logger(
    nome="logger.src.ingestion.bigQuery_alunos",
    pasta="src_logger/ingestion_logger"
)


def now():
    return datetime.now(timezone.utc).isoformat()


def validar_configuracoes():
    configuracoes = {
        "PROJECT_ID": PROJECT_ID,
        "BIGQUERY_LOCATION": BIGQUERY_LOCATION,
        "TABLE_ID": TABLE_ID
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


def salvar_auditoria(audit: dict):
    REPORTS.mkdir(parents=True, exist_ok=True)

    run_id = audit["run_id"]

    arquivo_execucao = (
        REPORTS / f"bigquery_ingestion_{run_id}.json"
    )

    arquivo_historico = (
        REPORTS / "bigquery_ingestion_runs.jsonl"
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
        "started_at_utc": now(),
        "project_id": PROJECT_ID,
        "source_table": TABLE_ID,
        "location": BIGQUERY_LOCATION,
        "job_id": None,
        "job_state": None,
        "rows_extracted": None,
        "total_bytes_processed": None,
        "total_bytes_billed": None,
        "cache_hit": None,
        "output_file": None,
        "status": "running"
    }

    arquivo_temporario = None

    try:

        validar_configuracoes()

        client = bigquery.Client(
            project=PROJECT_ID,
            location=BIGQUERY_LOCATION
        )

        query = f"""
            SELECT *
            FROM `{TABLE_ID}`
        """

        logging.info(
            "Iniciando extração do BigQuery"
        )

        logging.info("Run ID: %s", run_id)
        logging.info("Projeto: %s", PROJECT_ID)
        logging.info("Tabela: %s", TABLE_ID)
        logging.info("Localização: %s", BIGQUERY_LOCATION)

        # Envia a consulta para execução no BigQuery
        query_job = client.query(query)

        audit["job_id"] = query_job.job_id
        audit["job_project"] = query_job.project
        audit["job_location"] = query_job.location

        logging.info(
            "BigQuery Job ID: %s",
            query_job.job_id
        )

        # Aguarda a conclusão da consulta
        try:
            resultado = query_job.result()

        finally:
            audit["job_state"] = query_job.state
            audit["job_error_result"] = query_job.error_result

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

        # Transfere o resultado para o ambiente local
        logging.info(
            "Transferindo resultado do BigQuery"
        )

        dataframe = resultado.to_dataframe()

        audit["rows_extracted"] = len(dataframe)
        audit["query_total_rows"] = resultado.total_rows

        # Validação bloqueante da ingestão
        if dataframe.empty:
            raise RuntimeError(
                "A consulta retornou um dataset vazio. "
                "Ingestão bloqueada."
            )

        if (
            resultado.total_rows is not None
            and len(dataframe) != resultado.total_rows
        ):
            raise RuntimeError(
                "Divergência entre a quantidade de registros "
                "retornados pelo BigQuery e extraídos localmente."
            )

        hoje = date.today().isoformat()

        output_dir = (
            BRONZE_ROOT / "dados_alunos" / hoje
        )

        output_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        output_file = output_dir / "alunos.csv"

        arquivo_temporario = (
            output_dir / f"alunos_{run_id}.tmp"
        )

        logging.info(
            "Convertendo dados para CSV local"
        )

        # Escreve inicialmente em um arquivo temporário
        dataframe.to_csv(
            arquivo_temporario,
            index=False
        )

        # Publica o CSV somente após a escrita completa
        os.replace(
            arquivo_temporario,
            output_file
        )

        audit["output_file"] = str(output_file)

        audit["output_bytes"] = (
            output_file.stat().st_size
        )

        audit["status"] = "ok"

        logging.info(
            "Dados extraídos: %s registros",
            len(dataframe)
        )

        logging.info(
            "Arquivo salvo em: %s",
            output_file
        )

        logging.info(
            "Ingestão concluída com sucesso"
        )

    except Exception as exc:

        audit["status"] = "error"
        audit["error"] = repr(exc)

        logging.exception(
            "Falha durante a ingestão do BigQuery"
        )

        raise

    finally:

        if (
            arquivo_temporario is not None
            and arquivo_temporario.exists()
        ):
            arquivo_temporario.unlink()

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