# Camada Gold — Construção, Validação e Publicação

## 1. Visão geral

A camada Gold é responsável por transformar os dados tratados na camada Silver em produtos analíticos estruturados, aplicar regras de integridade e qualidade, gerar indicadores de alfabetização e disponibilizar os resultados em formato Parquet e no Google BigQuery.

A implementação utiliza:

- **DuckDB:** processamento SQL e transformação dos dados.
- **Parquet:** armazenamento dos produtos analíticos.
- **Google BigQuery:** publicação dos produtos Gold para consumo analítico.
- **JSON e JSONL:** persistência de métricas, auditorias e relatórios de execução.
- **Logging:** registro de eventos e falhas durante o processamento.

O fluxo é dividido em três etapas principais:

1. Construção dos produtos Gold a partir dos arquivos Silver.
2. Validação estrutural dos arquivos Parquet gerados.
3. Publicação dos produtos Gold no BigQuery.

## 2. Arquitetura do processamento

```text
                 CAMADA SILVER
                       |
                       v
             build_gold.py
                       |
          +------------+------------+
          |                         |
          v                         v
    Leitura dos CSVs          Verificação dos
      com DuckDB              relacionamentos
          |                         |
          +------------+------------+
                       |
                       v
              Transformações SQL
                       |
          +------------+------------+
          |            |            |
          v            v            v
       Dimensões     Fatos       Indicadores
          |            |            |
          +------------+------------+
                       |
                       v
              Comparação de metas
                       |
                       v
              Auditoria de nulos
                       |
                       v
             Arquivos Parquet
                       |
                       v
               validate_gold.py
                       |
                       v
              Validação estrutural
                       |
                       v
             publish_bigquery.py
                       |
                       v
                 BIGQUERY
                       |
                       v
               POWER BI / BI
```

## 3. Estrutura de diretórios

A configuração da camada Gold utiliza os seguintes diretórios:

```text
projeto/
│
├── data/
│   ├── silver/
│   │   ├── dados_alunos/
│   │   ├── municipio/
│   │   ├── uf/
│   │   ├── meta_alfabetizacao_brasil/
│   │   ├── meta_alfabetizacao_uf/
│   │   └── meta_alfabetizacao_municipio/
│   │
│   └── gold/
│       ├── dim_uf/
│       ├── dim_municipio/
│       ├── fact_alunos/
│       ├── gold_indicador_municipio/
│       ├── gold_indicador_uf/
│       ├── gold_indicador_brasil/
│       ├── gold_comparacao_metas_municipio/
│       ├── gold_comparacao_metas_uf/
│       ├── gold_comparacao_metas_brasil/
│       └── gold_evolucao_alfabetizacao/
│
├── reports/
│   ├── gold/
│   └── bigquery/
│       └── schemas/
│
└── src/
    └── gold/
        ├── config.py
        ├── build_gold.py
        ├── validate_gold.py
        └── publish_bigquery.py
```

A estrutura representa os caminhos utilizados pelos módulos. Os arquivos Parquet são organizados em diretórios por produto, podendo conter subdiretórios de particionamento por ano.

## 4. Configuração da camada Gold

Arquivo: `src/gold/config.py`

Centraliza os caminhos de entrada e saída, os arquivos Silver utilizados e o limite mínimo de correspondência dos relacionamentos.

### 4.1. Diretórios

| Configuração | Finalidade |
|---|---|
| `PROJECT_ROOT` | Diretório raiz do projeto |
| `SILVER_ROOT` | Localização dos dados Silver |
| `GOLD_ROOT` | Destino dos produtos Gold |
| `REPORTS_ROOT` | Diretório dos relatórios Gold |

### 4.2. Fontes de entrada

A camada Gold utiliza seis conjuntos de dados da Silver:

