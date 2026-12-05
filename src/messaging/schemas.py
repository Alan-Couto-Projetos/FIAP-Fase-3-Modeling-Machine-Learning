from datetime import datetime, timezone
from uuid import uuid4


def criar_evento_ingestao(dataset: str, file_path: str) -> dict:
    return {
        "event_id": str(uuid4()),
        "event_type": "bronze.file.ingested",
        "dataset": dataset,
        "file_path": file_path,
        "ingestion_timestamp": datetime.now(timezone.utc).isoformat(),
        "status": "completed",
    }


def criar_evento_indicador(
    indicator_name: str,
    indicator_value: float,
    year: int,
    geography_level: str,
    geography_id: str,
    geography_name: str,
    source_type: str,
    uf_code: str | None = None,
) -> dict:
    """
    Cria um evento de atualização de indicador.

    source_type:
        official   -> indicador originado dos dados oficiais da Gold batch
        simulated  -> indicador produzido para simulação do streaming
    """

    if source_type not in {"official", "simulated"}:
        raise ValueError("source_type deve ser official ou simulated")

    return {
        "event_id": str(uuid4()),
        "event_type": "indicator.updated",
        "source_type": source_type,
        "indicator_name": indicator_name,
        "indicator_value": float(indicator_value),
        "year": int(year),
        "geography_level": geography_level,
        "geography_id": str(geography_id),
        "geography_name": geography_name,
        "uf_code": uf_code,
        "produced_at": datetime.now(timezone.utc).isoformat(),
    }
