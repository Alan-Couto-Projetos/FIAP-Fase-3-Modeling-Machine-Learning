# Geração de Metadados — Camada Bronze

## 1. Objetivo

O módulo `metadata.py` é responsável por gerar arquivos de metadados (`metadata.json`) para os arquivos CSV armazenados na camada Bronze da arquitetura Medallion.

Esses metadados registram informações sobre a origem dos dados, características do arquivo, estrutura do esquema, quantidade de registros e identificação de alterações por meio de hash SHA-256.

O objetivo é fornecer rastreabilidade técnica dos arquivos ingeridos, permitindo identificar suas características e acompanhar sua integridade ao longo do pipeline de dados.

## 2. Funcionalidades implementadas

O módulo disponibiliza as seguintes funcionalidades:

- Verificação da existência do arquivo informado.
- Restrição de processamento a arquivos com extensão `.csv`.
- Identificação automática do delimitador CSV.
- Leitura do cabeçalho para identificação das colunas.
- Contagem dos registros presentes no arquivo.
- Identificação da codificação utilizada.
- Cálculo do tamanho do arquivo em bytes.
- Cálculo do hash SHA-256 para identificação de alterações no conteúdo.
- Registro da fonte de origem e do modo de ingestão.
- Registro da data e hora da geração dos metadados.
- Persistência das informações em um arquivo `metadata.json`.
- Registro da operação por meio do sistema centralizado de logging.

## 3. Estrutura do módulo

O código está localizado em:

```text
src/
└── bronze/
    └── metadata.py
```

O módulo utiliza as seguintes bibliotecas:

| Biblioteca | Finalidade |
|---|---|
| `csv` | Leitura e interpretação dos arquivos CSV |
| `hashlib` | Cálculo do hash SHA-256 |
| `json` | Serialização dos metadados |
| `datetime` | Registro temporal da geração |
| `pathlib` | Manipulação de caminhos e arquivos |
| `logging_config` | Configuração do sistema de logs |

## 4. Funcionamento

### 4.1. Resolução dos caminhos

A raiz do projeto é identificada dinamicamente por meio de `Path(__file__).resolve().parents[2]`.

O módulo também cria o diretório de monitoramento, caso ele ainda não exista.

### 4.2. Cálculo do hash SHA-256

A função `calcular_hash()` realiza a leitura do arquivo em blocos de 1 MB e calcula seu hash SHA-256.

Esse procedimento permite identificar alterações no conteúdo do arquivo sem precisar carregar todo o conteúdo simultaneamente na memória.

Arquivos com conteúdos diferentes tendem a produzir hashes diferentes, permitindo utilizar essa informação como identificador de integridade.

### 4.3. Leitura e identificação do esquema

A função `gerar_metadata()` recebe o caminho do arquivo, as informações da fonte de origem, a codificação e o modo de ingestão.

O arquivo é aberto utilizando a codificação informada. Em seguida, o módulo utiliza `csv.Sniffer()` para tentar identificar automaticamente o delimitador entre:

- Vírgula (`,`);
- Ponto e vírgula (`;`);
- Tabulação (`\t`);
- Barra vertical (`|`).

Caso a identificação automática falhe, é utilizado o dialeto padrão `csv.excel`.

O cabeçalho é interpretado como a lista de colunas, enquanto as linhas seguintes são contabilizadas como registros.

### 4.4. Geração do arquivo metadata.json

Após a leitura do arquivo e o cálculo do hash, as informações são organizadas em uma estrutura JSON.

O arquivo é salvo no diretório principal do dataset, dois níveis acima do CSV processado.

Exemplo de organização:

```text
data/
└── bronze/
    ├── dados_alunos/
    │   ├── metadata.json
    │   └── 2026-10-09/
    │       └── alunos.csv
    │
    ├── municipio/
    │   ├── metadata.json
    │   └── 08-10-2026/
    │       └── municipio.csv
    │
    └── uf/
        ├── metadata.json
        └── 08-10-2026/
            └── uf.csv
```

## 5. Estrutura dos metadados

O arquivo `metadata.json` contém as seguintes seções:

| Seção | Descrição |
|---|---|
| `dataset` | Identificação do dataset a partir do nome do diretório |
| `source` | Informações da fonte de origem fornecidas na