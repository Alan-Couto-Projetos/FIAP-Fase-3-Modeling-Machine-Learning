import json
import logging
import time
import signal
from pathlib import Path

from src.messaging.producer import publicar_evento
from src.messaging.schemas import criar_evento_ingestao
from src.monitoring.logging_config import configurar_logger
from src.silver.common import DATASETS, find_dataset_files

RAIZ_PROJETO = Path(__file__).resolve().parents[2]

PASTA_BRONZE = RAIZ_PROJETO / "data" / "bronze"
ARQUIVO_ESTADO = RAIZ_PROJETO / "data" / ".arquivos_publicados.json"

logging = configurar_logger(nome="logger.src.ingestion.watch_bronze",
                  pasta="src_logger/ingestion_logger")

RUNNING = True


def stop_watcher(signum, frame):
    global RUNNING
    RUNNING = False

# Guarda os arquivos já enviados ao Kafka.
def carregar_estado() -> dict:
    if ARQUIVO_ESTADO.exists():
        with ARQUIVO_ESTADO.open("r", encoding="utf-8") as arquivo:
            return json.load(arquivo)
    return {}


def salvar_estado(estado: dict) -> None:

    ARQUIVO_ESTADO.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporario = ARQUIVO_ESTADO.with_suffix(".tmp")

    with temporario.open(
        "w",
        encoding="utf-8"
    ) as arquivo:

        json.dump(
            estado,
            arquivo,
            ensure_ascii=False,
            indent=4
        )

    temporario.replace(ARQUIVO_ESTADO)




def verificar_bronze_na_inicializacao() -> None:
    fontes = find_dataset_files()

    ausentes = [
        dataset
        for dataset in DATASETS
        if dataset not in fontes or not fontes[dataset].is_file()
    ]

    if ausentes:
        logging.error(
            "Datasets ausentes na Bronze; é necessário reingerir "
            "a fonte original: %s",
            ausentes,
        )
    else:
        logging.info(
            "Verificação Bronze concluída: todos os datasets estão presentes."
        )

def monitorar_bronze() -> None:
    PASTA_BRONZE.mkdir(parents=True, exist_ok=True)
    verificar_bronze_na_inicializacao()

    estado = {}  # Reenvia fontes vigentes a cada inicialização.
    tamanhos_observados = {}

    logging.info("Monitorando arquivos CSV em %s", PASTA_BRONZE)
    
    while RUNNING:
        for caminho in find_dataset_files().values():

            if not RUNNING:
                break
            try:
                if not caminho.is_file():
                    continue

                caminho = caminho.resolve()
                identificador = str(caminho)
                estatisticas = caminho.stat()

                assinatura = {
                    "size": estatisticas.st_size,
                    "mtime": estatisticas.st_mtime,
                }

                # Aguarda o tamanho e a data de modificação
                # permanecerem iguais em duas verificações.
                if tamanhos_observados.get(identificador) != assinatura:
                    tamanhos_observados[identificador] = assinatura
                    continue

                if estado.get(identificador) == assinatura:
                    continue

                # Estrutura esperada: bronze/dataset/data/arquivo.csv
                dataset = caminho.parent.parent.name

                if dataset not in DATASETS:

                    logging.warning(
                        "Dataset não configurado: %s | arquivo=%s",
                        dataset,
                        caminho
                    )

                    continue

                if caminho.name not in DATASETS[dataset]["filename_patterns"]:

                    logging.warning(
                        "Arquivo não reconhecido para o dataset=%s: %s",
                        dataset,
                        caminho.name
                    )

                    continue
                
                evento = criar_evento_ingestao(
                    dataset=dataset,
                    file_path=str(caminho),
                )

                publicar_evento(evento)

                estado[identificador] = assinatura
                salvar_estado(estado)

                logging.info("Evento publicado para: %s", caminho)

            except Exception:
                logging.exception(
                    "Erro ao monitorar/processar arquivo: %s", caminho
                )
        3
        if RUNNING:
            time.sleep(5)

    logging.info(
        "Bronze Watcher encerrado de forma controlada."
    )


if __name__ == "__main__":
    signal.signal(
        signal.SIGTERM,
        stop_watcher,
    )

    signal.signal(
        signal.SIGINT,
        stop_watcher,
    )

    monitorar_bronze()