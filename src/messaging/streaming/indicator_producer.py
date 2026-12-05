
import argparse
import json
import os
import random
import hashlib
from pathlib import Path

import duckdb
from confluent_kafka import Producer

from src.messaging.schemas import criar_evento_indicador


ROOT = Path(__file__).resolve().parents[3]
GOLD_ROOT = Path(
    os.getenv("GOLD_ROOT", ROOT / "data" / "gold")
).resolve()

TOPICO = os.getenv(
    "KAFKA_INDICATORS_TOPIC",
    "indicators.events"
)

BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "localhost:9092"
)


def criar_producer():
    return Producer({
        "bootstrap.servers": BOOTSTRAP_SERVERS,
        "enable.idempotence": True,
        "acks": "all",
        "delivery.timeout.ms": 60000,
    })


def publicar_eventos(eventos: list[dict]):

    producer = criar_producer()

    erros = []
    confirmados = []

    def callback(err, msg):
        if err is not None:
            erros.append(str(err))
        else:
            confirmados.append(
                (msg.partition(), msg.offset())
            )

    for evento in eventos:

        producer.produce(
            topic=TOPICO,
            key=evento["event_id"],
            value=json.dumps(
                evento,
                ensure_ascii=False,
            ).encode("utf-8"),
            callback=callback,
        )

        producer.poll(0)

    pendentes = producer.flush(timeout=65)

    if (
        pendentes
        or erros
        or len(confirmados) != len(eventos)
    ):
        raise RuntimeError(
            "Falha na publicacao | "
            f"pendentes={pendentes} | "
            f"erros={erros} | "
            f"confirmados={len(confirmados)} | "
            f"esperados={len(eventos)}"
        )

    print(
        f"Entregas confirmadas: {len(confirmados)}",
        flush=True,
    )

    return len(confirmados)

def carregar_produto_gold(produto: str):
    pasta = GOLD_ROOT / produto

    arquivos = sorted(pasta.rglob("*.parquet"))

    if not arquivos:
        raise FileNotFoundError(
            f"Nenhum Parquet encontrado em {pasta}"
        )

    conn = duckdb.connect(":memory:")

    try:
        caminhos = [str(p) for p in arquivos]

        if produto == "gold_indicador_municipio":
            sql = """
                SELECT
                    ano,
                    id_municipio AS geography_id,
                    nome_municipio AS geography_name,
                    codigo_uf AS uf_code,
                    percentual_alfabetizados AS indicator_value
                FROM read_parquet(
                    ?, union_by_name=true, hive_partitioning=true
                )
            """
            geography_level = "municipio"

        elif produto == "gold_indicador_uf":
            sql = """
                SELECT
                    ano,
                    codigo_uf AS geography_id,
                    nome_uf AS geography_name,
                    codigo_uf AS uf_code,
                    percentual_alfabetizados AS indicator_value
                FROM read_parquet(
                    ?, union_by_name=true, hive_partitioning=true
                )
            """
            geography_level = "uf"

        elif produto == "gold_indicador_brasil":
            sql = """
                SELECT
                    ano,
                    'BR' AS geography_id,
                    'Brasil' AS geography_name,
                    NULL AS uf_code,
                    percentual_alfabetizados AS indicator_value
                FROM read_parquet(
                    ?, union_by_name=true, hive_partitioning=true
                )
            """
            geography_level = "brasil"

        else:
            raise ValueError(
                f"Produto Gold não suportado: {produto}"
            )

        rows = conn.execute(sql, [caminhos]).fetchall()

        return [
            {
                "year": row[0],
                "geography_id": row[1],
                "geography_name": row[2],
                "uf_code": row[3],
                "indicator_value": row[4],
                "geography_level": geography_level,
            }
            for row in rows
            if row[0] is not None and row[4] is not None
        ]

    finally:
        conn.close()


def carregar_indicadores_oficiais():
    produtos = [
        "gold_indicador_municipio",
        "gold_indicador_uf",
        "gold_indicador_brasil",
    ]

    registros = []

    for produto in produtos:
        registros.extend(carregar_produto_gold(produto))

    return registros


def publicar_indicadores_oficiais():
    registros = carregar_indicadores_oficiais()

    eventos = []

    for registro in registros:
        evento = criar_evento_indicador(
            indicator_name="percentual_alfabetizados",
            indicator_value=registro["indicator_value"],
            year=registro["year"],
            geography_level=registro["geography_level"],
            geography_id=registro["geography_id"],
            geography_name=registro["geography_name"],
            uf_code=registro["uf_code"],
            source_type="official",
        )

        identidade = "|".join([
            "official",
            "percentual_alfabetizados",
            str(registro["year"]),
            registro["geography_level"],
            str(registro["geography_id"]),
            str(registro["indicator_value"]),
        ])

        evento["event_id"] = hashlib.sha256(
            identidade.encode("utf-8")
        ).hexdigest()

        eventos.append(evento)

    quantidade = publicar_eventos(eventos)

    print(
        f"{quantidade} eventos oficiais publicados."
    )


def publicar_indicadores_simulados(limite: int = 20):
    """
    Gera eventos simulados a partir de geografias existentes
    na Gold oficial.

    Os valores são alterados artificialmente e sempre recebem
    source_type='simulated'.
    """

    if limite < 1:
        raise ValueError("limite precisa ser maior que zero")

    registros = carregar_indicadores_oficiais()

    if not registros:
        raise RuntimeError(
            "Não existem indicadores oficiais para usar como referência."
        )

    amostra = random.choices(
        registros,
        k=limite
    )

    eventos = []

    for registro in amostra:
        variacao = random.uniform(-2.0, 2.0)

        valor_simulado = max(
            0.0,
            min(
                100.0,
                float(registro["indicator_value"]) + variacao
            )
        )

        evento = criar_evento_indicador(
            indicator_name="percentual_alfabetizados",
            indicator_value=round(valor_simulado, 4),
            year=registro["year"],
            geography_level=registro["geography_level"],
            geography_id=registro["geography_id"],
            geography_name=registro["geography_name"],
            uf_code=registro["uf_code"],
            source_type="simulated",
        )

        eventos.append(evento)

    quantidade = publicar_eventos(eventos)

    print(
        f"{quantidade} eventos simulados publicados."
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--mode",
        choices=["official", "simulated"],
        required=True,
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=20,
    )

    args = parser.parse_args()

    if args.mode == "official":
        publicar_indicadores_oficiais()

    elif args.mode == "simulated":
        publicar_indicadores_simulados(args.limit)


if __name__ == "__main__":
    main()