| Identificador | Arquivo de entrada |
|---|---|
| `alunos` | `dados_alunos/dados_alunos.csv` |
| `municipio` | `municipio/municipio.csv` |
| `uf` | `uf/uf.csv` |
| `meta_brasil` | `meta_alfabetizacao_brasil/meta_alfabetizacao_brasil.csv` |
| `meta_uf` | `meta_alfabetizacao_uf/meta_alfabetizacao_uf.csv` |
| `meta_municipio` | `meta_alfabetizacao_municipio/meta_alfabetizacao_municipio.csv` |

### 4.3. Limite de correspondência dos joins

```python
MIN_JOIN_MATCH_RATE = 0.95
```

O limite mínimo de correspondência é de 95%.

Nos relacionamentos configurados como bloqueantes, uma taxa inferior a esse limite interrompe a construção da camada Gold.

O objetivo é evitar a publicação de produtos analíticos com relacionamentos geográficos comprometidos.

### 4.4. Aliases de colunas

O arquivo também declara listas de aliases para conceitos como identificador municipal, código da UF, ano, presença e alfabetização.

Essas listas documentam possíveis nomes encontrados nas fontes. Entretanto, no código atual de construção, a função `resolve()` utiliza candidatos explicitamente informados em cada chamada, e não consulta diretamente o dicionário `ALIASES`.

A resolução exige exatamente uma coluna correspondente. Caso nenhuma ou mais de uma coluna candidata seja encontrada, o processamento gera um erro em vez de escolher uma coluna silenciosamente.

## 5. Construção da camada Gold

Arquivo: `src/gold/build_gold.py`

A função principal `build_gold()` executa a transformação dos arquivos Silver em dez produtos analíticos.

### 5.1. Leitura dos dados

O processamento utiliza DuckDB em memória para consultar os arquivos CSV da camada Silver.

A leitura é realizada por meio de `read_csv_auto`, com as seguintes características:

- Cabeçalho habilitado.
- Delimitador configurado como vírgula.
- Colunas inicialmente interpretadas como texto (`all_varchar=true`).
- Amostragem completa para identificação do esquema.
- Tratamento de valores nulos representados por campos vazios, espaços, `NULL`, `null`, `NA` e `N/A`.
- Erros de leitura não são ignorados.

Cada arquivo é registrado como uma view temporária no DuckDB.

O processamento também registra a quantidade de registros lidos e o tempo de execução de cada etapa.

### 5.2. Dimensões geográficas

**`dim_uf`**

Contém as 27 unidades federativas brasileiras, com:

- `codigo_uf`
- `nome_uf`

O relacionamento entre os códigos municipais e as UFs utiliza os dois primeiros dígitos do código IBGE do município.

**`dim_municipio`**

Consolida identificadores municipais encontrados nas tabelas de municípios e alunos.

Campos:

- `id_municipio`
- `nome_municipio`
- `codigo_uf`

Os identificadores são padronizados com sete dígitos, preservando zeros à esquerda.

O nome municipal é atualmente construído como:

```text
Município + identificador municipal
```

Portanto, o campo `nome_municipio` funciona como identificador descritivo provisório, não como nome oficial do município.

### 5.3. Controle de qualidade dos relacionamentos

A função `match_rate()` calcula a proporção de chaves encontradas no relacionamento entre duas fontes.

São registrados:

- Quantidade de registros com chave preenchida.
- Quantidade de registros correspondentes.
- Quantidade de registros sem correspondência.
- Taxa de correspondência.
- Limite mínimo exigido.
- Situação do relacionamento.

Os relacionamentos bloqueantes são:

| Relacionamento | Regra |
|---|---|
| Alunos → Município | Mínimo de 95% |
| Município → UF | Mínimo de 95% |

A função também verifica a existência de chaves duplicadas nas dimensões `dim_municipio` e `dim_uf`. A ocorrência de duplicidade interrompe a execução.

Os relacionamentos de cobertura entre dimensões e tabelas de metas são registrados como informativos (`blocking=False`). Uma taxa abaixo do limite gera situação de atenção, mas não interrompe a construção.

### 5.4. Fato de alunos

Produto: `fact_alunos`

Consolida os registros individuais dos alunos com padronização dos tipos de dados.

