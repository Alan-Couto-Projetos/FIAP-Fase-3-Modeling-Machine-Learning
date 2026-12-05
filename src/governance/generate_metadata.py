
from pathlib import Path

from src.bronze.metadata import gerar_metadata
from src.messaging.consumer import obter_configuracao_dataset


RAIZ_PROJETO = Path(__file__).resolve().parents[2]
PASTA_BRONZE = RAIZ_PROJETO / "data" / "bronze"


def main() -> None:

    for caminho_csv in sorted(
        PASTA_BRONZE.rglob("*.csv")
    ):

        dataset = caminho_csv.parent.parent.name

        fonte, modo = obter_configuracao_dataset(
            dataset
        )

        caminho_metadata = gerar_metadata(
            caminho_arquivo=caminho_csv,
            fonte=fonte,
            modo_ingestao=modo,
        )

        print(
            f"Metadata criado: {caminho_metadata}"
        )


if __name__ == "__main__":
    main()
