
from __future__ import annotations

import json
import os
import re

from contextlib import contextmanager
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict
import psycopg

from dotenv import load_dotenv
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from src.monitoring.logging_config import configurar_logger


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")


logging = configurar_logger(
    nome="logger.src.messaging.batch_state",
    pasta="src_logger/messaging_logger",
)

BATCH_DB_RUNTIME = os.getenv(
    "BATCH_DB_RUNTIME",
    "local",
).strip().lower()


if BATCH_DB_RUNTIME == "docker":

    POSTGRES_DSN = os.getenv(
        "POSTGRES_DSN"
    )

elif BATCH_DB_RUNTIME == "local":

    POSTGRES_DSN = os.getenv(
        "POSTGRES_DSN_LOCAL"
    )

else:

    raise RuntimeError(
        "BATCH_DB_RUNTIME inválido. "
        "Utilize local ou docker."
    )


DB_SCHEMA = os.getenv(
    "BATCH_DB_SCHEMA",
    "operational",
)


class BatchStateError(RuntimeError):
    pass


def validar_snapshot_id(snapshot_id: str) -> None:

    if (
        not isinstance(snapshot_id, str)
        or not re.fullmatch(r"[a-f0-9]{64}", snapshot_id)
    ):

        raise BatchStateError(
            "Identificador de snapshot inválido."
        )




def validar_configuracoes() -> None:

    if not POSTGRES_DSN:

        variavel = (
            "POSTGRES_DSN"
            if BATCH_DB_RUNTIME == "docker"
            else "POSTGRES_DSN_LOCAL"
        )

        raise BatchStateError(
            f"{variavel} não configurado."
        )

    try:

        parametros = conninfo_to_dict(
            POSTGRES_DSN
        )

    except (psycopg.Error, ValueError):

        raise BatchStateError(
            "DSN PostgreSQL inválido."
        ) from None

    obrigatorios = (
        "host",
        "port",
        "dbname",
        "user",
        "password",
    )

    ausentes = [
        chave
        for chave in obrigatorios
        if not parametros.get(chave)
    ]

    if ausentes:

        raise BatchStateError(
            f"Parâmetros ausentes no DSN: {ausentes}"
        )

    if parametros["dbname"] != "pipeline_control":

        raise BatchStateError(
            "DSN aponta para um banco diferente "
            "de pipeline_control."
        )

    if parametros["user"] != "pipeline_user":

        raise BatchStateError(
            "DSN utiliza um usuário diferente "
            "de pipeline_user."
        )

    host = parametros["host"]
    porta = parametros["port"]

    if BATCH_DB_RUNTIME == "docker":

        if host != "postgres" or porta != "5432":

            raise BatchStateError(
                "DSN Docker incorreto. "
                "Esperado postgres:5432."
            )

    else:

        if (
            host not in ("localhost", "127.0.0.1")
            or porta != "5433"
        ):

            raise BatchStateError(
                "DSN local incorreto. "
                "Esperado localhost:5433 "
                "ou 127.0.0.1:5433."
            )

    if not re.fullmatch(
        r"[a-z_][a-z0-9_]{0,62}",
        DB_SCHEMA,
    ):

        raise BatchStateError(
            "Schema PostgreSQL inválido."
        )





def abrir_conexao():

    validar_configuracoes()

    try:

        return psycopg.connect(
            POSTGRES_DSN,
            connect_timeout=10,
            application_name="pipeline_batch_state",
            row_factory=dict_row,
        )

    except psycopg.Error:

        raise BatchStateError(
            "Não foi possível conectar ao PostgreSQL. "
            "Confira o DSN, as credenciais e o servidor."
        ) from None



def tabela():

    return sql.Identifier(
        DB_SCHEMA,
        "batch_state",
    )


@contextmanager
def conectar():
    """
    Abre uma transação PostgreSQL.

    Sucesso: commit.
    Exceção: rollback.
    Saída: fechamento da conexão.
    """

    with abrir_conexao() as conn:

        with conn.cursor() as cursor:

            cursor.execute(
                "SET LOCAL lock_timeout = '10s'"
            )

            cursor.execute(
                "SET LOCAL TIME ZONE 'UTC'"
            )

            yield cursor



def diagnosticar_conexao() -> dict:

    validar_configuracoes()

    parametros = conninfo_to_dict(
        POSTGRES_DSN
    )

    with conectar() as cursor:

        cursor.execute(
            """
            SELECT

                current_database()
                    AS database,

                current_user
                    AS usuario,

                inet_server_addr()::text
                    AS server_ip,

                inet_server_port()
                    AS server_port,

                pg_postmaster_start_time()
                    AS iniciado_em,

                version()
                    AS versao
            """
        )

        resultado = cursor.fetchone()

    return {
        "engine": "postgresql",
         "runtime": BATCH_DB_RUNTIME,
        "host_configurado": parametros.get("host"),
        "porta_configurada": parametros.get("port"),
        "banco_configurado": parametros.get("dbname"),
        "schema": DB_SCHEMA,
        **resultado,
    }



