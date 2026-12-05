import hashlib
import json
import os
import signal
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from confluent_kafka import Consumer, Producer
from confluent_kafka import KafkaException

from src.messaging.silver_snapshot import criar_snapshot

from src.silver.dictionary import TABLE_MAPPING

from src.silver.common import (
    BRONZE_ROOT,
    DATASETS,
    SILVER_ROOT,
    REPORTS_ROOT,
    sha256_file,
    find_dataset_files
)
from src.silver.transform_bronze_to_silver import transform_dataset
from src.silver.validate_silver import validate_dataset

from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logger.src.messaging.silver_consumer", pasta="src_logger/messaging_logger")


RAIZ_PROJETO = Path(__file__).resolve().parents[2]


AUDIT_PATH = RAIZ_PROJETO / "reports" / "silver_events.jsonl"


TOPICO_ORIGEM = os.getenv(
    "KAFKA_INGESTION_TOPIC",
    "ingestion.completed",
)

TOPICO_DLQ = os.getenv("KAFKA_DLQ_TOPIC", "silver.dlq")

TOPICO_PUBLICADO = os.getenv(
    "KAFKA_SILVER_PUBLISHED_TOPIC",
    "silver.published",
)

MAX_TENTATIVAS = int(os.getenv("SILVER_MAX_ATTEMPTS", "3"))
BACKOFF_SEGUNDOS = float(
    os.getenv("SILVER_RETRY_BACKOFF_SECONDS", "2")
)

# O limiar só é aplicado quando a validação fornece essa métrica.
# Ajuste conforme a regra de qualidade definida para o projeto.
LIMIAR_MATCH_JOIN = float(
    os.getenv("SILVER_MIN_JOIN_MATCH_RATE", "0.95")
)

TIPO_EVENTO_INGESTAO = "bronze.file.ingested"


class ErroQualidadeBloqueante(RuntimeError):
    """Impede a confirmação do evento e a publicação de dados inválidos."""


class ErroEventoPermanente(RuntimeError):
    """Evento inválido que não deve ser repetido indefinidamente."""


class ErroProcessamento(RuntimeError):
    """Falha de processamento que pode ser transitória."""


def registrar_evento(
    event_id: str,
    status: str,    
    detalhes: dict[str, Any],
) -> None:
    """Acrescenta auditoria persistente sem sobrescrever execuções anteriores."""
    AUDIT_PATH.parent.mkdir(
    parents=True,
    exist_ok=True
    )
    registro = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "event_id": event_id,
        "status": status,
        **detalhes,
    }

    with AUDIT_PATH.open("a", encoding="utf-8") as arquivo:
        arquivo.write(
            json.dumps(registro, ensure_ascii=False, default=str) + "\n"
        )


def calcular_event_id(evento: dict, caminho: Path) -> str:
    """
    Prefere um ID fornecido pelo produtor.
    Sem ID, usa caminho e conteúdo do arquivo como identidade do evento.
    """
    event_id = evento.get("event_id")

    if event_id:
        return str(event_id)

    digest = hashlib.sha256()

    digest.update(str(caminho).encode("utf-8"))

    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            digest.update(bloco)

    return digest.hexdigest()


