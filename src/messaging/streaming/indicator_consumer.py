
import json
import math
import os
import signal

from datetime import datetime

from confluent_kafka import Consumer, KafkaException

from src.messaging.streaming.deduplication import (
    inicializar_banco,
    persistir_evento,
)

from src.messaging.streaming.latency import (
    calcular_latencia,
)

from src.messaging.streaming.quarantine import (
    enviar_para_quarentena,
)


BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "localhost:9092"
)

TOPICO = os.getenv(
    "KAFKA_INDICATORS_TOPIC",
    "indicators.events"
)

GROUP_ID = os.getenv(
    "KAFKA_INDICATORS_GROUP",
    "indicator-gold-consumer"
)

RUNNING = True


def solicitar_encerramento(signum, frame):
    global RUNNING

    RUNNING = False

    print(
        f"Encerramento solicitado | sinal={signum}",
        flush=True,
    )

def validar_evento(evento: dict):
    obrigatorios = [
        "event_id",
        "event_type",
        "source_type",
        "indicator_name",
        "indicator_value",
        "year",
        "geography_level",
        "geography_id",
        "produced_at",
    ]

    for campo in obrigatorios:
        if campo not in evento or evento[campo] is None:
            raise ValueError(
                f"Campo obrigatório ausente: {campo}"
            )
    
    
    if (
        not isinstance(evento["event_id"], str)
        or not evento["event_id"].strip()
    ):
        raise ValueError("event_id invalido")

    if isinstance(evento["indicator_value"], bool):
        raise ValueError("indicator_value invalido")

    if (
        isinstance(evento["year"], bool)
        or not isinstance(evento["year"], int)
    ):
        raise ValueError("year precisa ser inteiro")

    if evento["event_type"] != "indicator.updated":
        raise ValueError("event_type inválido")

    if evento["source_type"] not in {
        "official",
        "simulated",
    }:
        raise ValueError("source_type inválido")

    if evento["indicator_name"] != "percentual_alfabetizados":
        raise ValueError("Indicador não suportado")

    if evento["geography_level"] not in {
        "municipio",
        "uf",
        "brasil",
    }:
        raise ValueError("geography_level inválido")

    valor = float(evento["indicator_value"])

    if not math.isfinite(valor):
        raise ValueError("indicator_value não é finito")

    if not 0 <= valor <= 100:
        raise ValueError(
            "percentual_alfabetizados deve estar entre 0 e 100"
        )

    int(evento["year"])

    produzido = datetime.fromisoformat(
        evento["produced_at"].replace("Z", "+00:00")
    )

    if produzido.tzinfo is None:
        raise ValueError(
            "produced_at precisa conter fuso horário"
        )

    if not str(evento["geography_id"]).strip():
        raise ValueError("geography_id vazio")


def confirmar_offset(consumer, mensagem):

    resultado = consumer.commit(
        message=mensagem,
        asynchronous=False,
    )

    if not resultado:
        raise RuntimeError(
            "Commit sem confirmacao"
        )

    for particao in resultado:
        if particao.error is not None:
            raise KafkaException(particao.error)

    if not any(
        particao.topic == mensagem.topic()
        and particao.partition == mensagem.partition()
        and particao.offset == mensagem.offset() + 1
        for particao in resultado
    ):
        raise RuntimeError(
            "Offset esperado nao confirmado"
        )

    print(
        "Offset streaming confirmado | "
        f"topic={mensagem.topic()} | "
        f"partition={mensagem.partition()} | "
        f"offset={mensagem.offset()}",
        flush=True,
    )



def processar_mensagem(consumer, mensagem):

    conteudo = mensagem.value()
    raw = ""
    evento = None

    try:
        if conteudo is None:
            raise ValueError("Mensagem sem conteudo")

        raw = conteudo.decode("utf-8")

        evento = json.loads(raw)

        if not isinstance(evento, dict):
            raise ValueError(
                "O evento precisa ser um objeto JSON"
            )

        validar_evento(evento)

        ingested_at, latency_ms = calcular_latencia(
            evento["produced_at"]
        )

    except (
        ValueError,
        TypeError,
        OverflowError,
        AttributeError,
    ) as exc:

        if conteudo is not None and not raw:
            raw = conteudo.decode(
                "utf-8",
                errors="replace",
            )

        event_id = (
            evento.get("event_id")
            if isinstance(evento, dict)
            else None
        )

        enviar_para_quarentena(
            mensagem_original=raw,
            erro=str(exc),
            topic_origem=mensagem.topic(),
            partition=mensagem.partition(),
            offset=mensagem.offset(),
            event_id=event_id,
        )

        confirmar_offset(consumer, mensagem)

        print(
            f"Evento enviado para DLQ: {exc}",
            flush=True,
        )

        return

    # Falhas operacionais devem interromper o consumo.
    # Nao devem ser classificadas como eventos invalidos.

    inserido = persistir_evento(
        evento=evento,
        ingested_at=ingested_at,
        latency_ms=latency_ms,
    )

    confirmar_offset(consumer, mensagem)

    if inserido:
        print(
            f"Evento persistido: {evento['event_id']} "
            f"| origem={evento['source_type']} "
            f"| latencia={latency_ms:.2f} ms",
            flush=True,
        )
    else:
        print(
            "Evento duplicado ignorado: "
            f"{evento['event_id']}",
            flush=True,
        )




def consumir_indicadores():

    global RUNNING

    RUNNING = True

    signal.signal(
        signal.SIGTERM,
        solicitar_encerramento,
    )

    signal.signal(
        signal.SIGINT,
        solicitar_encerramento,
    )

    inicializar_banco()

    consumer = Consumer({
        "bootstrap.servers": BOOTSTRAP_SERVERS,
        "group.id": GROUP_ID,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
        "enable.auto.offset.store": False,
        "allow.auto.create.topics": False,
        "session.timeout.ms": 120000,
        "heartbeat.interval.ms": 10000,
        "max.poll.interval.ms": 1800000,
    })

    try:
        consumer.subscribe([TOPICO])

        print(
            f"Consumindo eventos em {TOPICO}",
            flush=True,
        )

        while RUNNING:

            mensagem = consumer.poll(1.0)

            if mensagem is None:
                continue

            if mensagem.error():
                raise KafkaException(
                    mensagem.error()
                )

            try:
                processar_mensagem(
                    consumer,
                    mensagem,
                )

            except Exception as exc:

                print(
                    "Falha operacional streaming | "
                    f"offset={mensagem.offset()} | "
                    f"erro={exc}",
                    flush=True,
                )

                # Interrompe o consumidor sem avançar
                # para mensagens posteriores.
                raise

    finally:
        consumer.close()

        print(
            "Consumidor streaming encerrado.",
            flush=True,
        )


if __name__ == "__main__":
    consumir_indicadores()