| Campo | Descrição |
|---|---|
| `ano` | Ano da avaliação |
| `id_municipio` | Identificador municipal |
| `id_escola` | Identificador da escola |
| `id_aluno` | Identificador do aluno |
| `presenca` | Indicador de presença |
| `alfabetizado` | Resultado de alfabetização |
| `proficiencia` | Proficiência do aluno |
| `peso_aluno` | Peso do aluno |

Os campos numéricos são convertidos utilizando `TRY_CAST`. Valores que não puderem ser convertidos são representados como nulos.

### 5.5. Indicadores de alfabetização

São construídos três níveis de agregação.

**`gold_indicador_municipio`**

Apresenta os resultados por município e ano:

- Alunos registrados.
- Alunos presentes.
- Alunos presentes com resultado válido.
- Alunos alfabetizados.
- Percentual de alfabetizados.

O percentual utiliza a seguinte regra:

```text
Alunos presentes e alfabetizados
--------------------------------- × 100
Alunos presentes com resultado válido
```

São considerados resultados válidos os valores `0` e `1` no campo `alfabetizado`, desde que o aluno esteja presente.

**`gold_indicador_uf`**

Consolida os indicadores municipais por UF e ano.

Os percentuais são recalculados utilizando a soma dos alunos alfabetizados dividida pela soma dos alunos presentes com resultado válido.

Isso evita que o indicador estadual seja calculado por média simples dos percentuais municipais.

**`gold_indicador_brasil`**

Consolida os indicadores municipais em nível nacional, mantendo a mesma metodologia de agregação ponderada.

O código da unidade geográfica é `BR`, com nome `Brasil`.

### 5.6. Tratamento das metas

O processamento utiliza as três fontes de metas:

- `silver_meta_municipio`
- `silver_meta_uf`
- `silver_meta_brasil`

A função interna `targets()` transforma as colunas anuais de metas em registros organizados por geografia e ano.

São identificadas automaticamente as colunas com o prefixo `meta_alfabetizacao_` seguido de um ano com quatro dígitos.

Para cada geografia e ano de referência, é selecionado o registro mais recente disponível.

São consideradas válidas metas numéricas entre 0 e 100.

O processamento também verifica conflitos: se houver mais de um percentual de meta diferente para a mesma geografia e ano, a construção é interrompida.

### 5.7. Comparação entre resultados e metas

São gerados três produtos:

| Produto | Granularidade |
|---|---|
| `gold_comparacao_metas_municipio` | Município e ano |
| `gold_comparacao_metas_uf` | UF e ano |
| `gold_comparacao_metas_brasil` | Brasil e ano |

Os produtos apresentam:

- Percentual de alfabetização.
- Meta percentual.
- Diferença em pontos percentuais.
- Indicador de atingimento da meta.

A diferença é calculada por:

```text
Percentual de alfabetização - Meta percentual
```

A coluna `atingiu_meta` recebe:

- `TRUE`: resultado igual ou superior à meta.
- `FALSE`: resultado inferior à meta.
- `NULL`: quando o indicador ou a meta não estão disponíveis.

A ausência de uma meta não é interpretada como descumprimento.

### 5.8. Evolução da alfabetização

Produto: `gold_evolucao_alfabetizacao`

Utiliza a função SQL `LAG()` para recuperar o percentual do ano anterior de cada município.

Campos:

- `ano`
- `id_municipio`
- `nome_municipio`
- `codigo_uf`
- `percentual_alfabetizados`
- `percentual_ano_anterior`
- `variacao_pontos_percentuais`

A variação é calculada pela diferença entre o percentual atual e o percentual do ano anterior.

No primeiro ano disponível de cada município, o percentual anterior e a variação permanecem nulos, pois não existe histórico anterior no conjunto de dados.

## 6. Auditoria de valores nulos

Durante a construção da Gold, o código realiza uma auditoria de nulos em colunas selecionadas dos produtos analíticos.

O relatório identifica:

- Tabela.
- Coluna.
- Total de registros.
- Quantidade de nulos.
- Percentual de nulos.
- Causa atribuída.