def inicializar_banco() -> None:

    with conectar() as cursor:

        # Serializa a inicialização do schema.
        cursor.execute(
            """
            SELECT pg_advisory_xact_lock(
                hashtextextended(%s, 0)
            )
            """,
            (f"batch_state_init:{DB_SCHEMA}",),
        )

        cursor.execute(
            sql.SQL(
                "CREATE SCHEMA IF NOT EXISTS {}"
            ).format(
                sql.Identifier(DB_SCHEMA)
            )
        )

        cursor.execute(
            sql.SQL(
                """
                CREATE TABLE IF NOT EXISTS {} (

                    snapshot_id VARCHAR(64)
                        PRIMARY KEY,

                    status VARCHAR(20)
                        NOT NULL
                        CHECK (
                            status IN (
                                'processing',
                                'gold_built',
                                'published',
                                'failed'
                            )
                        ),

                    attempts INTEGER
                        NOT NULL DEFAULT 1
                        CHECK (attempts >= 1),

                    created_at_utc TIMESTAMPTZ
                        NOT NULL DEFAULT NOW(),

                    updated_at_utc TIMESTAMPTZ
                        NOT NULL DEFAULT NOW(),

                    gold_run_id TEXT,

                    published_at_utc TIMESTAMPTZ,

                    bigquery_jobs JSONB,

                    last_error TEXT,

                    CONSTRAINT snapshot_id_valido
                        CHECK (
                            snapshot_id ~ '^[a-f0-9]{{64}}$'
                        ),

                    CONSTRAINT gold_run_obrigatorio
                        CHECK (
                            status NOT IN (
                                'gold_built',
                                'published'
                            )
                            OR gold_run_id IS NOT NULL
                        ),

                    CONSTRAINT publicacao_completa
                        CHECK (
                            status <> 'published'
                            OR (
                                published_at_utc IS NOT NULL
                                AND bigquery_jobs IS NOT NULL
                                AND jsonb_typeof(
                                    bigquery_jobs
                                ) = 'object'
                                AND bigquery_jobs <> '{{}}'::jsonb
                            )
                        )
                )
                """
            ).format(tabela())
        )

        cursor.execute(
            sql.SQL(
                """
                CREATE INDEX IF NOT EXISTS
                    idx_batch_state_status
                ON {} (status)
                """
            ).format(tabela())
        )

    parametros = conninfo_to_dict(POSTGRES_DSN)

    logging.info(
        "PostgreSQL inicializado | host=%s | porta=%s | "
        "database=%s | schema=%s",
        parametros.get("host"),
        parametros.get("port"),
        parametros.get("dbname"),
        DB_SCHEMA,
    )


def obter_estado(
    snapshot_id: str,
) -> dict | None:

    validar_snapshot_id(snapshot_id)

    with conectar() as cursor:

        cursor.execute(
            sql.SQL(
                """
                SELECT *
                FROM {}
                WHERE snapshot_id = %s
                """
            ).format(tabela()),
            (snapshot_id,),
        )

        return cursor.fetchone()


def lote_publicado(snapshot_id: str) -> bool:

    estado = obter_estado(snapshot_id)

    return (
        estado is not None
        and estado["status"] == "published"
    )


@contextmanager
def bloquear_processamento():
    """
    Bloqueio global de execução batch.

    Deve permanecer aberto durante:
    - construção da Gold;
    - validação;
    - publicação;
    - registro do estado final.

    A conexão libera o bloqueio ao ser encerrada.
    """

    conn = abrir_conexao()

    try:

        conn.autocommit = True

        with conn.cursor() as cursor:

            cursor.execute(
                """
                SELECT pg_try_advisory_lock(
                    hashtextextended(%s, 0)
                ) AS adquirido
                """,
                (f"gold_batch_execution:{DB_SCHEMA}",),
            )

            adquirido = cursor.fetchone()["adquirido"]

            if not adquirido:

                raise BatchStateError(
                    "Outro processamento Gold está ativo."
                )

            logging.info(
                "Bloqueio global batch adquirido."
            )

            try:

                yield

            finally:

                cursor.execute(
                    """
                    SELECT pg_advisory_unlock(
                        hashtextextended(%s, 0)
                    )
                    """,
                    (f"gold_batch_execution:{DB_SCHEMA}",),
                )

                logging.info(
                    "Bloqueio global batch liberado."
                )

    finally:

        conn.close()


