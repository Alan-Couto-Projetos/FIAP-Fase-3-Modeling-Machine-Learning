
import csv
import json
from pathlib import Path
from collections import Counter

from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logging.src.quality.perfil_coluna", 
                            pasta="src_logger/quality_logger")

RAIZ = Path(__file__).resolve().parents[2]
BRONZE = RAIZ / "data" / "bronze"
REPORTS = RAIZ / "reports"
SAIDA = REPORTS / "perfil_colunas.json"

NULOS = {"", "null", "none", "nan", "n/a", "na", "nat"}
ENCODINGS = ("utf-8-sig", "cp1252")


def ler_csv(caminho):
    encoding_valido = None

    for encoding in ENCODINGS:
        try:
            with caminho.open(
                "r", encoding=encoding, newline=""
            ) as arquivo:
                amostra = arquivo.read(8192)
            encoding_valido = encoding
            break
        except UnicodeDecodeError:
            continue

    if encoding_valido is None:
        raise UnicodeError("Encoding não reconhecido.")

    try:
        delimitador = csv.Sniffer().sniff(
            amostra, delimiters=",;\t|"
        ).delimiter
    except csv.Error:
        primeira_linha = amostra.splitlines()[0] if amostra else ""
        delimitador = max(
            [",", ";", "\t", "|"],
            key=lambda d: primeira_linha.count(d),
        )

    with caminho.open(
        "r", encoding=encoding_valido, newline=""
    ) as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=delimitador)
        cabecalhos = leitor.fieldnames or []
        contadores = {
            coluna: Counter() for coluna in cabecalhos
        }
        exemplos = {coluna: [] for coluna in cabecalhos}
        total = 0

        for linha in leitor:
            total += 1

            for coluna in cabecalhos:
                valor = (linha.get(coluna) or "").strip()
                contadores[coluna][
                    "nulos" if valor.lower() in NULOS else "preenchidos"
                ] += 1

                if (
                    valor.lower() not in NULOS
                    and len(exemplos[coluna]) < 5
                    and valor not in exemplos[coluna]
                ):
                    exemplos[coluna].append(valor)

        return {
            "arquivo": str(caminho.relative_to(RAIZ)),
            "encoding": encoding_valido,
            "delimitador": repr(delimitador),
            "total_registros": total,
            "colunas": [
                {
                    "nome": coluna,
                    "nulos": contadores[coluna]["nulos"],
                    "preenchidos": contadores[coluna]["preenchidos"],
                    "valores_distintos_amostrados": exemplos[coluna],
                }
                for coluna in cabecalhos
            ],
        }


def main():
    REPORTS.mkdir(parents=True, exist_ok=True)
    resultados = []

    for caminho in sorted(BRONZE.rglob("*.csv")):
        try:
            resultados.append(ler_csv(caminho))
        except Exception as erro:
            resultados.append({
                "arquivo": str(caminho),
                "erro": str(erro),
            })

    with SAIDA.open("w", encoding="utf-8") as arquivo:
        json.dump(
            resultados, arquivo, ensure_ascii=False, indent=2
        )

    logging.info(f"Perfil salvo em: {SAIDA}")
    logging.info(f"Arquivos analisados: {len(resultados)}")


if __name__ == "__main__":
    main()