As causas são classificadas conforme a regra implementada:

| Causa | Interpretação |
|---|---|
| `ausencia_legitima_na_fonte` | Informação ausente na fonte original |
| `primeiro_ano_sem_historico` | Não existe ano anterior para comparação |
| `meta_nao_disponivel_na_fonte` | Meta não disponível |
| `dependente_de_meta_ou_indicador` | Campo depende de outra informação ausente |
| `indicador_sem_denominador_valido` | Não há denominador válido para calcular o indicador |
| `falha_de_enriquecimento_geografico` | Informação geográfica não foi enriquecida |
| `necessita_investigacao` | Situação não contemplada pelas classificações anteriores |

O relatório é salvo em:

```text
reports/gold/gold_null_audit_<run_id>.json
```

A auditoria registra os nulos encontrados, mas não elimina nem substitui automaticamente esses valores.

## 7. Geração e publicação dos arquivos Parquet

Os dez produtos são gravados em formato Parquet, utilizando compressão ZSTD.

As dimensões `dim_uf` e `dim_municipio` são gravadas sem particionamento por ano.

Os demais produtos são particionados pela coluna `ano`.

A construção utiliza um diretório temporário de staging. Após a gravação dos arquivos, o diretório Gold anterior é movido para backup e o staging é promovido para `data/gold`.

Caso a promoção falhe, o código tenta restaurar o backup anterior.

Após a substituição bem-sucedida, o backup é removido.

Esse mecanismo reduz o risco de deixar a camada Gold parcialmente atualizada durante uma construção.

### 7.1. Controle de recursos do DuckDB

A construção permite configurar o limite de memória e a quantidade de threads por variáveis de ambiente:

| Variável | Padrão |
|---|---|
| `GOLD_DUCKDB_MEMORY_LIMIT` | `2GB` |
| `GOLD_DUCKDB_THREADS` | `2` |

## 8. Métricas e monitoramento da construção

O módulo `build_gold.py` registra métricas por execução.

Cada execução recebe um identificador único (`run_id`) e registra:

- Horário de início e término em UTC.
- Status da execução.
- Duração total.
- Etapas realizadas.
- Quantidade de registros processados.
- Tempo de cada etapa.
- Taxas de correspondência dos joins.
- Quantidade de arquivos Parquet gerados.
- Tamanho dos arquivos.
- Limite de memória e quantidade de threads.
- Auditoria de nulos.

Os relatórios são gravados em:

```text
reports/gold/
├── gold_run_metrics.jsonl
├── gold_run_<run_id>.json
└── gold_null_audit_<run_id>.json
```

O arquivo JSONL mantém o histórico acumulado das execuções. O JSON individual registra os detalhes de uma execução específica.

Em caso de falha, o status é registrado como `erro`, a exceção é armazenada nas métricas e o erro é propagado.

## 9. Validação da camada Gold

Arquivo: `src/gold/validate_gold.py`

A função `validate_gold()` realiza uma validação estrutural dos produtos Gold gravados em Parquet.

### 9.1. Verificações realizadas

O módulo:

1. Localiza os diretórios de produtos dentro de `data/gold`.
2. Verifica se existem diretórios de produtos.
3. Verifica se cada diretório possui arquivos Parquet.
4. Tenta ler os arquivos utilizando DuckDB.
5. Conta os registros.
6. Identifica as colunas disponíveis.
7. Conta os arquivos Parquet.
8. Calcula o tamanho total dos arquivos.

Quando um diretório não contém arquivos Parquet ou ocorre erro na leitura, o produto é registrado como bloqueio.

### 9.2. Relatório de validação

O resultado é salvo em:

```text
reports/gold/gold_validation_latest.json
```

O relatório apresenta:

- Data e hora da execução em UTC.
- Status geral.
- Produtos com bloqueios.
- Quantidade de linhas por produto.
- Colunas identificadas.
- Quantidade de arquivos Parquet.
- Tamanho total dos arquivos.

A execução retorna:

- `ok`: quando todos os diretórios encontrados possuem arquivos legíveis.
- `erro`: quando existe pelo menos um bloqueio.