def iniciar_processamento(
    snapshot_id: str,
) -> bool:
    """
    Registra uma tentativa.

    Retorna False se o lote já foi publicado.

    O consumidor deverá executar esta função
    dentro de bloquear_processamento().
    """

    validar_snapshot_id(snapshot_id)

    with conectar() as cursor:

        cursor.execute(
            sql.SQL(
                """
                INSERT INTO {} AS atual (
                    snapshot_id,
                    status,
                    attempts
                )

                VALUES (
                    %s,
                    'processing',
                    1
                )

                ON CONFLICT (snapshot_id)
                DO UPDATE SET

                    status = 'processing',

                    attempts = atual.attempts + 1,

                    updated_at_utc = NOW(),

                    gold_run_id = NULL,

                    published_at_utc = NULL,

                    bigquery_jobs = NULL,

                    last_error = NULL

                WHERE atual.status <> 'published'

                RETURNING snapshot_id, attempts
                """
            ).format(tabela()),
            (snapshot_id,),
        )

        registro = cursor.fetchone()

    if registro is None:

        logging.info(
            "Lote já publicado: %s",
            snapshot_id,
        )

        return False

    logging.info(
        "Processamento iniciado | snapshot_id=%s | tentativa=%s",
        snapshot_id,
        registro["attempts"],
    )

    return True


def registrar_gold_construida(
    snapshot_id: str,
    gold_run_id: str,
) -> None:

    validar_snapshot_id(snapshot_id)

    if (
        not isinstance(gold_run_id, str)
        or not gold_run_id.strip()
    ):

        raise BatchStateError(
            "Gold run_id ausente."
        )

    with conectar() as cursor:

        cursor.execute(
            sql.SQL(
                """
                UPDATE {}

                SET status = 'gold_built',

                    gold_run_id = %s,

                    updated_at_utc = NOW()

                WHERE snapshot_id = %s

                  AND status = 'processing'
                """
            ).format(tabela()),
            (
                gold_run_id,
                snapshot_id,
            ),
        )

        if cursor.rowcount != 1:

            raise BatchStateError(
                "Transição inválida para gold_built."
            )

    logging.info(
        "Gold construída | snapshot_id=%s | run_id=%s",
        snapshot_id,
        gold_run_id,
    )


def registrar_publicacao(
    snapshot_id: str,
    bigquery_jobs: dict,
) -> None:

    validar_snapshot_id(snapshot_id)

    if (
        not isinstance(bigquery_jobs, dict)
        or not bigquery_jobs
    ):

        raise BatchStateError(
            "Jobs BigQuery ausentes."
        )

    for nome_tabela, job_id in bigquery_jobs.items():

        if (
            not isinstance(nome_tabela, str)
            or not nome_tabela.strip()
            or not isinstance(job_id, str)
            or not job_id.strip()
        ):

            raise BatchStateError(
                "Identificador de job BigQuery inválido."
            )

    with conectar() as cursor:

        cursor.execute(
            sql.SQL(
                """
                UPDATE {}

                SET status = 'published',

                    published_at_utc = NOW(),

                    updated_at_utc = NOW(),

                    bigquery_jobs = %s,

                    last_error = NULL

                WHERE snapshot_id = %s

                  AND status = 'gold_built'
                """
            ).format(tabela()),
            (
                Jsonb(bigquery_jobs),
                snapshot_id,
            ),
        )

        if cursor.rowcount != 1:

            raise BatchStateError(
                "Transição inválida para published."
            )

    logging.info(
        "Lote publicado | snapshot_id=%s | jobs=%s",
        snapshot_id,
        len(bigquery_jobs),
    )


def registrar_falha(
    snapshot_id: str,
    erro: str,
) -> None:

    validar_snapshot_id(snapshot_id)

    with conectar() as cursor:

        cursor.execute(
            sql.SQL(
                """
                UPDATE {}

                SET status = 'failed',

                    last_error = %s,

                    updated_at_utc = NOW()

                WHERE snapshot_id = %s

                  AND status IN (
                      'processing',
                      'gold_built',
                      'failed'
                  )
                """
            ).format(tabela()),
            (
                str(erro),
                snapshot_id,
            ),
        )

        if cursor.rowcount != 1:

            raise BatchStateError(
                "Transição inválida para failed."
            )

    logging.error(
        "Falha batch | snapshot_id=%s | erro=%s",
        snapshot_id,
        erro,
    )


def listar_lotes() -> list[dict]:

    with conectar() as cursor:

        cursor.execute(
            sql.SQL(
                """
                SELECT *
                FROM {}
                ORDER BY created_at_utc, snapshot_id
                """
            ).format(tabela())
        )

        return cursor.fetchall()



if __name__ == "__main__":

    inicializar_banco()

    diagnostico = diagnosticar_conexao()

    resultado = {
        **diagnostico,
        "lotes": listar_lotes(),
    }

    print(
        json.dumps(
            resultado,
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )
