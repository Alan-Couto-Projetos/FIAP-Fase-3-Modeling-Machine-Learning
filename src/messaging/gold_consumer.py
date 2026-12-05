from __future__ import annotations

import json
import os
import signal
import sys
from datetime import datetime, timezone
from pathlib import Path

from confluent_kafka import Consumer

from src.silver.common import DATASETS

from src.gold.config import GOLD_ROOT
from src.gold.build_gold import build_gold
from src.gold.publish_bigquery import publish_all_gold, WRITE

from src.messaging.silver_snapshot import (
    validar_snapshot,
    obter_fontes_gold,
)

from src.messaging.batch_state import (
    inicializar_banco,
    bloquear_processamento,
    lote_publicado,
    iniciar_processamento,
    registrar_gold_construida,
    registrar_publicacao,
    registrar_falha,
)

from src.monitoring.logging_config import configurar_logger


logging = configurar_logger(
    nome="logging.src.messaging.gold_consumer",
    pasta="src_logger/messaging_logger",
)


RUNNING = True

# Migracao pontual: equivalencia comprovada por SHA-256 e EXCEPT ALL.
# IDs vinculam os manifestos aos arquivos efetivamente comparados.
SNAPSHOT_CANONICO = "b26345190f8c02b2a37a40b9d43a5f35b396455ef61f20233a1509fbfb37e536"
SNAPSHOTS_EQUIVALENTES = frozenset({
    "c0e06479c735487654e47763cf8ce3fbe885e41c5df563aebd781b94abcf2b5a",
    "ee5b82098465747231d993db493e71218a393332977552e7a516f0aa7971f932",
    "a1014a7b299d48f6a5281ef0213ae66201d034e415c51b64e9f6f7f91d244c45",
    "856fbff2d799bc96fc1a5bcc65fcfdf1be4b184316186487453571f96d76e51b",
})
AUDIT_EQUIVALENCIA = Path(__file__).resolve().parents[2] / "reports" / "gold_snapshot_equivalence.jsonl"


def registrar_equivalencia(event: dict, message, resultado: dict) -> None:
    # A auditoria precede o commit. Reentregas podem repetir o registro;
    # topic/partition/offset identificam a mesma mensagem.
    if resultado.get("status") not in {"published", "already_published"}:
        raise RuntimeError("Publicacao canonica nao confirmada.")
    if resultado.get("snapshot_id") != SNAPSHOT_CANONICO:
        raise RuntimeError("Snapshot canonico divergente.")
    registro = {
        "status": "equivalent_to_published",
        "snapshot_id": event["snapshot_id"],
        "canonical_snapshot_id": SNAPSHOT_CANONICO,
        "canonical_result": resultado["status"],
        "topic": message.topic(),
        "partition": message.partition(),
        "offset": message.offset(),
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence": "SHA256 + EXCEPT ALL bidirecional; 28 equivalencias consolidadas",
    }
    AUDIT_EQUIVALENCIA.parent.mkdir(parents=True, exist_ok=True)
    with AUDIT_EQUIVALENCIA.open("a", encoding="utf-8") as arquivo:
        arquivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
        arquivo.flush()
        os.fsync(arquivo.fileno())
    logging.info("Snapshot historico equivalente | original=%s | canonico=%s | offset=%s", registro["snapshot_id"], SNAPSHOT_CANONICO, registro["offset"])


ARTEFATOS_GOLD_ESPERADOS = {
    "dim_uf",
    "dim_municipio",
    "fact_alunos",
    "gold_indicador_municipio",
    "gold_indicador_uf",
    "gold_indicador_brasil",
    "gold_comparacao_metas_municipio",
    "gold_comparacao_metas_uf",
    "gold_comparacao_metas_brasil",
    "gold_evolucao_alfabetizacao",
}


class ErroEventoGold(ValueError):
    """Evento Gold inválido ou incompatível."""


def produtos_gold_ausentes() -> list[str]:

    ausentes = []

    for produto in sorted(ARTEFATOS_GOLD_ESPERADOS):

        pasta = GOLD_ROOT / produto

        arquivos = (
            list(pasta.rglob("*.parquet"))
            if pasta.is_dir()
            else []
        )

        if not arquivos:
            ausentes.append(produto)
            continue

        if any(
            not arquivo.is_file()
            or arquivo.stat().st_size == 0
            for arquivo in arquivos
        ):
            ausentes.append(produto)

    return ausentes


def stop_consumer(*_args):

    global RUNNING
    RUNNING = False


def create_consumer() -> Consumer:

    return Consumer({
        "bootstrap.servers": os.getenv(
            "KAFKA_BOOTSTRAP_SERVERS",
            "localhost:9092",
        ),
        "group.id": os.getenv(
            "GOLD_KAFKA_GROUP_ID",
            "gold-builder",
        ),
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
            "session.timeout.ms": 120000,
            "heartbeat.interval.ms": 10000,
        "enable.auto.offset.store": False,
        "max.poll.interval.ms": int(
            os.getenv(
                "GOLD_MAX_POLL_INTERVAL_MS",
                "1800000",
            )
        ),
    })


def confirmar_mensagem(
    consumer: Consumer,
    message,
) -> None:

    offsets = consumer.commit(
        message=message,
        asynchronous=False,
    )

    if not offsets:
        raise RuntimeError(
            "Kafka não retornou offsets confirmados."
        )

    erros = [
        str(offset.error)
        for offset in offsets
        if offset.error is not None
    ]

    if erros:
        raise RuntimeError(
            f"Falha na confirmação dos offsets: {erros}"
        )

    logging.info(
        "Offset Gold confirmado | "
        "topic=%s | partition=%s | offset=%s",
        message.topic(),
        message.partition(),
        message.offset(),
    )


def validar_manifesto_silver(event: dict) -> dict:

    if not isinstance(event, dict):
        raise ErroEventoGold(
            "Evento Gold precisa ser um objeto JSON."
        )

    if event.get("event_type") != "silver.batch.published":
        raise ErroEventoGold(
            "Tipo de evento de lote inválido."
        )

    if event.get("schema_version") != 2:
        raise ErroEventoGold(
            "Evento de lote incompatível. "
            "A versão 2 do schema é obrigatória."
        )

    snapshot_id = event.get("snapshot_id")
    event_id = event.get("event_id")

    if (
        not isinstance(snapshot_id, str)
        or not snapshot_id
    ):
        raise ErroEventoGold(
            "snapshot_id é obrigatório."
        )

    if event_id != snapshot_id:
        raise ErroEventoGold(
            "event_id deve corresponder ao snapshot_id."
        )

    datasets = event.get("datasets")

    if (
        not isinstance(datasets, list)
        or not datasets
        or not all(
            isinstance(item, str)
            for item in datasets
        )
    ):
        raise ErroEventoGold(
            "Lista de datasets inválida."
        )

    if (
        set(datasets) != set(DATASETS)
        or len(datasets) != len(set(datasets))
    ):
        raise ErroEventoGold(
            "Lote Silver incompleto ou com duplicidades."
        )

    hashes = event.get("dataset_hashes")

    if (
        not isinstance(hashes, dict)
        or set(hashes) != set(DATASETS)
    ):
        raise ErroEventoGold(
            "Manifesto de hashes incompleto."
        )

    manifesto = validar_snapshot(snapshot_id)

    if hashes != manifesto["dataset_hashes"]:
        raise ErroEventoGold(
            "Hashes do evento divergem do snapshot."
        )

    if set(datasets) != set(manifesto["datasets"]):
        raise ErroEventoGold(
            "Datasets do evento divergem do snapshot."
        )

    if (
        event.get("total_datasets")
        != manifesto["total_datasets"]
    ):
        raise ErroEventoGold(
            "Quantidade de datasets divergente."
        )

    if (
        event.get("total_bytes")
        != manifesto["total_bytes"]
    ):
        raise ErroEventoGold(
            "Volume do snapshot divergente."
        )

    logging.info(
        "Manifesto Silver aprovado | "
        "snapshot_id=%s | datasets=%s | bytes=%s",
        snapshot_id,
        manifesto["total_datasets"],
        manifesto["total_bytes"],
    )

    return manifesto


