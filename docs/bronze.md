# Camada Bronze — Ingestão e dados brutos

## 1. Objetivo

A camada Bronze é responsável por armazenar os dados brutos recebidos das fontes de origem, preservando os arquivos para processamento nas etapas seguintes da arquitetura Medallion.

Além de organizar os arquivos por dataset, o projeto possui um mecanismo de geração de metadados que registra informações sobre a origem, a ingestão, as características físicas do arquivo e sua estrutura tabular.

A implementação apresentada aceita arquivos no formato CSV.

## 2. Organização dos dados

Os arquivos brutos são armazenados no diretório `data/bronze`, organizados por dataset e, conforme a estrutura de ingestão utilizada, por diretórios de data.

Estrutura ilustrativa:

```text
data/
└── bronze/
    ├── dados_alunos/
    │   ├── 2026-10-09/
    │   │   └── alunos.csv
    │   └── metadata.json
    ├── meta_alfabetizacao_brasil/
    │   ├── 08-10-2026/
    │   │   └── arquivo.csv
    │   └── metadata.json
    ├── meta_alfabetizacao_uf/
    ├── meta_alfabetizacao_municipio/
    ├── municipio/
    └── uf/
```

A estrutura acima é ilustrativa. Os nomes e a organização dos arquivos internos podem variar conforme a fonte e o processo de ingestão.

### Datasets utilizados

O projeto trabalha com seis conjuntos de dados relacionados à alfabetização e à estrutura geográfica brasileira:

| Dataset | Finalidade geral |
|---|---|
| `dados_alunos` | Registros de alunos e informações relacionadas à avaliação |
| `meta_alfabetizacao_brasil` | Metas de alfabetização em âmbito nacional |
| `meta_alfabetizacao_uf` | Metas de alfabetização por Unidade da Federação |
| `meta_alfabetizacao_municipio` | Metas de alfabetização por município |
| `municipio` | Informações de referência dos municípios |
| `uf` | Informações de referência das Unidades da Federação |

As descrições representam a finalidade geral dos conjuntos de dados. O significado exato de cada coluna deve ser detalhado no dicionário de dados do projeto.

## 3. Fontes de dados e ingestão

Os arquivos são disponibilizados na camada Bronze para que possam ser processados posteriormente pela camada Silver.

O projeto utiliza fontes relacionadas ao INEP e à Base dos Dados. Para o conjunto `dados_alunos`, o processo de obtenção utilizado no projeto envolve o Google BigQuery. Os demais arquivos foram disponibilizados como CSV, conforme o procedimento de ingestão adotado.

A função `gerar_metadata`, implementada no módulo de Bronze, recebe os seguintes parâmetros:

| Parâmetro | Descrição |
|---|---|
| `caminho_arquivo` | Caminho do arquivo CSV que terá seus metadados gerados |
| `fonte` | Dicionário com informações sobre a origem dos dados |
| `encoding` | Codificação utilizada na leitura; por padrão, `utf-8-sig` |
| `modo_ingestao` | Identificação do modo de ingestão; por padrão, `manual` |

A função verifica se o arquivo existe e se sua extensão é `.csv`. Caso uma dessas verificações falhe, a execução gera uma exceção.

A geração de metadados não realiza, por si só, a transformação dos dados para Silver nem comprova que todas as regras de qualidade foram atendidas.

## 4. Geração de metadados

O módulo `src/bronze` gera um arquivo `metadata.json` no diretório principal do dataset, utilizando como referência a localização do CSV processado.

Os metadados são organizados em cinco grupos principais.

### 4.1. Identificação do dataset

O campo `dataset` identifica o conjunto de dados a partir do nome do diretório pai do diretório que contém o CSV.

### 4.2. Origem dos dados

O campo `source` armazena o dicionário de origem fornecido à função `gerar_metadata`.

Esse campo permite registrar informações como o provedor ou a fonte utilizada, de acordo com o conteúdo informado durante a chamada da função.

### 4.3. Informações da ingestão

O objeto `ingestion` registra:

- `timestamp`: data e hora da geração dos metadados, com fuso horário;
- `type`: modo de ingestão informado;
- `status`: estado registrado como `completed` quando a geração dos metadados termina normalmente.

**Observação:** esse status representa a conclusão da geração dos metadados. Isoladamente, não significa que o dataset foi aprovado nas validações de qualidade.

### 4.4. Características do arquivo

O objeto `file` contém:

- `name`: nome do arquivo;
- `format`: formato registrado como `csv`;
- `encoding`: codificação utilizada;
- `delimiter`: delimitador identificado;
- `size_bytes`: tamanho do arquivo em bytes;
- `sha256`: hash SHA-256 calculado a partir do conteúdo do arquivo.

O hash é calculado em blocos de 1 MiB, evitando a necessidade de carregar o arquivo inteiro na memória apenas para essa operação.

