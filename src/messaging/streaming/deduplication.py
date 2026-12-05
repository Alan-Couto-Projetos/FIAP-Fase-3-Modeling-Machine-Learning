
from pathlib import Path
import os
import duckdb


ROOT = Path(__file__).resolve().parents[3]

STREAMING_DB = Path(
    os.getenv(
        "STREAMING_DB",
        ROOT / "data" / "gold_streaming" / "indicators.duckdb"
    )
).resolve()


def conectar_banco():
    STREAMING_DB.parent.mkdir(parents=True, exist_ok=True)

    return duckdb.connect(str(STREAMING_DB))


def inicializar_banco():
    conn = conectar_banco()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS indicator_events (
                event_id VARCHAR PRIMARY KEY,
                event_type VARCHAR NOT NULL,
                source_type VARCHAR NOT NULL,
                indicator_name VARCHAR NOT NULL,
                indicator_value DOUBLE NOT NULL,
                year INTEGER NOT NULL,
                geography_level VARCHAR NOT NULL,
                geography_id VARCHAR NOT NULL,
                geography_name VARCHAR,
                uf_code VARCHAR,
                produced_at TIMESTAMPTZ NOT NULL,
                ingested_at TIMESTAMPTZ NOT NULL,
                latency_ms DOUBLE NOT NULL,
                payload_json JSON NOT NULL
            )
        """)
        
        conn.execute("""
            CREATE TABLE IF NOT EXISTS gold_indicator_latest (
                source_type VARCHAR NOT NULL,
                indicator_name VARCHAR NOT NULL,
                year INTEGER NOT NULL,
                geography_level VARCHAR NOT NULL,
                geography_id VARCHAR NOT NULL,
                geography_name VARCHAR,
                uf_code VARCHAR,
                indicator_value DOUBLE NOT NULL,
                produced_at TIMESTAMPTZ NOT NULL,
                last_event_id VARCHAR NOT NULL,

                PRIMARY KEY (
                    source_type,
                    indicator_name,
                    year,
                    geography_level,
                    geography_id
                )
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_indicator_events_year
            ON indicator_events(year)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_indicator_events_source
            ON indicator_events(source_type)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_indicator_events_geography
            ON indicator_events(geography_id)
        """)

    finally:
        conn.close()


def persistir_evento(evento: dict, ingested_at, latency_ms: float) -> bool:
    """
    Persiste um evento de forma idempotente.

    Retorna True quando o evento foi inserido.
    Retorna False quando event_id já estava registrado.
    """

    conn = conectar_banco()

    try:
        conn.execute("BEGIN TRANSACTION")

        resultado = conn.execute("""
            INSERT INTO indicator_events (
                event_id,
                event_type,
                source_type,
                indicator_name,
                indicator_value,
                year,
                geography_level,
                geography_id,
                geography_name,
                uf_code,
                produced_at,
                ingested_at,
                latency_ms,
                payload_json
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?
            )
            ON CONFLICT (event_id) DO NOTHING
            RETURNING event_id
        """, [
            evento["event_id"],
            evento["event_type"],
            evento["source_type"],
            evento["indicator_name"],
            float(evento["indicator_value"]),
            int(evento["year"]),
            evento["geography_level"],
            str(evento["geography_id"]),
            evento.get("geography_name"),
            evento.get("uf_code"),
            evento["produced_at"],
            ingested_at,
            float(latency_ms),
            __import__("json").dumps(evento, ensure_ascii=False),
        ]).fetchone()

        if resultado is not None:
            
            conn.execute("""
                INSERT INTO gold_indicator_latest (
                    source_type,
                    indicator_name,
                    year,
                    geography_level,
                    geography_id,
                    geography_name,
                    uf_code,
                    indicator_value,
                    produced_at,
                    last_event_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT (
                    source_type,
                    indicator_name,
                    year,
                    geography_level,
                    geography_id
                )
                DO UPDATE SET
                    geography_name = excluded.geography_name,
                    uf_code = excluded.uf_code,
                    indicator_value = excluded.indicator_value,
                    produced_at = excluded.produced_at,
                    last_event_id = excluded.last_event_id

                WHERE excluded.produced_at >=
                    gold_indicator_latest.produced_at
            """, [
                evento["source_type"],
                evento["indicator_name"],
                int(evento["year"]),
                evento["geography_level"],
                str(evento["geography_id"]),
                evento.get("geography_name"),
                evento.get("uf_code"),
                float(evento["indicator_value"]),
                evento["produced_at"],
                evento["event_id"],
            ])
        
        conn.execute("COMMIT")

        return resultado is not None

    except Exception:
        conn.execute("ROLLBACK")
        raise

    finally:
        conn.close()