def validar_resultado(resultado: dict, etapa: str) -> None:
    """Valida os contratos atuais de transformação e validação."""

    if not isinstance(resultado, dict):
        raise ErroQualidadeBloqueante(
            f"{etapa}: retorno não é um dicionário."
        )

    status = str(resultado.get("status", "")).strip().lower()

    if status != "ok":
        raise ErroQualidadeBloqueante(
            f"{etapa}: status bloqueante: {resultado}"
        )

    # Aceita os nomes usados pelo transformador e pelo validador.
    violacoes = resultado.get("blocking_violations")

    if violacoes is None:
        for campo in (
            "problemas_schema_e_validacao",
            "problemas",
        ):
            if campo in resultado:
                violacoes = resultado[campo]
                break

    if violacoes is None:
        if status == "ok":
            violacoes = []
        else:
            raise ErroQualidadeBloqueante(
                f"{etapa}: resultado sem status válido "
                "ou informações de violações."
            )

    if violacoes:
        raise ErroQualidadeBloqueante(
            f"{etapa}: existem violações bloqueantes: {violacoes}"
        )

    taxas = resultado.get("join_match_rates", {})

    if not isinstance(taxas, dict):
        raise ErroQualidadeBloqueante(
            f"{etapa}: join_match_rates deve ser um dicionário."
        )

    for nome_join, taxa in taxas.items():
        try:
            taxa = float(taxa)
        except (TypeError, ValueError) as exc:
            raise ErroQualidadeBloqueante(
                f"Taxa de join inválida: {nome_join}={taxa}"
            ) from exc

        if not 0 <= taxa <= 1:
            raise ErroQualidadeBloqueante(
                f"Taxa de join fora do intervalo [0, 1]: "
                f"{nome_join}={taxa}"
            )

        if taxa < LIMIAR_MATCH_JOIN:
            raise ErroQualidadeBloqueante(
                f"Join {nome_join}: taxa {taxa:.2%} inferior ao "
                f"mínimo de {LIMIAR_MATCH_JOIN:.2%}."
            )



def confirmar_mensagem(
    consumer: Consumer,
    mensagem,
) -> None:
    """
    Confirma o offset de forma síncrona e verifica
    possíveis erros retornados pelo Kafka.
    """

    offsets = consumer.commit(
        message=mensagem,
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
        "Offset confirmado | topic=%s | "
        "partition=%s | offset=%s",
        mensagem.topic(),
        mensagem.partition(),
        mensagem.offset(),
    )



def enviar_dlq(
    producer: Producer,
    evento_original: dict | None,
    mensagem,
    event_id: str,
    erro: str,
    tentativas: int,
) -> None:
    """Publica a mensagem problemática em uma fila de erros."""
    payload = {
        "event_id": event_id,
        "event_type": "silver.processing.failed",
        "failed_at_utc": datetime.now(timezone.utc).isoformat(),
        "attempts": tentativas,
        "error": erro,
        "original_event": evento_original,
        "original_payload": (
            (mensagem.value() or b"").decode("utf-8", errors="replace")
            if mensagem is not None
            else None
        ),
        "source_topic": mensagem.topic() if mensagem else None,
        "source_partition": mensagem.partition() if mensagem else None,
        "source_offset": mensagem.offset() if mensagem else None,
    }

    delivery_errors = []
    entregas = []

    def callback(err, msg):
        if err is not None:
            delivery_errors.append(str(err))
            logging.error("Falha ao entregar evento na DLQ: %s", err)

        else:
            entregas.append(True)

    producer.produce(
        TOPICO_DLQ,
        key=event_id.encode("utf-8"),
        value=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        callback=callback,
    )
    
    pendentes = producer.flush(timeout=30)

    if pendentes:
        raise RuntimeError(
            f"{pendentes} mensagens pendentes na DLQ."
        )

    if delivery_errors:
        raise RuntimeError(
            f"Não foi possível confirmar a entrega na DLQ: {delivery_errors}"
        )

    if not entregas:
        raise RuntimeError("Kafka não confirmou a entrega na DLQ.")