def validar_publicacao_bigquery(
    resultados: list[dict],
) -> dict[str, str]:

    if not isinstance(resultados, list):
        raise RuntimeError(
            "Resultado BigQuery inválido."
        )

    jobs = {}

    for resultado in resultados:

        if not isinstance(resultado, dict):
            raise RuntimeError(
                "Resultado de publicação inválido."
            )

        table_id = resultado.get("table_id")
        job_id = resultado.get("job_id")

        if (
            not isinstance(table_id, str)
            or not table_id.strip()
        ):
            raise RuntimeError(
                "Publicação sem table_id."
            )

        produto = table_id.rsplit(".", 1)[-1]

        if produto not in ARTEFATOS_GOLD_ESPERADOS:
            raise RuntimeError(
                f"Produto BigQuery inesperado: {produto}"
            )

        if produto in jobs:
            raise RuntimeError(
                f"Produto publicado em duplicidade: {produto}"
            )

        if resultado.get("status") != "ok":
            raise RuntimeError(
                f"Publicação reprovada: {produto}"
            )

        if (
            not isinstance(job_id, str)
            or not job_id.strip()
        ):
            raise RuntimeError(
                f"Job BigQuery ausente: {produto}"
            )

        origem = resultado.get("source_rows")
        destino = resultado.get("destination_rows")

        if (
            type(origem) is not int
            or type(destino) is not int
            or origem <= 0
            or origem != destino
        ):
            raise RuntimeError(
                f"Contagem BigQuery divergente: {produto} | "
                f"origem={origem} | destino={destino}"
            )

        jobs[produto] = job_id

    ausentes = (
        ARTEFATOS_GOLD_ESPERADOS - set(jobs)
    )

    if ausentes:
        raise RuntimeError(
            "Publicação BigQuery incompleta. "
            f"Produtos ausentes: {sorted(ausentes)}"
        )

    if len(set(jobs.values())) != len(jobs):
        raise RuntimeError(
            "IDs de jobs BigQuery duplicados."
        )

    logging.info(
        "Publicação BigQuery validada | produtos=%s",
        len(jobs),
    )

    return jobs


def processar_lote_gold(event: dict) -> dict:

    if WRITE != "WRITE_TRUNCATE":
        raise RuntimeError("Fluxo Gold exige WRITE_TRUNCATE.")

    manifesto = validar_manifesto_silver(event)

    snapshot_id = manifesto["snapshot_id"]

    # Apenas os quatro IDs auditados podem ser redirecionados.
    # Valida primeiro o evento original e depois o snapshot canonico.
    if snapshot_id in SNAPSHOTS_EQUIVALENTES:
        manifesto = validar_snapshot(SNAPSHOT_CANONICO)
        if manifesto.get("snapshot_id") != SNAPSHOT_CANONICO:
            raise ErroEventoGold("Manifesto canonico divergente.")
        snapshot_id = SNAPSHOT_CANONICO

    with bloquear_processamento():

        if lote_publicado(snapshot_id):

            logging.info(
                "Snapshot já publicado | "
                "snapshot_id=%s | reprocessamento=ignorado",
                snapshot_id,
            )

            return {
                "status": "already_published",
                "snapshot_id": snapshot_id,
            }

        fontes = obter_fontes_gold(snapshot_id)

        iniciado = iniciar_processamento(snapshot_id)

        if not iniciado:

            if not lote_publicado(snapshot_id):
                raise RuntimeError(
                    "Não foi possível iniciar o lote Gold."
                )

            return {
                "status": "already_published",
                "snapshot_id": snapshot_id,
            }

        try:

            logging.info(
                "Processamento Gold iniciado | "
                "snapshot_id=%s | fontes=%s",
                snapshot_id,
                len(fontes),
            )

            resultado = build_gold(
                dataset_files=fontes,
            )

            if resultado.get("status") != "ok":
                raise RuntimeError(
                    "Construção Gold reprovada: "
                    f"{resultado}"
                )

            gold_run_id = resultado.get("run_id")

            if (
                not isinstance(gold_run_id, str)
                or not gold_run_id.strip()
            ):
                raise RuntimeError(
                    "Construção Gold sem run_id."
                )

            ausentes = produtos_gold_ausentes()

            if ausentes:
                raise RuntimeError(
                    "Publicação BigQuery bloqueada. "
                    f"Artefatos ausentes: {ausentes}"
                )

            registrar_gold_construida(
                snapshot_id,
                gold_run_id,
            )

            logging.info(
                "Gold construída | "
                "snapshot_id=%s | gold_run_id=%s",
                snapshot_id,
                gold_run_id,
            )

            resultados_bigquery = publish_all_gold()

            jobs = validar_publicacao_bigquery(
                resultados_bigquery,
            )

            registrar_publicacao(
                snapshot_id,
                jobs,
            )

        except Exception as exc:

            logging.exception(
                "Falha no processamento Gold | "
                "snapshot_id=%s",
                snapshot_id,
            )

            try:
                # Não alterar um estado published caso
                # a confirmação do PostgreSQL seja ambígua.
                if not lote_publicado(snapshot_id):
                    registrar_falha(
                        snapshot_id,
                        str(exc),
                    )

            except Exception:
                logging.exception(
                    "Não foi possível registrar "
                    "a falha no PostgreSQL | snapshot_id=%s",
                    snapshot_id,
                )

            raise

        logging.info(
            "Lote Gold publicado | "
            "snapshot_id=%s | gold_run_id=%s | jobs=%s",
            snapshot_id,
            gold_run_id,
            jobs,
        )

        return {
            "status": "published",
            "snapshot_id": snapshot_id,
            "gold_run_id": gold_run_id,
            "bigquery_jobs": jobs,
        }


