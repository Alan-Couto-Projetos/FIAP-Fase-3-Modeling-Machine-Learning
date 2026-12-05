import csv
import json

from datetime import datetime
from pathlib import Path

from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logging.src.quality.validate_null", 
                            pasta="src_logger/quality_logger")

RAIZ_PROJETO = Path(__file__).resolve().parents[2]

PASTA_BRONZE = RAIZ_PROJETO / "data" / "bronze"
PASTA_REPORTS = RAIZ_PROJETO / "reports"

ARQUIVO_RELATORIO = PASTA_REPORTS / "nulos_report.json"

PASTA_REPORTS.mkdir(parents=True, exist_ok=True)

# Valores que serão considerados nulos.
# Comparação sem diferenciar maiúsculas de minúsculas.

VALORES_NULOS = {
    "",
    "null",
    "none",
    "nan",
    "n/a",
    "na",
    "nat",
}

COLUNAS_OBRIGATORIAS = {}

# Identicar arquivo

def identificar_dataset(caminho: Path) -> str:
    """
    Identifica o conjunto de dados pelo diretório
    imediatamente abaixo de data/bronze.
    """
    try:
        return caminho.relative_to(PASTA_BRONZE).parts[0]
    except (ValueError, IndexError):
        return caminho.parent.name

# detecta codifição

def detectar_encoding(caminho: Path) -> str:
    """
    Testa as codificações UTF-8 e Windows-1252.
    """
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            with caminho.open(
                "r",
                encoding=encoding,
                newline="",
            ) as arquivo:
                while arquivo.read(1024 * 1024):
                    pass

            return encoding

        except UnicodeDecodeError:
            continue

    raise UnicodeError(
        "Não foi possível identificar a codificação do arquivo."
    )

# Detecta delimitador 

def detectar_delimitador(
    caminho: Path,
    encoding: str,
) -> str:
    """
    Identifica vírgula, ponto e vírgula, tabulação ou pipe.
    """
    with caminho.open(
        "r",
        encoding=encoding,
        newline="",
    ) as arquivo:
        amostra = arquivo.read(8192)

    try:
        dialeto = csv.Sniffer().sniff(
            amostra,
            delimiters=",;\t|",
        )
        return dialeto.delimiter

    except csv.Error:
        logging.warning(
            "Delimitador não identificado em %s. "
            "Será utilizada a vírgula.",
            caminho.name,
        )
        return ","

# Valida o csv individualmente

