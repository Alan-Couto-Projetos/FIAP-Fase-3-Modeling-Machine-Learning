
import json
import os

from confluent_kafka import Producer

from src.monitoring.logging_config import configurar_logger


logging = configurar_logger(
    nome="logger.src.messaging.producer",
    pasta="src_logger/messaging_logger",
)


def publicar_evento(evento: dict) -> None:

    producer = Producer({
        "bootstrap.servers": os.getenv(
            "KAFKA_BOOTSTRAP_SERVERS",
            "localhost:9092",
        ),
        "enable.idempotence": True,
        "acks": "all",
    })

    erros_entrega = []

    def callback(err, msg):

        if err is not None:
            erros_entrega.append(str(err))
            return

        logging.info(
            "Evento entregue | tópico=%s | "
            "partição=%s | offset=%s",
            msg.topic(),
            msg.partition(),
            msg.offset(),
        )

    producer.produce(
        topic="ingestion.completed",
        key=evento["dataset"],
        value=json.dumps(
            evento,
            ensure_ascii=False,
        ).encode("utf-8"),
        callback=callback,
    )

    pendentes = producer.flush(timeout=30)

    if pendentes:
        raise RuntimeError(
            f"{pendentes} mensagens Kafka pendentes."
        )

    if erros_entrega:
        raise RuntimeError(
            f"Falha na entrega Kafka: {erros_entrega}"
        )
