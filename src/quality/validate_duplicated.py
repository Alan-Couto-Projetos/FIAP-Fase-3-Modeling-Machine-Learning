import csv
import json
import hashlib

from datetime import datetime
from pathlib import Path

from src.monitoring.logging_config import configurar_logger

logging = configurar_logger(nome="logging.src.quality.validate_duplicated", 
                            pasta="src_logger/quality_logger")

RAIZ_PROJETO = Path(__file__).resolve().parents[2]

PASTA_BRONZE = RAIZ_PROJETO / "data" / "bronze"
PASTA_REPORTS = RAIZ_PROJETO / "reports"

ARQUIVO_RELATORIO = (
    PASTA_REPORTS / "duplicidades_report.json"
)

PASTA_REPORTS.mkdir(parents=True, exist_ok=True)


CHAVES_DUPLICIDADE = {}

def identificar_dataset(caminho: Path) -> str:
    try:
        return caminho.relative_to(PASTA_BRONZE).parts[0]
    except (ValueError, IndexError):
        return caminho.parent.name

def detectar_encoding(caminho: Path) -> str:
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
        "Não foi possível identificar a codificação do CSV."
    )

def detectar_delimitador(
    caminho: Path,
    encoding: str,
) -> str:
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
            "Utilizando vírgula.",
            caminho.name,
        )
        return ","

def normalizar_valores(valores: list[str]) -> tuple:
    """
    Remove espaços no início e no final de cada campo.

    Não converte letras para minúsculas nem altera o
    conteúdo interno dos valores.
    """
    return tuple(valor.strip() for valor in valores)


def gerar_hash(registro: tuple) -> str:
    """
    Gera uma representação hash estável do registro
    normalizado, para identificar duplicidades.
    """
    conteudo = json.dumps(
        registro,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        conteudo.encode("utf-8")
    ).hexdigest()

def validar_duplicidades(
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
        "metodo": "linhas_completas",
        "chaves_utilizadas": [],
        "estatisticas": {
            "quantidade_registros": 0,
            "registros_unicos": 0,
            "registros_duplicados": 0,
            "grupos_duplicados": 0,
            "percentual_registros_duplicados": 0.0,
        },
        "exemplos_duplicidades": [],
    }

    # 1. Verifica o arquivo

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
            f"Erro ao preparar o arquivo: {erro}"
        )
        return resultado

    resultado["encoding"] = encoding
    resultado["delimitador"] = delimitador

    # Chaves configuradas para o dataset

    chaves = CHAVES_DUPLICIDADE.get(dataset, [])

    resultado["chaves_utilizadas"] = chaves.copy()

    if chaves:
        resultado["metodo"] = "chaves_de_negocio"

    # Guarda a primeira ocorrência de cada registro.
    # A chave é o hash do registro completo ou das colunas
    # configuradas como chave de negócio.
    registros_encontrados = {}

    quantidade_registros = 0
    registros_duplicados = 0
    grupos_duplicados = 0
    exemplos = []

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

            # Lê o cabeçalho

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

            cabecalho_normalizado = [
                coluna.strip() for coluna in cabecalho
            ]

            if len(set(cabecalho_normalizado)) != len(
                cabecalho_normalizado
            ):
                resultado["status"] = "reprovado"
                resultado["erros"].append(
                    "O cabeçalho possui nomes de colunas "
                    "duplicados. Corrija a estrutura antes "
                    "de validar duplicidades."
                )
                return resultado

            # Resolve os índices das chaves de negócio

            indices_chaves = []

            if chaves:
                colunas_ausentes = [
                    chave
                    for chave in chaves
                    if chave not in cabecalho_normalizado
                ]

                if colunas_ausentes:
                    resultado["status"] = "reprovado"
                    resultado["erros"].append(
                        "Chaves configuradas não encontradas "
                        f"no cabeçalho: {colunas_ausentes}."
                    )
                    return resultado

                indices_chaves = [
                    cabecalho_normalizado.index(chave)
                    for chave in chaves
                ]

            # Percorre os registros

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

                # Ignora linhas totalmente vazias.
                if not linha or all(
                    not valor.strip() for valor in linha
                ):
                    continue

                quantidade_registros += 1

                # Linhas com estrutura diferente do cabeçalho
                # não são comparadas para evitar conclusões
                # incorretas.
                if len(linha) != len(cabecalho):
                    resultado["avisos"].append(
                        "Linha com quantidade incorreta de campos: "
                        f"{numero_linha}. Recomenda-se corrigir "
                        "a estrutura antes de interpretar o relatório."
                    )
                    continue

                linha_normalizada = normalizar_valores(linha)

                if indices_chaves:
                    valores_chave = tuple(
                        linha_normalizada[indice]
                        for indice in indices_chaves
                    )

                    # Chaves vazias não são usadas para declarar
                    # duplicidade de negócio.
                    if all(
                        valor == "" for valor in valores_chave
                    ):
                        continue

                    identificador = gerar_hash(valores_chave)

                else:
                    identificador = gerar_hash(
                        linha_normalizada
                    )

                if identificador in registros_encontrados:
                    registro_original = registros_encontrados[
                        identificador
                    ]

                    registro_original["ocorrencias"] += 1
                    registros_duplicados += 1

                    if registro_original["ocorrencias"] == 2:
                        grupos_duplicados += 1

                    if len(exemplos) < 10:
                        exemplos.append({
                            "linha_atual": numero_linha,
                            "primeira_ocorrencia": (
                                registro_original["linha"]
                            ),
                            "chave": (
                                list(valores_chave)
                                if indices_chaves
                                else list(linha_normalizada)
                            ),
                            "quantidade_ocorrencias": (
                                registro_original["ocorrencias"]
                            ),
                        })

                else:
                    registros_encontrados[identificador] = {
                        "linha": numero_linha,
                        "ocorrencias": 1,
                    }

    except (OSError, UnicodeDecodeError) as erro:
        resultado["status"] = "reprovado"
        resultado["erros"].append(
            f"Erro durante a leitura do arquivo: {erro}"
        )
        return resultado

    # Consolida as estatísticas

    registros_unicos = (
        quantidade_registros - registros_duplicados
    )

    percentual_duplicados = (
        round(
            registros_duplicados / quantidade_registros * 100,
            2,
        )
        if quantidade_registros > 0
        else 0.0
    )

    resultado["estatisticas"].update({
        "quantidade_registros": quantidade_registros,
        "registros_unicos": registros_unicos,
        "registros_duplicados": registros_duplicados,
        "grupos_duplicados": grupos_duplicados,
        "percentual_registros_duplicados": percentual_duplicados,
    })

    resultado["exemplos_duplicidades"] = exemplos

    # Define o status final

    if resultado["erros"]:
        resultado["status"] = "reprovado"

    elif registros_duplicados > 0:
        resultado["status"] = "atencao"
        resultado["avisos"].append(
            f"Foram encontrados {registros_duplicados} "
            "registros duplicados."
        )

    logging.info(
        "Validação de duplicidades: %s | Status: %s",
        caminho.name,
        resultado["status"],
    )

    return resultado

def validar_duplicatas() -> dict:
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
        resultado = validar_duplicidades(arquivo)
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

    return relatorio


if __name__ == "__main__":
    validar_duplicatas()