def validar_nulos(
    caminho_arquivo: str | Path,
) -> dict:
    caminho = Path(caminho_arquivo)
    dataset = identificar_dataset(caminho)

    resultado = {
        "arquivo": str(caminho),
        "dataset": dataset,
        "status": "aprovado",
        "erros": [],
        "avisos": [],
        "estatisticas": {
            "quantidade_registros": 0,
            "quantidade_colunas": 0,
            "total_valores_nulos": 0,
            "colunas_com_nulos": 0,
            "linhas_com_pelo_menos_um_nulo": 0,
        },
        "colunas": {},
    }

    # Verifica o arquivo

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
        if caminho.stat().st_size == 0:
            resultado["status"] = "reprovado"
            resultado["erros"].append("Arquivo vazio.")
            return resultado

        encoding = detectar_encoding(caminho)
        delimitador = detectar_delimitador(caminho, encoding)

    except (OSError, UnicodeError) as erro:
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            f"Não foi possível preparar o arquivo: {erro}"
        )
        return resultado

    resultado["encoding"] = encoding
    resultado["delimitador"] = delimitador

    # Define as colunas obrigatórias para esse dataset

    colunas_obrigatorias = set(
        COLUNAS_OBRIGATORIAS.get(dataset, [])
    )

    # Lê o cabeçalho e contabiliza os valores nulos

    try:
        with caminho.open(
            "r",
            encoding=encoding,
            newline="",
        ) as arquivo:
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

            if not cabecalho:
                resultado["status"] = "reprovado"
                resultado["erros"].append(
                    "Cabeçalho ausente ou inválido."
                )
                return resultado

            resultado["estatisticas"]["quantidade_colunas"] = (
                len(cabecalho)
            )

            # Cada coluna é contabilizada separadamente.
            # O índice evita misturar contagens se houver
            # nomes de coluna repetidos.
            estatisticas_colunas = []

            for indice, nome_coluna in enumerate(cabecalho):
                estatisticas_colunas.append({
                    "indice": indice,
                    "nome": nome_coluna,
                    "valores_nulos": 0,
                    "percentual_nulos": 0.0,
                    "obrigatoria": nome_coluna in colunas_obrigatorias,
                    "linhas_exemplo": [],
                })

            registros = 0
            linhas_com_nulos = set()
            linhas_com_quantidade_incorreta = 0

            # Analisa os registros

            while True:
                try:
                    linha = next(leitor)
                except StopIteration:
                    break
                except csv.Error as erro:
                    resultado["status"] = "reprovado"
                    resultado["erros"].append(
                        "Erro de leitura próximo à linha "
                        f"{leitor.line_num}: {erro}"
                    )
                    break

                numero_linha = leitor.line_num

                # Linhas completamente vazias não entram
                # na contagem de registros.
                if not linha or all(
                    not campo.strip() for campo in linha
                ):
                    continue

                registros += 1

                if len(linha) != len(cabecalho):
                    linhas_com_quantidade_incorreta += 1

                # Verifica cada coluna existente no cabeçalho.
                for indice, estatistica in enumerate(
                    estatisticas_colunas
                ):
                    # Se faltar o campo naquela linha,
                    # considera o campo ausente/nulo.
                    if indice >= len(linha):
                        valor = ""
                    else:
                        valor = linha[indice].strip()

                    if valor.casefold() in VALORES_NULOS:
                        estatistica["valores_nulos"] += 1
                        linhas_com_nulos.add(numero_linha)

                        if len(estatistica["linhas_exemplo"]) < 10:
                            estatistica["linhas_exemplo"].append(
                                numero_linha
                            )

            # Consolida os resultados por coluna

            total_nulos = 0
            colunas_com_nulos = 0

            for estatistica in estatisticas_colunas:
                quantidade_nulos = estatistica["valores_nulos"]

                if registros > 0:
                    estatistica["percentual_nulos"] = round(
                        quantidade_nulos / registros * 100,
                        2,
                    )

                nome_coluna = estatistica["nome"]

                # Preserva a informação de colunas duplicadas.
                chave = nome_coluna
                if chave in resultado["colunas"]:
                    chave = f"{nome_coluna} [coluna {estatistica['indice'] + 1}]"

                resultado["colunas"][chave] = {
                    "indice": estatistica["indice"],
                    "valores_nulos": quantidade_nulos,
                    "percentual_nulos": (
                        estatistica["percentual_nulos"]
                    ),
                    "obrigatoria": estatistica["obrigatoria"],
                    "linhas_exemplo": estatistica["linhas_exemplo"],
                }

                total_nulos += quantidade_nulos

                if quantidade_nulos > 0:
                    colunas_com_nulos += 1

                    resultado["avisos"].append(
                        f"Coluna '{chave}': {quantidade_nulos} "
                        f"valor(es) nulo(s), equivalente a "
                        f"{estatistica['percentual_nulos']}%."
                    )

                    if estatistica["obrigatoria"]:
                        resultado["erros"].append(
                            f"A coluna obrigatória '{chave}' "
                            f"possui {quantidade_nulos} valor(es) nulo(s)."
                        )

            resultado["estatisticas"].update({
                "quantidade_registros": registros,
                "total_valores_nulos": total_nulos,
                "colunas_com_nulos": colunas_com_nulos,
                "linhas_com_pelo_menos_um_nulo": len(
                    linhas_com_nulos
                ),
                "linhas_com_quantidade_incorreta": (
                    linhas_com_quantidade_incorreta
                ),
            })

            if linhas_com_quantidade_incorreta:
                resultado["avisos"].append(
                    f"{linhas_com_quantidade_incorreta} linha(s) "
                    "possuem quantidade de campos diferente "
                    "do cabeçalho. Consulte também validar_estrutura.py."
                )

            if registros == 0:
                resultado["avisos"].append(
                    "O arquivo possui cabeçalho, mas não "
                    "contém registros de dados."
                )

    except (OSError, UnicodeDecodeError) as erro:
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            f"Erro durante a leitura do arquivo: {erro}"
        )

    # Define o status final
    # Nulos em colunas opcionais geram avisos.
    # Nulos em colunas obrigatórias geram reprovação.

    if resultado["erros"]:
        resultado["status"] = "reprovado"
    elif resultado["estatisticas"]["total_valores_nulos"] > 0:
        resultado["status"] = "atencao"

    logging.info(
        "Validação de nulos: %s | Status: %s",
        caminho.name,
        resultado["status"],
    )

    return resultado

# Valida os csv da camanda bronze

def validar_todos_nulos() -> dict:
    if not PASTA_BRONZE.exists():
        raise FileNotFoundError(
            f"Pasta Bronze não encontrada: {PASTA_BRONZE}"
        )

    arquivos = sorted(PASTA_BRONZE.rglob("*.csv"))
    resultados = []

    if not arquivos:
        logging.warning(
            "Nenhum CSV encontrado em %s",
            PASTA_BRONZE,
        )

    for arquivo in arquivos:
        resultado = validar_nulos(arquivo)
        resultados.append(resultado)

        logging.info(
            f"[{resultado['status'].upper()}] "
            f"{arquivo.name}"
        )

        for erro in resultado["erros"]:
            logging.error(f"  ERRO: {erro}")

        for aviso in resultado["avisos"]:
            logging.error(f"  AVISO: {aviso}")

    total = len(resultados)

    aprovados = sum(
        item["status"] == "aprovado"
        for item in resultados
    )

    atencao = sum(
        item["status"] == "atencao"
        for item in resultados
    )

    reprovados = sum(
        item["status"] == "reprovado"
        for item in resultados
    )

    relatorio = {
        "data_execucao": datetime.now().astimezone().isoformat(),
        "pasta_validada": str(PASTA_BRONZE),
        "resumo": {
            "total_arquivos": total,
            "aprovados": aprovados,
            "com_atencao": atencao,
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

    print("\n===== RESUMO DA VALIDAÇÃO DE NULOS =====")
    print(f"Arquivos encontrados: {total}")
    print(f"Aprovados: {aprovados}")
    print(f"Com atenção: {atencao}")
    print(f"Reprovados: {reprovados}")
    print(f"Relatório salvo em: {ARQUIVO_RELATORIO}")

    return relatorio


if __name__ == "__main__":
    validar_todos_nulos()

