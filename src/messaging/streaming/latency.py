
from datetime import datetime, timezone


def calcular_latencia(produced_at: str):
    produzido = datetime.fromisoformat(
        produced_at.replace("Z", "+00:00")
    )

    if produzido.tzinfo is None:
        raise ValueError(
            "produced_at precisa conter fuso horário."
        )

    recebido = datetime.now(timezone.utc)

    latency_ms = (
        recebido - produzido
    ).total_seconds() * 1000

    
    if latency_ms < 0:
        raise ValueError(
            "produced_at posterior ao horario de ingestao"
        )

    return recebido, latency_ms


def obter_metricas_latencia(conn):
    return conn.execute("""
        SELECT
            COUNT(*) AS total_eventos,
            ROUND(AVG(latency_ms), 2) AS latencia_media_ms,
            ROUND(
                QUANTILE_CONT(latency_ms, 0.50), 2
            ) AS latencia_p50_ms,
            ROUND(
                QUANTILE_CONT(latency_ms, 0.95), 2
            ) AS latencia_p95_ms,
            ROUND(MAX(latency_ms), 2) AS latencia_maxima_ms
        FROM indicator_events
    """).fetchone()
