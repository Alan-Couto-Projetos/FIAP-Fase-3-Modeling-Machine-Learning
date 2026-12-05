
import json
import os

from datetime import datetime, timezone
from uuid import uuid4

from confluent_kafka import Producer


TOPICO_DLQ = os.getenv(
    "KAFKA_INDICATORS_DLQ_TOPIC",
    "indicators.dlq"
)

BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "localhost:9092"
)


def enviar_para_quarentena(
    mensagem_original: str,
    erro: str,
    topic_origem: str,
    partition: int,
    offset: int,
    event_id: str | None = None,
):
    producer = Producer({
        "bootstrap.servers": BOOTSTRAP_SERVERS,
        "enable.idempotence": True,
        "acks": "all",
        "delivery.timeout.ms": 30000,
    })

    evento_dlq = {
        "quarantine_id": str(uuid4()),
        "event_id": event_id,
        "event_type": "indicator.quarantined",
        "original_topic": topic_origem,
        "original_partition": partition,
        "original_offset": offset,
        "original_payload": mensagem_original,
        "error": erro,
        "quarantined_at": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    entregas = []
    erros = []

    def callback(err, msg):
        if err is not None:
            erros.append(str(err))
        else:
            entregas.append({
                "topic": msg.topic(),
                "partition": msg.partition(),
                "offset": msg.offset(),
            })

    producer.produce(
        topic=TOPICO_DLQ,
        key=str(event_id or uuid4()),
        value=json.dumps(
            evento_dlq,
            ensure_ascii=False
        ).encode("utf-8"),
        callback=callback,
    )

    pendentes = producer.flush(timeout=35)

    if pendentes or erros or len(entregas) != 1:
        raise RuntimeError(
            "Falha na publicacao DLQ. "
            f"Pendentes={pendentes}; "
            f"erros={erros}; "
            f"confirmacoes={len(entregas)}"
        )

    entrega = entregas[0]

    print(
        "Quarentena confirmada | "
        f"topic={entrega['topic']} | "
        f"partition={entrega['partition']} | "
        f"offset={entrega['offset']}",
        flush=True,
    )