O script encerra com código de saída `1` quando a validação apresenta erro.

**Escopo da validação:** o módulo verifica a existência e a legibilidade estrutural dos arquivos Parquet. Ele não compara os dados com o esquema esperado, não verifica regras de negócio e não compara a contagem de registros com a execução anterior.

## 10. Publicação no Google BigQuery

Arquivo: `src/gold/publish_bigquery.py`

O módulo publica os dez produtos Gold no Google BigQuery, utilizando os arquivos Parquet produzidos pela construção da camada.

### 10.1. Configurações de publicação

As configurações são controladas por variáveis de ambiente:

| Variável | Padrão | Finalidade |
|---|---|---|
| `GCP_PROJECT_ID` | Sem padrão | Projeto Google Cloud |
| `BIGQUERY_DATASET` | `gold_alfabetizacao` | Dataset de destino |
| `BIGQUERY_LOCATION` | `US` | Localização do BigQuery |
| `BIGQUERY_WRITE_DISPOSITION` | `WRITE_TRUNCATE` | Comportamento de gravação |
| `BIGQUERY_PARTITION_BY_YEAR` | `true` | Habilita particionamento por ano |
| `GOLD_ROOT` | `data/gold` | Diretório de origem dos Parquet |

O identificador do projeto é obrigatório.

O módulo aceita três modalidades de gravação:

| Configuração | Comportamento |
|---|---|
| `WRITE_TRUNCATE` | Substitui os dados existentes |
| `WRITE_APPEND` | Acrescenta os dados |
| `WRITE_EMPTY` | Permite gravar somente se a tabela estiver vazia |

### 10.2. Identificação dos produtos

A lista `GOLD_PRODUCTS` define os dez produtos que serão publicados:

1. `dim_uf`
2. `dim_municipio`
3. `fact_alunos`
4. `gold_indicador_municipio`
5. `gold_indicador_uf`
6. `gold_indicador_brasil`
7. `gold_comparacao_metas_municipio`
8. `gold_comparacao_metas_uf`
9. `gold_comparacao_metas_brasil`
10. `gold_evolucao_alfabetizacao`

Cada produto corresponde a uma tabela no BigQuery.

### 10.3. Preparação dos arquivos

A função `parquet_paths()` localiza todos os arquivos Parquet de um produto.

A função `flatten_product()` utiliza DuckDB para:

- Ler os arquivos Parquet.
- Reconstruir o conjunto de dados, incluindo as informações de particionamento Hive.
- Unificar colunas pelo nome.
- Identificar o esquema.
- Contar os registros.
- Gerar um único arquivo Parquet temporário para publicação.

Produtos sem arquivos Parquet ou sem registros são bloqueados.

### 10.4. Conversão dos tipos de dados

A função `bq_type()` converte os tipos identificados pelo DuckDB para tipos compatíveis com o BigQuery.

| Tipo identificado | Tipo BigQuery |
|---|---|
| BOOL | BOOL |
| TIMESTAMP | TIMESTAMP |
| DATE | DATE |
| DECIMAL / NUMERIC | NUMERIC |
| DOUBLE / FLOAT / REAL | FLOAT64 |
| BIGINT / INTEGER / INT / UBIGINT | INT64 |
| BLOB | BYTES |
| Demais tipos | STRING |

Os campos identificadores são mantidos como texto, preservando zeros à esquerda.

Todos os campos do esquema publicado são configurados como `NULLABLE`.

### 10.5. Particionamento no BigQuery

Quando habilitado, o módulo utiliza particionamento por intervalo de valores na coluna `ano`.

A configuração é aplicada aos produtos a partir de `fact_alunos`, desde que a coluna `ano` esteja presente e seja identificada como inteira.

O intervalo configurado é:

```text
Início: 2000
Fim: 2035
Intervalo: 1 ano
```

As dimensões geográficas não são particionadas por ano.

### 10.6. Criação do dataset e carregamento

Antes da publicação, o módulo:

