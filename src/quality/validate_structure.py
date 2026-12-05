
import csv
import json
import logging

from datetime import datetime
from pathlib import Path

from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logging.src.quality.validate_structure", 
                            pasta="src_logger/quality_logger")

RAIZ_PROJETO = Path(__file__).resolve().parents[2]

PASTA_BRONZE = RAIZ_PROJETO / "data" / "bronze"
PASTA_REPORTS = RAIZ_PROJETO / "reports"

ARQUIVO_RELATORIO = PASTA_REPORTS / "estrutura_report.json"

PASTA_REPORTS.mkdir(parents=True, exist_ok=True)


def validar_estrutura(caminho_arquivo: str | Path) -> dict:
    caminho = Path(caminho_arquivo)

    resultado = {
        "arquivo": str(caminho),
        "status": "aprovado",
        "erros": [],
        "avisos": [],
        "estatisticas": {
            "tamanho_bytes": None,
            "encoding": None,
            "delimitador": None,
            "quantidade_colunas": 0,
            "quantidade_registros": 0,
            "linhas_vazias": 0,
            "linhas_com_quantidade_incorreta": 0,
        },
        "colunas": [],
    }

    # 1. Verifica existência e integridade básica do arquivo

    if not caminho.exists():
        resultado["status"] = "reprovado"
        resultado["erros"].append("Arquivo não encontrado.")
        return resultado

    if not caminho.is_file():
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            "O caminho informado não é um arquivo."
        )
        return resultado

    try:
        tamanho = caminho.stat().st_size
    except OSError as erro:
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            f"Não foi possível consultar o arquivo: {erro}"
        )
        return resultado

    resultado["estatisticas"]["tamanho_bytes"] = tamanho

    if tamanho == 0:
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            "Arquivo vazio: não contém dados nem cabeçalho."
        )
        return resultado

    # 2. Identifica a codificação do arquivo

    encodings = ["utf-8-sig", "cp1252"]
    encoding_encontrado = None

    for encoding in encodings:
        try:
            with caminho.open(
                "r",
                encoding=encoding,
                newline="",
            ) as arquivo:
                # Lê o arquivo inteiro para detectar erros de
                # codificação que possam ocorrer após a amostra.
                while arquivo.read(1024 * 1024):
                    pass

            encoding_encontrado = encoding
            break

        except UnicodeDecodeError:
            continue

        except OSError as erro:
            resultado["status"] = "reprovado"
            resultado["erros"].append(
                f"Não foi possível abrir o arquivo: {erro}"
            )
            return resultado

    if encoding_encontrado is None:
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            "Não foi possível identificar a codificação. "
            "Foram testadas UTF-8 e Windows-1252."
        )
        return resultado

    resultado["estatisticas"]["encoding"] = encoding_encontrado

    # 3. Identifica delimitador e verifica o cabeçalho

    try:
        with caminho.open(
            "r",
            encoding=encoding_encontrado,
            newline="",
        ) as arquivo:
            amostra = arquivo.read(8192)
            arquivo.seek(0)

            try:
                dialeto = csv.Sniffer().sniff(
                    amostra,
                    delimiters=",;\t|",
                )
                delimitador = dialeto.delimiter

            except csv.Error:
                delimitador = ","
                resultado["avisos"].append(
                    "Não foi possível identificar o delimitador "
                    "automaticamente. Foi utilizada a vírgula."
                )

            resultado["estatisticas"]["delimitador"] = delimitador

            leitor = csv.reader(
                arquivo,
                delimiter=delimitador,
                strict=True,
            )

            try:
                cabecalho = next(leitor, None)

            except csv.Error as erro:
                resultado["status"] = "reprovado"
                resultado["erros"].append(
                    f"Erro ao ler o cabeçalho: {erro}"
                )
                return resultado

            if cabecalho is None or not cabecalho:
                resultado["status"] = "reprovado"
                resultado["erros"].append("Cabeçalho ausente.")
                return resultado

            resultado["colunas"] = cabecalho
            quantidade_colunas = len(cabecalho)

            resultado["estatisticas"]["quantidade_colunas"] = (
                quantidade_colunas
            )

            # 4. Verifica nomes de colunas

            colunas_vazias = [
                indice
                for indice, coluna in enumerate(cabecalho, start=1)
                if not coluna.strip()
            ]

            if colunas_vazias:
                resultado["erros"].append(
                    "Existem nomes de colunas vazios "
                    f"nas posições: {colunas_vazias}."
                )

            colunas_normalizadas = [
                coluna.strip().casefold()
                for coluna in cabecalho
            ]

            contagem_colunas = {}

            for coluna in colunas_normalizadas:
                contagem_colunas[coluna] = (
                    contagem_colunas.get(coluna, 0) + 1
                )

            colunas_duplicadas = sorted(
                coluna
                for coluna, quantidade in contagem_colunas.items()
                if quantidade > 1
            )

            if colunas_duplicadas:
                resultado["erros"].append(
                    "Existem nomes de colunas duplicados: "
                    f"{colunas_duplicadas}."
                )

            # 5. Verifica todas as linhas de dados

            registros = 0
            linhas_vazias = 0
            linhas_incorretas = 0
            exemplos_incorretos = []

            while True:
                try:
                    linha = next(leitor)

                except StopIteration:
                    break

                except csv.Error as erro:
                    resultado["erros"].append(
                        "Erro de leitura próximo à linha "
                        f"{leitor.line_num}: {erro}"
                    )
                    resultado["status"] = "reprovado"
                    break

                numero_linha = leitor.line_num

                if not linha or all(
                    not campo.strip() for campo in linha
                ):
                    linhas_vazias += 1
                    continue

                registros += 1

                if len(linha) != quantidade_colunas:
                    linhas_incorretas += 1

                    if len(exemplos_incorretos) < 10:
                        exemplos_incorretos.append({
                            "linha": numero_linha,
                            "campos_encontrados": len(linha),
                            "campos_esperados": quantidade_colunas,
                        })

            resultado["estatisticas"].update({
                "quantidade_registros": registros,
                "linhas_vazias": linhas_vazias,
                "linhas_com_quantidade_incorreta": linhas_incorretas,
            })

            if linhas_incorretas:
                resultado["erros"].append(
                    f"{linhas_incorretas} linha(s) possuem "
                    "quantidade de campos diferente do cabeçalho."
                )

                resultado["exemplos_linhas_incorretas"] = (
                    exemplos_incorretos
                )

            if linhas_vazias:
                resultado["avisos"].append(
                    f"Foram encontradas {linhas_vazias} "
                    "linha(s) vazia(s)."
                )

            if registros == 0:
                resultado["erros"].append(
                    "O arquivo possui cabeçalho, mas não "
                    "contém registros de dados."
                )

    except (OSError, UnicodeDecodeError) as erro:
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            f"Erro durante a leitura do arquivo: {erro}"
        )

    # 6. Define o resultado final

    if resultado["erros"]:
        resultado["status"] = "reprovado"

    logging.info(
        "Validação concluída: %s | Status: %s",
        caminho.name,
        resultado["status"],
    )

    return resultado


