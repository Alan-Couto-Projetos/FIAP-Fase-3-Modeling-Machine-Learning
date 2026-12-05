import json
import os
import signal
from pathlib import Path

from confluent_kafka import Consumer

from src.bronze.metadata import gerar_metadata

from src.quality.validate_structure import validar_todos_csvs

from src.quality.validate_null import validar_todos_nulos

from src.quality.validate_duplicated import validar_duplicatas

from src.quality.validate_relationship import validar_todos_relacionamentos

from src.quality.validate_rules_bussiness import validar_todo_negocio

from src.quality.perfil_coluna import main as gerar_perfil_colunas

from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logger.src.messasing.consumer", pasta="src_logger/messaging_logger")

# Define os caminhos do projeto
RAIZ_PROJETO = Path(__file__).resolve().parents[2]
PASTA_BRONZE = RAIZ_PROJETO / "data" / "bronze"

FONTE = {
    "name": "Base dos Dados",
    "url": (
        "https://basedosdados.org/dataset/"
        "073a39d4-89cf-4068-b1e8-34ed0d9c0b72"
    ),
    "provider": "INEP",
}


FONTE_BIGQUERY = {
    "name": "Google BigQuery",
    "url": (
        "https://basedosdados.org/dataset/"
        "073a39d4-89cf-4068-b1e8-34ed0d9c0b72"
    ),
    "provider": "INEP via Base dos Dados",
}


def obter_configuracao_dataset(
    dataset: str,
) -> tuple[dict, str]:

    if dataset == "dados_alunos":
        return {
            **FONTE_BIGQUERY,
            "table_id": (
                "basedosdados."
                "br_inep_avaliacao_alfabetizacao.alunos"
            ),
        }, "bigquery"

    if dataset == "dicionario":
        return {
            **FONTE_BIGQUERY,
            "table_id": (
                "basedosdados."
                "br_inep_avaliacao_alfabetizacao.dicionario"
            ),
        }, "bigquery"

    return FONTE, "basedosdados_csv"


def gerar_metadados_iniciais() -> None:
    """Gera metadados dos CSVs já existentes na Bronze."""

    if not PASTA_BRONZE.exists():
        logging.warning(
            "Pasta Bronze ainda não existe: %s",
            PASTA_BRONZE,
        )
        return

    arquivos = sorted(PASTA_BRONZE.rglob("*.csv"))

    logging.info(
        "Iniciando geração de metadados. CSVs encontrados: %s",
        len(arquivos),
    )

    for arquivo in arquivos:
        if not RUNNING:
            return
        try:
            dataset = arquivo.parent.parent.name

            fonte, modo = obter_configuracao_dataset(dataset)

            metadata_path = gerar_metadata(
                caminho_arquivo=arquivo,
                fonte=fonte,
                modo_ingestao=modo,
            )

            logging.info(
                "Metadata gerado: %s",
                metadata_path,
            )

        except Exception:
            logging.exception(
                "Falha ao gerar metadata para: %s",
                arquivo,
            )


RUNNING = True

def stop_consumer(*_args):
    global RUNNING
    RUNNING = False

def consumir_eventos() -> None:
    # Mantém a governança inicial, com checkpoints de encerramento.
    etapas = (
        ("metadados", gerar_metadados_iniciais),
        ("estrutura", validar_todos_csvs),
        ("nulos", validar_todos_nulos),
        ("duplicidades", validar_duplicatas),
        ("relacionamentos", validar_todos_relacionamentos),
        ("regras de negocio", validar_todo_negocio),
        ("perfil de colunas", gerar_perfil_colunas),
    )
    for nome, executar in etapas:
        if not RUNNING:
            logging.info("Encerramento solicitado antes da etapa: %s", nome)
            return
        logging.info("Governanca inicial | iniciando=%s", nome)
        executar()
        logging.info("Governanca inicial | concluida=%s", nome)

    if not RUNNING:
        logging.info("Encerramento solicitado antes da conexao Kafka.")
        return
    logging.info("Governanca inicial concluida. Iniciando consumidor Kafka.")

    consumer = Consumer(
        {
            "bootstrap.servers": os.getenv(
                "KAFKA_BOOTSTRAP_SERVERS",
                "localhost:9092",
            ),
            "group.id": "metadata-generator",
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
            "session.timeout.ms": 120000,
            "heartbeat.interval.ms": 10000,
            "enable.auto.offset.store": False,
            "max.poll.interval.ms": 1800000,
        }
    )

    try:
        consumer.subscribe(["ingestion.completed"])
        logging.info("Metadata Consumer inscrito em ingestion.completed.")
        while RUNNING:
            mensagem = consumer.poll(1.0)

            if mensagem is None:
                continue

            if mensagem.error():
                logging.error(
                    "Erro Kafka: %s",
                    mensagem.error(),
                )
                if mensagem.error().fatal():
                    raise RuntimeError(str(mensagem.error()))
                continue

            try:
                evento = json.loads(
                    mensagem.value().decode("utf-8")
                )

                if evento.get("event_type") != "bronze.file.ingested":
                    logging.error(
                        "Tipo de evento não suportado: %s",
                        evento.get("event_type"),
                    )
                    raise ValueError("Tipo de evento não suportado.")

                caminho = Path(evento["file_path"]).resolve()

                # Impede processar arquivos fora da camada Bronze.
                caminho.relative_to(PASTA_BRONZE.resolve())

                if not caminho.is_file():
                    raise FileNotFoundError(
                        f"Arquivo não encontrado: {caminho}"
                    )

                dataset = caminho.parent.parent.name
                fonte, modo = obter_configuracao_dataset(dataset)

                metadata_path = gerar_metadata(
                    caminho_arquivo=caminho,
                    fonte=fonte,
                    modo_ingestao=modo,
                )

                logging.info(
                    "Metadata gerado pelo evento Kafka: %s",
                    metadata_path,
                )

                # Confirma a mensagem após o processamento.
                offsets = consumer.commit(
                    message=mensagem,
                    asynchronous=False,
                )
                if not offsets or any(o.error is not None for o in offsets):
                    raise RuntimeError("Commit Metadata não confirmado.")
                logging.info("Offset Metadata confirmado | topic=%s | partition=%s | offset=%s",
                             mensagem.topic(), mensagem.partition(), mensagem.offset())

            except Exception:
                logging.exception(
                    "Falha ao processar evento Kafka. "
                    "A mensagem não será confirmada."
                )
                raise

    except KeyboardInterrupt:
        logging.info("Encerrando consumidor.")

    finally:
        consumer.close()
        logging.info("Metadata Consumer encerrado.")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop_consumer)
    signal.signal(signal.SIGINT, stop_consumer)
    consumir_eventos()