O SHA-256 pode ser utilizado para comparar versões de arquivos e identificar alterações no conteúdo. A função `calcular_hash`, entretanto, apenas calcula o hash: ela não implementa sozinha um mecanismo de comparação entre versões.

### 4.5. Estrutura tabular

O objeto `schema` registra:

- `record_count`: quantidade de registros identificados, desconsiderando a linha de cabeçalho;
- `column_count`: quantidade de colunas;
- `columns`: nomes das colunas identificadas no cabeçalho.

Para identificar o delimitador, a função utiliza uma amostra de até 8.192 caracteres e tenta reconhecer o dialeto CSV, considerando vírgula, ponto e vírgula, tabulação e barra vertical. Se a detecção falhar, utiliza o dialeto CSV padrão do Python.

A contagem de registros é realizada pela leitura do arquivo CSV, percorrendo seus registros. Portanto, a geração de metadados pode exigir tempo proporcional ao tamanho do arquivo.

### 4.6. Estado inicial da qualidade

O objeto `quality` é criado com o campo:

```json
{
    "status": "not_validated"
}
```

Esse valor indica que o arquivo de metadados foi gerado sem registrar uma aprovação de qualidade nessa etapa. As validações efetivas devem ser documentadas separadamente, de acordo com os módulos responsáveis por executá-las.

## 5. Exemplo de estrutura dos metadados

O exemplo abaixo ilustra a estrutura produzida. Os valores são demonstrativos; o conteúdo real depende do arquivo e dos parâmetros fornecidos.

```json
{
    "dataset": "dados_alunos",
    "source": {
        "provider": "INEP via Base dos Dados"
    },
    "ingestion": {
        "timestamp": "2026-10-09T10:00:00-03:00",
        "type": "bigquery",
        "status": "completed"
    },
    "file": {
        "name": "alunos.csv",
        "format": "csv",
        "encoding": "utf-8-sig",
        "delimiter": ",",
        "size_bytes": 1000000,
        "sha256": "hash_calculado_a_partir_do_arquivo"
    },
    "schema": {
        "record_count": 1000,
        "column_count": 4,
        "columns": [
            "ano",
            "serie",
            "presenca",
            "alfabetizado"
        ]
    },
    "quality": {
        "status": "not_validated"
    }
}
```

## 6. Logs

O módulo configura seu logger por meio de `configurar_logger`, utilizando o identificador `logger.src.bronze.metadata` e o diretório de configuração `src_logger/bronze_logger`.

Quando a geração dos metadados termina, a função registra uma mensagem contendo o nome do arquivo e o caminho do `metadata.json` criado.

O comportamento completo de persistência dos logs — incluindo rotação, retenção e destino final — depende da implementação de `configurar_logger` e deve ser documentado na seção de monitoramento do projeto.

## 7. Relação com Kafka e as demais camadas

A camada Bronze faz parte de um pipeline que utiliza Kafka para comunicação entre etapas.

No fluxo geral do projeto, os eventos relacionados à ingestão permitem que os consumidores acompanhem a disponibilidade de arquivos para processamento. A camada Silver é responsável pelas transformações posteriores, e a Gold disponibiliza os produtos analíticos.

O código apresentado nesta documentação comprova a geração dos metadados e o registro em log. Ele não comprova, isoladamente, a publicação de eventos Kafka, a detecção automática de novos arquivos ou a execução dos consumidores. Esses comportamentos devem ser documentados a partir dos módulos de mensageria e monitoramento correspondentes.

## 8. Limitações conhecidas da implementação documentada

Com base no módulo apresentado:

- A geração de metadados aceita somente arquivos CSV.
- O delimitador é detectado por amostragem, com uso do dialeto padrão como alternativa.
- O hash é calculado, mas a comparação com versões anteriores depende de outra rotina.
- O status `completed` indica a conclusão da geração dos metadados, não a aprovação de qualidade.
- O status de qualidade é inicializado como `not_validated`.
- A função não demonstra, por si só, a publicação de eventos Kafka ou a recuperação automática de arquivos ausentes.
- O arquivo `metadata.json` é gravado no diretório principal do dataset; uma nova geração nesse mesmo diretório pode substituir os metadados anteriores.

## 9. Referências do código

| Componente | Responsabilidade documentada |
|---|---|
| `src/bronze` — módulo de metadados | Validação básica do caminho e formato, leitura do CSV e geração de metadados |
| `calcular_hash` | Cálculo do hash SHA-256 |
| `gerar_metadata` | Montagem e gravação do `metadata.json` |
| `src/monitoring/logging_config.py` | Configuração do logger utilizado pelo módulo |

Para completar esta documentação, devem ser consultados também os módulos responsáveis pelo monitoramento de arquivos, pela publicação de eventos Kafka e pela inicialização dos serviços Docker.