def processar_mensagem_gold(
    consumer: Consumer,
    message,
) -> dict:

    payload = message.value()

    if not isinstance(payload, bytes) or not payload:
        raise ErroEventoGold(
            "Payload Kafka ausente ou inválido."
        )

    event = json.loads(
        payload.decode("utf-8")
    )

    if not isinstance(event, dict):
        raise ErroEventoGold(
            "Payload Kafka precisa ser um objeto JSON."
        )

    event_type = event.get("event_type")
    event_id = event.get("event_id")

    if event_type == "silver.dataset.published":

        dataset = event.get("dataset")

        if (
            not isinstance(event_id, str)
            or not event_id.strip()
            or not isinstance(dataset, str)
            or dataset not in DATASETS
        ):
            raise ErroEventoGold(
                "Evento individual Silver inválido."
            )

        logging.info(
            "Dataset Silver recebido | "
            "event_id=%s | dataset=%s | "
            "aguardando evento de lote",
            event_id,
            dataset,
        )

        confirmar_mensagem(
            consumer,
            message,
        )

        return {
            "status": "ignored_individual",
            "event_id": event_id,
        }

    if event_type != "silver.batch.published":
        raise ErroEventoGold(
            f"Tipo de evento não suportado: {event_type}"
        )

    resultado = processar_lote_gold(event)

    if event.get("snapshot_id") in SNAPSHOTS_EQUIVALENTES:
        # Nenhum historico recebe estado published. A confirmacao do
        # evento depende do sucesso do canonico e da auditoria local.
        registrar_equivalencia(event, message, resultado)

    # O commit fica fora do tratamento de falhas
    # da construção/publicação.
    # Uma falha aqui não transforma published em failed.
    try:

        confirmar_mensagem(
            consumer,
            message,
        )

    except Exception:

        logging.exception(
            "Falha no commit após processamento Gold | "
            "snapshot_id=%s | status=%s",
            resultado.get("snapshot_id"),
            resultado.get("status"),
        )

        raise

    return resultado


def consume_gold_events() -> int:

    topic = os.getenv(
        "GOLD_KAFKA_TOPIC",
        "silver.published",
    )

    consumer = None

    try:

        inicializar_banco()

        consumer = create_consumer()

        consumer.subscribe([topic])

        logging.info(
            "Consumidor Gold iniciado | topic=%s",
            topic,
        )

        while RUNNING:

            message = consumer.poll(1.0)

            if message is None:
                continue

            if message.error():

                logging.error(
                    "Erro Kafka: %s",
                    message.error(),
                )

                if message.error().fatal():
                    raise RuntimeError(
                        str(message.error())
                    )

                continue

            processar_mensagem_gold(
                consumer,
                message,
            )

        return 0

    except KeyboardInterrupt:

        logging.info(
            "Encerramento solicitado pelo usuário."
        )

        return 0

    except Exception:

        logging.exception(
            "Consumidor Gold interrompido. "
            "Nenhum novo commit será realizado."
        )

        return 1

    finally:

        if consumer is not None:
            consumer.close()

        logging.info(
            "Consumidor Gold encerrado."
        )


if __name__ == "__main__":

    signal.signal(
        signal.SIGTERM,
        stop_consumer,
    )

    signal.signal(
        signal.SIGINT,
        stop_consumer,
    )

    sys.exit(
        consume_gold_events()
    )