# ========================================================
# VALIDAÇÃO DE TODOS OS CSVs DA CAMADA BRONZE
# ========================================================

def validar_todos_csvs() -> dict:
    if not PASTA_BRONZE.exists():
        raise FileNotFoundError(
            f"Pasta Bronze não encontrada: {PASTA_BRONZE}"
        )

    arquivos = sorted(PASTA_BRONZE.rglob("*.csv"))

    if not arquivos:
        logging.warning(
            "Nenhum arquivo CSV encontrado em %s",
            PASTA_BRONZE,
        )

    resultados = []

    for arquivo in arquivos:
        resultado = validar_estrutura(arquivo)
        resultados.append(resultado)

        print(
            f"[{resultado['status'].upper()}] "
            f"{arquivo.name}"
        )

        for erro in resultado["erros"]:
            print(f"  ERRO: {erro}")

        for aviso in resultado["avisos"]:
            print(f"  AVISO: {aviso}")

    total = len(resultados)

    aprovados = sum(
        resultado["status"] == "aprovado"
        for resultado in resultados
    )

    reprovados = total - aprovados

    relatorio = {
        "data_execucao": datetime.now().astimezone().isoformat(),
        "pasta_validada": str(PASTA_BRONZE),
        "resumo": {
            "total_arquivos": total,
            "aprovados": aprovados,
            "reprovados": reprovados,
        },
        "resultados": resultados,
    }

    with ARQUIVO_RELATORIO.open(
        "w",
        encoding="utf-8",
    ) as arquivo:
        json.dump(
            relatorio,
            arquivo,
            ensure_ascii=False,
            indent=4,
        )

    print("\n===== RESUMO DA VALIDAÇÃO =====")
    print(f"Arquivos encontrados: {total}")
    print(f"Aprovados: {aprovados}")
    print(f"Reprovados: {reprovados}")
    print(f"Relatório salvo em: {ARQUIVO_RELATORIO}")

    return relatorio


# ========================================================
# EXECUÇÃO DIRETA DO MÓDULO
# ========================================================

if __name__ == "__main__":
    validar_todos_csvs()