1. Cria um cliente BigQuery utilizando o projeto configurado.
2. Cria o dataset caso ainda não exista.
3. Define a localização do dataset.
4. Processa cada produto Gold.
5. Cria a tabela quando necessário.
6. Carrega os arquivos Parquet utilizando `load_table_from_file()`.
7. Aguarda a conclusão do job.
8. Consulta a tabela de destino.
9. Registra a quantidade de registros publicados.

Quando a modalidade de gravação não é `WRITE_APPEND`, a quantidade de registros no destino é comparada com a quantidade da origem. Uma divergência gera erro.

### 10.7. Verificação de tabelas existentes

A função `verificar_tabelas_bigquery()` consulta a existência das dez tabelas no BigQuery.

Ela retorna um dicionário indicando quais tabelas existem e quais não foram encontradas.

Essa função está implementada como recurso auxiliar; não é chamada automaticamente pelo fluxo `publish_all_gold()`.

## 11. Auditoria da publicação no BigQuery

Cada tabela publicada possui um registro com:

- Identificador da tabela.
- Identificador do job BigQuery.
- Quantidade de registros na origem.
- Quantidade de registros no destino.
- Esquema publicado.
- Duração da publicação.
- Quantidade de arquivos Parquet utilizados.
- Tamanho total dos arquivos de origem.
- Status da publicação.

Os esquemas são salvos em:

```text
reports/bigquery/schemas/
```

O histórico das execuções é registrado em:

```text
reports/bigquery/bigquery_publish_runs.jsonl
```

Cada execução também gera um relatório individual:

```text
reports/bigquery/bigquery_publish_<run_id>.json
```

O relatório contém o status geral, as tabelas processadas, os identificadores dos jobs e eventuais erros.

Se a publicação de uma tabela falhar, a exceção é propagada e a execução é registrada com status `error`.

## 12. Dependências

As principais bibliotecas utilizadas são:

```text
duckdb
google-cloud-bigquery
google-api-core
```

O projeto também utiliza módulos internos:

```python
from src.gold.config import ...
from src.monitoring.logging_config import configurar_logger
```

A autenticação no Google Cloud deve estar configurada para permitir a criação do dataset e o carregamento das tabelas.

Uma possibilidade é utilizar Application Default Credentials:

```bash
gcloud auth application-default login
```

A conta autenticada precisa ter permissões compatíveis com as operações realizadas no BigQuery, incluindo criação e carregamento de tabelas.

## 13. Execução

Os comandos abaixo pressupõem que os módulos estejam organizados nos caminhos apresentados e que a execução seja realizada na raiz do projeto.

### 13.1. Construir a camada Gold

```bash
python -m src.gold.build_gold
```

Resultado esperado: geração dos dez produtos Parquet em `data/gold` e dos relatórios em `reports/gold`.

### 13.2. Validar os arquivos Gold

```bash
python -m src.gold.validate_gold
```

Resultado esperado: geração ou atualização de `gold_validation_latest.json`.

### 13.3. Publicar no BigQuery

Configure as variáveis de ambiente necessárias:

```bash
GCP_PROJECT_ID=seu-projeto
BIGQUERY_DATASET=gold_alfabetizacao
BIGQUERY_LOCATION=US
BIGQUERY_WRITE_DISPOSITION=WRITE_TRUNCATE
BIGQUERY_PARTITION_BY_YEAR=true
```

No Windows PowerShell:

```powershell
$env:GCP_PROJECT_ID="seu-projeto"
$env:BIGQUERY_DATASET="gold_alfabetizacao"
$env:BIGQUERY_LOCATION="US"
$env:BIGQUERY_WRITE_DISPOSITION="WRITE_TRUNCATE"
$env:BIGQUERY_PARTITION_BY_YEAR="true"
```

Execute:

```bash
python -m src.gold.publish_bigquery
```

### 13.4. Fluxo completo

A sequência de execução é:

```text
1. Construir Gold
       |
       v
2. Validar Parquet
       |
       v
3. Publicar no BigQuery
       |
       v
4. Consultar tabelas no BigQuery
       |
       v
5. Consumir os dados em ferramentas analíticas
```