def processar_evento(evento: dict) -> tuple[str, dict]:
    """Valida o evento e executa transformação e validação da Silver."""

    if not isinstance(evento, dict):
        raise ErroEventoPermanente("O evento precisa ser um objeto JSON.")

    if evento.get("event_type") != TIPO_EVENTO_INGESTAO:
        raise ErroEventoPermanente(
            f"Tipo de evento não suportado: {evento.get('event_type')}"
        )

    file_path = evento.get("file_path")

    if not isinstance(file_path, str) or not file_path.strip():
        raise ErroEventoPermanente("Campo file_path ausente ou inválido.")

    caminho = Path(file_path).resolve()
    raiz_bronze = BRONZE_ROOT.resolve()

    try:
        caminho.relative_to(raiz_bronze)
    except ValueError as exc:
        raise ErroEventoPermanente(
            f"Arquivo fora da Bronze: {caminho}"
        ) from exc

    if not caminho.is_file():
        raise ErroEventoPermanente(
            f"Arquivo Bronze não encontrado: {caminho}"
        )

    dataset = caminho.parent.parent.name

    if dataset not in DATASETS:
        raise ErroEventoPermanente(
            f"Dataset não configurado na Silver: {dataset}"
        )

    if evento.get("dataset") != dataset:
        raise ErroEventoPermanente("Dataset divergente do caminho Bronze.")

    vigente = find_dataset_files().get(dataset)
    if vigente is None:
        raise ErroProcessamento("Fonte vigente indisponível.")
    if Path(vigente).resolve() != caminho:
        raise ErroEventoPermanente("Evento Bronze histórico: fonte substituída.")

    event_id = calcular_event_id(evento, caminho)

    logging.info(
        "Processando Silver: event_id=%s dataset=%s arquivo=%s",
        event_id,
        dataset,
        caminho,
    )
    
    atualizada, motivo = verificar_atualidade_silver(dataset, caminho)
    if atualizada:
        report_path = REPORTS_ROOT / f"{dataset}_silver_report.json"
        with report_path.open("r", encoding="utf-8") as arquivo:
            resultado = json.load(arquivo)
        logging.info("Silver reutilizada | dataset=%s | motivo=%s", dataset, motivo)
    else:
        logging.info("Silver sera reconstruida | dataset=%s | motivo=%s", dataset, motivo)
        resultado = transform_dataset(dataset, caminho)

    validar_resultado(
        resultado,
        "Transformação Silver",
    )

    # O validador deve receber o arquivo gerado nesta execução.
    # Não se aceita validação de um arquivo antigo do mesmo dataset.
    caminho_saida = (
        resultado.get("output_path")
        or resultado.get("arquivo_destino")
    )

    if not caminho_saida:
        logging.error("transform_dataset não retornou output_path "
                    "nem arquivo_destino."
        )
        raise ErroQualidadeBloqueante(  
            "transform_dataset não retornou output_path "
            "nem arquivo_destino."
        )


    saida = Path(caminho_saida).resolve()

    if not saida.is_file():
        raise ErroQualidadeBloqueante(
            f"Arquivo de saída Silver não encontrado: {saida}"
        )

    validacao = validate_dataset(dataset, saida)
    validar_resultado(validacao, "Validação Silver")

    return event_id, {
        "dataset": dataset,
        "input_path": str(caminho),
        "output_path": str(saida),
        "transform_status": resultado.get("status"),
        "validation_status": validacao.get("status"),
        "input_rows": resultado.get(
        "input_rows", resultado.get("linhas_origem")
        ),
        "output_rows": resultado.get(
        "output_rows", resultado.get("linhas_destino")
        ),
    }


def publicar_evento_silver(
    producer: Producer,
    event_id: str,
    detalhes: dict[str, Any],
) -> None:
    """Publica o evento somente após a Silver ser validada."""

    evento = {
        "event_id": event_id,
        "event_type": "silver.dataset.published",
        "dataset": detalhes["dataset"],
        "output_path": detalhes["output_path"],
        "published_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    erros_entrega = []

    def callback(err, msg):
        if err is not None:
            erros_entrega.append(str(err))

    producer.produce(
        TOPICO_PUBLICADO,
        key=event_id.encode("utf-8"),
        value=json.dumps(
            evento,
            ensure_ascii=False,
        ).encode("utf-8"),
        callback=callback,
    )
    
    pendentes = producer.flush(timeout=30)

    if pendentes:
        raise RuntimeError(
            f"{pendentes} eventos Silver pendentes."
        )

    if erros_entrega:
        raise RuntimeError(
            f"Falha ao publicar evento Silver: {erros_entrega}"
        )



def publicar_evento_lote_silver(
    producer: Producer,
    datasets: list[str],
) -> dict[str, Any]:
    """
    Cria um snapshot versionado da Silver e publica
    o evento de lote após confirmação do Kafka.
    """

    esperados = set(DATASETS)
    recebidos = set(datasets)

    if (
        recebidos != esperados
        or len(datasets) != len(esperados)
    ):
        raise ErroQualidadeBloqueante(
            "Conjunto de datasets Silver inválido. "
            f"Ausentes={sorted(esperados - recebidos)}; "
            f"Desconhecidos={sorted(recebidos - esperados)}"
        )

    manifesto = criar_snapshot()

    snapshot_id = manifesto["snapshot_id"]

    evento = {
        "schema_version": 2,
        "event_type": "silver.batch.published",
        "event_id": snapshot_id,
        "snapshot_id": snapshot_id,
        "datasets": manifesto["datasets"],
        "dataset_hashes": manifesto["dataset_hashes"],
        "total_datasets": manifesto["total_datasets"],
        "total_bytes": manifesto["total_bytes"],
        "published_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    erros_entrega = []
    entregas = []

    def callback(err, msg):
        if err is not None:
            erros_entrega.append(str(err))
            return

        entregas.append({
            "topic": msg.topic(),
            "partition": msg.partition(),
            "offset": msg.offset(),
        })

    producer.produce(
        topic=TOPICO_PUBLICADO,
        key=snapshot_id.encode("utf-8"),
        value=json.dumps(
            evento,
            ensure_ascii=False,
        ).encode("utf-8"),
        callback=callback,
    )

    pendentes = producer.flush(timeout=30)

    if pendentes:
        raise RuntimeError(
            f"Existem {pendentes} mensagens Kafka pendentes."
        )

    if erros_entrega:
        raise RuntimeError(
            f"Falha na publicação do snapshot: {erros_entrega}"
        )

    if not entregas:
        raise RuntimeError(
            "Kafka não confirmou a entrega do snapshot."
        )

    registrar_evento(
        snapshot_id,
        "snapshot_published",
        {
            "snapshot_id": snapshot_id,
            "total_datasets": manifesto["total_datasets"],
            "total_bytes": manifesto["total_bytes"],
            **entregas[0],
        },
    )

    logging.info(
        "Snapshot Silver publicado | "
        "snapshot_id=%s | datasets=%s | "
        "bytes=%s | partition=%s | offset=%s",
        snapshot_id,
        manifesto["total_datasets"],
        manifesto["total_bytes"],
        entregas[0]["partition"],
        entregas[0]["offset"],
    )

    return evento


def reprocessar_dependentes_dicionario() -> None:

    sources = find_dataset_files()

    for dataset in TABLE_MAPPING:

        source_path = sources.get(dataset)

        if source_path is None:
            raise ErroQualidadeBloqueante(
                f"Fonte Bronze ausente: {dataset}"
            )

        atualizada, motivo = verificar_atualidade_silver(dataset, source_path)
        if atualizada:
            logging.info("Dependente reutilizado | dataset=%s | motivo=%s", dataset, motivo)
            continue
        logging.info("Dependente sera reconstruido | dataset=%s | motivo=%s", dataset, motivo)

        resultado = transform_dataset(
            dataset,
            source_path,
        )

        validar_resultado(
            resultado,
            f"Reprocessamento do dicionário: {dataset}",
        )
        
        
def validar_lote_silver() -> list[str]:

    datasets_validados = []

    for dataset in DATASETS:

        destino = (
            SILVER_ROOT
            / dataset
            / f"{dataset}.csv"
        )

        if not destino.is_file():
            raise ErroQualidadeBloqueante(
                f"Dataset Silver ausente: {dataset}"
            )

        validacao = validate_dataset(
            dataset,
            path=destino,
        )

        validar_resultado(
            validacao,
            f"Validação do lote: {dataset}",
        )

        datasets_validados.append(dataset)

    logging.info(
        "Lote Silver aprovado: %s datasets.",
        len(datasets_validados),
    )

    return datasets_validados



def processar_mensagem_silver(
    consumer: Consumer,
    producer: Producer,
    mensagem,
) -> None:
    """
    Separa processamento dos dados, publicação Kafka
    e confirmação do offset.
    """

    evento = None
    payload = mensagem.value()

    payload_bytes = (
        payload
        if isinstance(payload, bytes)
        else b""
    )

    event_id = hashlib.sha256(
        payload_bytes
    ).hexdigest()

    # =============================================
    # ETAPA 1 - Validar o evento recebido
    # =============================================

    try:
        if not payload_bytes:
            raise ErroEventoPermanente(
                "Payload Kafka vazio ou inválido."
            )

        evento = json.loads(
            payload_bytes.decode("utf-8")
        )

        if not isinstance(evento, dict):
            raise ErroEventoPermanente(
                "O payload JSON precisa ser um objeto."
            )

        event_id = str(
            evento.get("event_id") or event_id
        )

    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        ErroEventoPermanente,
    ) as exc:

        registrar_evento(
            event_id,
            "invalid",
            {
                "error": str(exc),
                "topic": mensagem.topic(),
            },
        )

        enviar_dlq(
            producer,
            evento,
            mensagem,
            event_id,
            str(exc),
            0,
        )

        confirmar_mensagem(
            consumer,
            mensagem,
        )

        registrar_evento(
            event_id,
            "dead_lettered",
            {"error": str(exc)},
        )

        return

    # =============================================
    # ETAPA 2 - Transformar e validar os dados
    # =============================================

    sucesso = False
    erro_final = None
    detalhes = None
    datasets_validados = None
    event_id_processado = event_id

    for tentativa in range(
        1, MAX_TENTATIVAS + 1
    ):

        try:
            event_id_processado, detalhes = (
                processar_evento(evento)
            )

            if detalhes["dataset"] == "dicionario":
                reprocessar_dependentes_dicionario()

            datasets_validados = (
                validar_lote_silver()
            )

            registrar_evento(
                event_id_processado,
                "validated",
                {
                    **detalhes,
                    "attempt": tentativa,
                    "topic": mensagem.topic(),
                    "partition": mensagem.partition(),
                    "offset": mensagem.offset(),
                },
            )

            sucesso = True
            break

        except ErroEventoPermanente as exc:

            erro_final = str(exc)

            registrar_evento(
                event_id,
                "invalid",
                {
                    "error": erro_final,
                    "attempt": tentativa,
                },
            )

            break

        except ErroQualidadeBloqueante as exc:

            erro_final = str(exc)

            registrar_evento(
                event_id,
                "blocked",
                {
                    "error": erro_final,
                    "attempt": tentativa,
                },
            )

            break

        except Exception as exc:

            erro_final = str(exc)

            logging.exception(
                "Falha no processamento Silver | "
                "event_id=%s | tentativa=%s/%s",
                event_id,
                tentativa,
                MAX_TENTATIVAS,
            )

            registrar_evento(
                event_id,
                "retry",
                {
                    "error": erro_final,
                    "attempt": tentativa,
                    "max_attempts": MAX_TENTATIVAS,
                },
            )

            if tentativa < MAX_TENTATIVAS:
                time.sleep(
                    BACKOFF_SEGUNDOS * tentativa
                )

    # =============================================
    # ETAPA 3 - Tratar falhas de processamento
    # =============================================

    if not sucesso:

        enviar_dlq(
            producer,
            evento,
            mensagem,
            event_id,
            erro_final or "Falha sem detalhe",
            tentativa,
        )

        confirmar_mensagem(
            consumer,
            mensagem,
        )

        registrar_evento(
            event_id,
            "dead_lettered",
            {
                "error": erro_final,
                "attempts": tentativa,
            },
        )

        return

    # =============================================
    # ETAPA 4 - Publicar os eventos Silver
    # =============================================

    try:

        publicar_evento_silver(
            producer,
            event_id_processado,
            detalhes,
        )

        evento_lote = publicar_evento_lote_silver(
            producer,
            datasets_validados,
        )

    except Exception:

        logging.exception(
            "Falha na publicação Silver | "
            "event_id=%s | "
            "processamento interrompido sem commit",
            event_id_processado,
        )

        # Não encaminhar para DLQ.
        # Não confirmar o offset.
        # Interromper o consumidor.
        raise

    # =============================================
    # ETAPA 5 - Confirmar o offset
    # =============================================

    try:

        confirmar_mensagem(
            consumer,
            mensagem,
        )

    except Exception:

        logging.exception(
            "Falha no commit após publicação | "
            "event_id=%s | snapshot_id=%s",
            event_id_processado,
            evento_lote["snapshot_id"],
        )

        # O snapshot já pode estar publicado.
        # Não repetir a transformação neste fluxo.
        # Não encaminhar para DLQ.
        raise

    registrar_evento(
        event_id_processado,
        "committed",
        {
            "attempt": tentativa,
            "snapshot_id": evento_lote["snapshot_id"],
        },
    )




RUNNING = True

def stop_consumer(*_args):
    global RUNNING
    RUNNING = False

def consumir_eventos_silver() -> None:

    bootstrap_servers = os.getenv(
        "KAFKA_BOOTSTRAP_SERVERS",
        "localhost:9092",
    )

    configuracao = {
        "bootstrap.servers": bootstrap_servers,
        "group.id": "silver-transformer",
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
            "session.timeout.ms": 120000,
            "heartbeat.interval.ms": 10000,
        "enable.auto.offset.store": False,
        "max.poll.interval.ms": int(
            os.getenv(
                "SILVER_MAX_POLL_INTERVAL_MS",
                "1800000",
            )
        ),
    }

    consumer = Consumer(configuracao)

    producer = None

    try:

        producer = Producer({
            "bootstrap.servers": bootstrap_servers,
            "enable.idempotence": True,
            "acks": "all",
        })

        reconciliar_silver_ausente(producer)

        consumer.subscribe([TOPICO_ORIGEM])

        logging.info(
            "Consumidor Silver iniciado."
        )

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
                    raise KafkaException(
                        mensagem.error()
                    )

                continue

            processar_mensagem_silver(
                consumer,
                producer,
                mensagem,
            )

    except KeyboardInterrupt:

        logging.info(
            "Encerrando consumidor Silver."
        )

    except Exception:

        logging.exception(
            "Consumidor Silver interrompido "
            "por falha de processamento ou comunicação."
        )

        raise

    finally:

        try:
            consumer.close()

        finally:

            if producer is not None:

                pendentes = producer.flush(
                    timeout=30
                )

                if pendentes:
                    logging.warning(
                        "Encerramento com %s "
                        "mensagens pendentes.",
                        pendentes,
                    )



def verificar_atualidade_silver(
    dataset: str,
    source_path: Path,
) -> tuple[bool, str]:
    """
    Verifica se a Silver existente possui evidência
    de transformação da versão atual da Bronze.
    """

    source_path = Path(source_path)

    destino = (
        SILVER_ROOT
        / dataset
        / f"{dataset}.csv"
    )

    report_path = (
        REPORTS_ROOT
        / f"{dataset}_silver_report.json"
    )

    if not source_path.is_file():
        raise FileNotFoundError(
            f"Fonte Bronze ausente: {source_path}"
        )

    if not destino.is_file():
        return False, "silver_ausente"

    if destino.stat().st_size == 0:
        return False, "silver_vazia"

    if not report_path.is_file():
        return False, "relatorio_ausente"

    try:
        with report_path.open(
            "r",
            encoding="utf-8",
        ) as arquivo:

            relatorio = json.load(arquivo)

    except (OSError, ValueError):
        return False, "relatorio_invalido"

    if not isinstance(relatorio, dict):
        return False, "relatorio_invalido"

    if relatorio.get("status") != "ok":
        return False, "transformacao_reprovada"

    if relatorio.get("publicado") is not True:
        return False, "publicacao_nao_confirmada"

    hash_registrado = relatorio.get(
        "sha256_origem"
    )

    if not hash_registrado:
        return False, "hash_origem_ausente"

    hash_atual = sha256_file(source_path)

    if hash_atual != hash_registrado:
        return False, "bronze_atualizada"

    
    if relatorio.get("versao_exportacao") != 2:
        return False, "exportacao_desatualizada"

    hash_destino = relatorio.get("sha256_destino")

    if not hash_destino:
        return False, "hash_destino_ausente"

    if sha256_file(destino) != hash_destino:
        return False, "silver_alterada"

    if dataset in TABLE_MAPPING:

        dicionario_path = (
            SILVER_ROOT
            / "dicionario"
            / "dicionario.csv"
        )

        if not dicionario_path.is_file():
            return False, "dicionario_ausente"

        relatorio_dicionario = relatorio.get(
            "dicionario", {}
        )

        if not isinstance(relatorio_dicionario, dict):
            return False, "relatorio_dicionario_invalido"

        dictionary_validation = relatorio_dicionario.get(
            "dictionary", {}
        )

        if not isinstance(dictionary_validation, dict):
            return False, "validacao_dicionario_invalida"

        hash_dicionario = dictionary_validation.get(
            "sha256"
        )

        if not hash_dicionario:
            return False, "hash_dicionario_ausente"

        hash_dicionario_atual = sha256_file(
            dicionario_path
        )

        if hash_dicionario != hash_dicionario_atual:
            return False, "dicionario_atualizado"
    
    validacao = validate_dataset(dataset, path=destino)

    try:
        validar_resultado(
            validacao,
            f"Verificação Silver: {dataset}",
        )

    except ErroQualidadeBloqueante:
        return False, "silver_invalida"

    return True, "origem_correspondente"




def reconciliar_silver_ausente(
    producer: Producer,
) -> None:
    """
    Reconcilia a Silver com as fontes Bronze atuais,
    respeitando a dependência do dicionário oficial.
    """

    sources = find_dataset_files()

    fontes_ausentes = [
        dataset
        for dataset in DATASETS
        if dataset not in sources
        or not Path(sources[dataset]).is_file()
    ]

    if fontes_ausentes:
        raise ErroQualidadeBloqueante(
            f"Fontes Bronze ausentes: {fontes_ausentes}"
        )

    ordem_processamento = [
        "dicionario",
        *[
            dataset
            for dataset in DATASETS
            if dataset != "dicionario"
        ],
    ]

    reconstruidos = []
    reutilizados = []

    dicionario_reconstruido = False

    logging.info(
        "Iniciando reconciliacao Silver."
    )

    for dataset in ordem_processamento:

        source_path = Path(sources[dataset])

        atualizado, motivo = (
            verificar_atualidade_silver(
                dataset,
                source_path,
            )
        )

        if (
            dicionario_reconstruido
            and dataset in TABLE_MAPPING
        ):
            atualizado = False
            motivo = "dicionario_reconstruido"

        if atualizado:

            reutilizados.append(dataset)

            logging.info(
                "Silver reutilizada | "
                "dataset=%s | motivo=%s",
                dataset,
                motivo,
            )

            continue

        logging.warning(
            "Reconstruindo Silver | "
            "dataset=%s | motivo=%s",
            dataset,
            motivo,
        )

        resultado = transform_dataset(
            dataset,
            source_path,
        )

        validar_resultado(
            resultado,
            f"Reconciliação Silver: {dataset}",
        )

        atualizado, motivo_validacao = (
            verificar_atualidade_silver(
                dataset,
                source_path,
            )
        )

        if not atualizado:
            raise ErroQualidadeBloqueante(
                f"Silver não reconciliada: {dataset}. "
                f"Motivo: {motivo_validacao}"
            )

        reconstruidos.append(dataset)

        if dataset == "dicionario":
            dicionario_reconstruido = True

    datasets_validados = validar_lote_silver()

    evento = publicar_evento_lote_silver(
        producer,
        datasets_validados,
    )

    logging.info(
        "Reconciliacao Silver concluida | "
        "reconstruidos=%s | "
        "reutilizados=%s | "
        "snapshot_id=%s",
        reconstruidos,
        reutilizados,
        evento["snapshot_id"],
    )


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop_consumer)
    signal.signal(signal.SIGINT, stop_consumer)
    consumir_eventos_silver()