A publicação deve ocorrer após a construção e a validação dos arquivos Gold.

Os módulos são executáveis individualmente. O código apresentado não implementa, por si só, um orquestrador que execute automaticamente as três etapas em sequência.

## 14. Produtos analíticos disponibilizados

| Produto | Finalidade |
|---|---|
| `dim_uf` | Dimensão geográfica das unidades federativas |
| `dim_municipio` | Dimensão geográfica dos municípios |
| `fact_alunos` | Registros individuais dos alunos |
| `gold_indicador_municipio` | Indicadores de alfabetização por município |
| `gold_indicador_uf` | Indicadores de alfabetização por UF |
| `gold_indicador_brasil` | Indicadores nacionais de alfabetização |
| `gold_comparacao_metas_municipio` | Comparação municipal entre resultado e meta |
| `gold_comparacao_metas_uf` | Comparação estadual entre resultado e meta |
| `gold_comparacao_metas_brasil` | Comparação nacional entre resultado e meta |
| `gold_evolucao_alfabetizacao` | Evolução anual dos indicadores municipais |

Esses produtos permitem análises de desempenho da alfabetização em diferentes níveis geográficos, comparação com metas e acompanhamento da evolução temporal.

## 15. Limitações e pontos de atenção

As seguintes características devem ser consideradas ao utilizar a implementação:

1. **Nomes municipais:** `dim_municipio.nome_municipio` é gerado a partir do código IBGE, não sendo recuperado o nome oficial do município.
2. **Resolução de colunas:** a função `resolve()` utiliza candidatos definidos nas chamadas do código. O dicionário `ALIASES` da configuração ainda não é integrado automaticamente à resolução.
3. **Cobertura dos joins:** os relacionamentos entre alunos e municípios e entre municípios e UFs são bloqueantes. Os relacionamentos com as fontes de metas são informativos.
4. **Auditoria de nulos:** a classificação das causas é baseada em regras predefinidas. Ela não comprova automaticamente a causa real de cada ausência.
5. **Validação estrutural:** `validate_gold.py` verifica existência e legibilidade dos Parquet, mas não executa novamente todas as regras de negócio da construção.
6. **Publicação incremental:** `WRITE_APPEND` acrescenta registros sem implementar deduplicação ou controle de atualização incremental. Reexecuções podem duplicar dados.
7. **Conferência de registros:** a comparação de contagem entre origem e destino é realizada quando a modalidade de gravação não é `WRITE_APPEND`.
8. **Particionamento:** o particionamento no BigQuery depende da presença da coluna `ano` com tipo inteiro.
9. **Publicação parcial:** se uma tabela falhar durante a publicação, as tabelas carregadas anteriormente não são revertidas automaticamente.
10. **Esquema:** o esquema é inferido dos Parquet e registrado em arquivos JSON; não há comparação automática com um contrato de esquema previamente definido.
11. **Histórico de publicação:** os relatórios registram as execuções, mas não implementam, por si só, alertas automáticos ou monitoramento externo.

## 16. Resultado esperado

Ao final do processamento, a camada Gold disponibiliza dez produtos analíticos em Parquet e, após a publicação, dez tabelas no BigQuery.

A implementação contempla:

- Integração de seis conjuntos de dados Silver.
- Construção de dimensões geográficas.
- Consolidação dos registros individuais dos alunos.
- Cálculo de indicadores municipais, estaduais e nacionais.
- Comparação de resultados com metas de alfabetização.
- Análise de evolução temporal.
- Verificação de integridade dos relacionamentos.
- Auditoria de valores nulos.
- Armazenamento em Parquet com compressão ZSTD.
- Validação estrutural dos arquivos.
- Publicação no Google BigQuery.
- Registro de métricas e auditorias das execuções.

A camada Gold constitui, assim, a camada de disponibilização analítica da arquitetura Medallion, organizando os dados tratados em produtos destinados à consulta, exploração e construção de dashboards.