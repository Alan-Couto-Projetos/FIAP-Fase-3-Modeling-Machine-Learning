# Silver — Transformação e Padronização dos Dados

## 1. Visão geral

A camada **Silver** é responsável por transformar, padronizar e validar os dados provenientes da camada Bronze da arquitetura Medallion.

Seu objetivo é disponibilizar conjuntos de dados estruturados, com tipos de dados adequados, nomes de colunas padronizados e verificações de consistência, preparando as informações para utilização na camada Gold.

O processamento é realizado com **DuckDB**, permitindo executar transformações SQL diretamente sobre os arquivos CSV, sem a necessidade de carregar integralmente os dados em DataFrames do Pandas.

A implementação contempla três módulos principais:

| Módulo | Responsabilidade |
|---|---|
| `common.py` | Centralizar configurações, caminhos, funções auxiliares e metadados dos datasets |
| `transform_bronze_to_silver.py` | Localizar, transformar, validar e publicar os arquivos na Silver |
| `validate_silver.py` | Verificar a qualidade estrutural e os domínios de valores dos arquivos Silver |

O processo segue o princípio de publicação controlada: um arquivo candidato é produzido e validado antes de substituir a versão definitiva da Silver.

## 2. Arquitetura e organização

A camada Silver utiliza os arquivos da Bronze como fonte e disponibiliza os resultados em uma estrutura organizada por dataset.

```text
fase_2/
│
├── data/
│   ├── bronze/
│   │   ├── dados_alunos/
│   │   ├── municipio/
│   │   ├── uf/
│   │   ├── meta_alfabetizacao_brasil/
│   │   ├── meta_alfabetizacao_uf/
│   │   └── meta_alfabetizacao_municipio/
│   │
│   └── silver/
│       ├── dados_alunos/
│       │   └── dados_alunos.csv
│       ├── municipio/
│       │   └── municipio.csv
│       ├── uf/
│       │   └── uf.csv
│       ├── meta_alfabetizacao_brasil/
│       │   └── meta_alfabetizacao_brasil.csv
│       ├── meta_alfabetizacao_uf/
│       │   └── meta_alfabetizacao_uf.csv
│       └── meta_alfabetizacao_municipio/
│           └── meta_alfabetizacao_municipio.csv
│
├── reports/
│   └── silver/
│       ├── duckdb_tmp/
│       ├── silver_run_summary.json
│       ├── silver_validation_summary.json
│       └── [relatórios individuais por dataset]
│
└── src/
    └── silver/
        ├── common.py
        ├── transform_bronze_to_silver.py
        └── validate_silver.py
```

Cada dataset possui seu próprio diretório na Silver e um arquivo CSV padronizado com o nome do conjunto de dados.

Os arquivos temporários utilizados durante a validação e o processamento do DuckDB são direcionados para `reports/silver/duckdb_tmp/`.

## 3. Datasets contemplados

O módulo `common.py` centraliza as configurações dos seis datasets utilizados no projeto.

| Dataset | Principais campos e tratamentos |
|---|---|
| `dados_alunos` | Identificadores, ano, série, rede, presença, alfabetização, proficiência e peso do aluno |
| `meta_alfabetizacao_brasil` | Ano, rede, taxa de alfabetização, participação e metas anuais |
| `meta_alfabetizacao_municipio` | Ano, município, rede, taxa de alfabetização, participação e metas |
| `meta_alfabetizacao_uf` | Ano, UF, rede, taxa de alfabetização, participação e metas |
| `municipio` | Ano, município, série, rede, taxa de alfabetização, média de Português e proporções por nível |
| `uf` | Ano, UF, série, rede, taxa de alfabetização, média de Português e proporções por nível |

Para cada dataset, são definidos:

- Padrões de nomes de arquivos aceitos.
- Colunas obrigatórias.
- Colunas identificadoras.
- Colunas inteiras.
- Colunas numéricas.
- Colunas binárias.
- Colunas percentuais.
- Faixas esperadas, quando configuradas.
- Candidatos a chaves de identificação.

Essas configurações orientam as transformações e validações executadas nos arquivos.

## 4. Módulo common.py

O módulo `common.py` centraliza os recursos compartilhados pelos demais componentes da camada Silver.

### 4.1. Gerenciamento de caminhos

Define os diretórios principais:

```python
PROJECT_ROOT = Path(__file__).resolve().parents[2]

BRONZE_ROOT = PROJECT_ROOT / "data" / "bronze"
SILVER_ROOT = PROJECT_ROOT / "data" / "silver"
REPORTS_ROOT = PROJECT_ROOT / "reports" / "silver"
```

Isso permite manter os caminhos independentes do diretório de execução do terminal.

### 4.2. Configuração dos datasets

A variável `DATASETS` reúne os parâmetros necessários para processar cada conjunto de dados.

Entre as configurações estão:

- `filename_patterns`: nomes de arquivos reconhecidos na Bronze.
- `required`: campos obrigatórios.
- `id_columns`: identificadores que devem preservar seus valores como texto.
- `integer_columns`: campos que devem ser convertidos para números inteiros.
- `numeric_columns`: campos que devem ser convertidos para números.
- `binary_columns`: campos com domínio binário.
- `percentage_columns`: campos percentuais, limitados entre 0 e 100 nas verificações.
- `expected_ranges`: faixas esperadas declaradas na configuração.
- `key_candidates`: possíveis combinações de chaves dos datasets.

### 4.3. Normalização dos nomes de colunas

A função `normalize_column_names()`:

1. Remove espaços externos.
2. Converte os nomes para letras minúsculas.
3. Substitui caracteres não alfanuméricos por `_`.
4. Remove underscores repetidos.
5. Remove underscores das extremidades.
6. Identifica nomes duplicados após a normalização.

Exemplo:

| Nome original | Nome normalizado |
|---|---|
| `ID Município` | `id_município` |
| `Taxa Alfabetização` | `taxa_alfabetização` |
| `Média Português` | `média_português` |

A implementação também possui funções auxiliares para limpeza de valores textuais, conversão numérica e identificação de arquivos.

### 4.4. Localização dos arquivos Bronze

A função `find_dataset_files()` procura os arquivos correspondentes aos padrões definidos em `DATASETS`.

Quando existem múltiplos arquivos para o mesmo dataset, seleciona o mais recente com base no horário de modificação do arquivo (`mtime`).

Dessa forma, o processo utiliza automaticamente um arquivo de origem para cada dataset encontrado.

### 4.5. Identificação e rastreabilidade

A função `sha256_file()` calcula o hash SHA-256 do arquivo de origem.

Esse identificador é registrado nos relatórios da transformação, permitindo identificar a versão exata do arquivo Bronze utilizado.

A função `now_utc()` registra a data e hora da execução em UTC.

A função `write_json()` centraliza a gravação dos relatórios, utilizando um arquivo temporário e substituição ao final da escrita para reduzir o risco de relatórios parcialmente gravados.

## 5. Transformação Bronze para Silver

O processamento principal é realizado por `transform_bronze_to_silver.py`.

O fluxo é dividido em etapas.

### 5.1. Localização e seleção da origem

O módulo utiliza `find_dataset_files()` para localizar os arquivos CSV dos seis datasets configurados.

A seleção considera os padrões de nomes definidos no `common.py`.

O processamento individual é realizado pela função:

```python
transform_dataset(dataset, source_path)
```

Antes de iniciar, o módulo verifica se:

- O dataset está configurado.
- O caminho do arquivo pertence à camada Bronze.
- O arquivo de origem existe.

Essa verificação impede que eventos ou chamadas externas utilizem arquivos fora do diretório autorizado da Bronze.

### 5.2. Configuração do DuckDB

O processamento utiliza uma conexão em memória:

```python
conn = duckdb.connect(database=":memory:")
```

Os limites definidos são:

| Parâmetro | Configuração |
|---|---|
| Motor | DuckDB |
| Banco | Em memória |
| Limite de memória | 1 GB |
| Threads | 2 |
| Diretório temporário | `reports/silver/duckdb_tmp/` |

O DuckDB utiliza SQL para leitura, transformação e exportação dos dados.

### 5.3. Leitura da Bronze

O arquivo CSV é carregado por meio de `read_csv_auto()`.

A leitura utiliza:

- Cabeçalho habilitado.
- Delimitador vírgula.
- Todas as colunas inicialmente como texto.
- Amostra de até 20.000 linhas para inferência.
- Tratamento de valores nulos configurados.
- Erros de leitura não ignorados.

A leitura inicial como texto permite controlar explicitamente a conversão de cada coluna conforme as configurações do dataset.

### 5.4. Padronização dos nomes

Os nomes das colunas são convertidos para letras minúsculas e `snake_case`.

Antes de continuar, o módulo verifica se a normalização produziu nomes duplicados.

Se houver duplicidade, a transformação é interrompida para evitar ambiguidades nas operações SQL.

### 5.5. Verificação de colunas obrigatórias

O módulo compara as colunas encontradas no arquivo de origem com a lista `required` do dataset.

Se uma coluna obrigatória estiver ausente, a transformação é interrompida e o problema é registrado no relatório.

Essa etapa garante que os arquivos tenham a estrutura mínima esperada antes da conversão dos tipos.

### 5.6. Conversão e padronização dos tipos

A transformação utiliza as categorias definidas em `DATASETS`.

| Categoria | Tratamento |
|---|---|
| Identificadores | Mantidos como texto, removendo espaços externos |
| Strings | Mantidas como texto, removendo espaços externos |
| UF | Padronizada para letras maiúsculas em `sigla_uf` |
| Inteiros | Convertidos para `BIGINT` |
| Binários | Convertidos para `BIGINT` |
| Numéricos | Convertidos para `DOUBLE` |
| Percentuais | Convertidos para `DOUBLE` |
| Demais colunas | Mantidas como texto, com espaços externos removidos |

A conversão utiliza `TRY_CAST`, permitindo identificar valores que não podem ser convertidos sem interromper imediatamente a consulta.

Valores vazios e determinados marcadores de ausência são tratados como nulos.

Os identificadores permanecem como texto para preservar informações como zeros à esquerda.

### 5.7. Verificações durante a transformação

Após a padronização, o módulo realiza verificações adicionais.

**Conversões numéricas**

Identifica valores preenchidos na origem que se tornam nulos após a tentativa de conversão numérica.

**Valores inteiros**

Verifica se os valores das colunas inteiras são efetivamente números inteiros.

**Domínio binário**

Verifica se as colunas binárias contêm somente:

```text
0 ou 1
```

**Percentuais**

Verifica se os valores percentuais estão no intervalo:

```text
0 a 100
```

**Faixas configuradas**

Permite verificar limites mínimos e máximos definidos em `ranges` para cada dataset.

Quando são encontradas violações, elas são registradas em `transform_issues` e impedem a publicação do candidato.

### 5.8. Geração do arquivo candidato

O resultado da transformação é exportado para um arquivo temporário exclusivo:

```text
data/silver/<dataset>/.<dataset>.<uuid>.candidate.csv
```

A utilização de um identificador UUID evita colisões entre arquivos temporários de execuções concorrentes.

O arquivo candidato ainda não substitui a versão definitiva da Silver.

## 6. Validação da Silver

Após a transformação, o módulo `validate_silver.py` verifica o arquivo candidato.

A função principal é:

```python
validate_dataset(dataset, path=candidate_path)
```

O parâmetro `path` permite validar exatamente o arquivo temporário produzido pela transformação, antes de sua publicação.

### 6.1. Verificação estrutural

O módulo verifica:

- Existência do arquivo.
- Possibilidade de leitura pelo DuckDB.
- Nomes de colunas duplicados após normalização.
- Presença das colunas obrigatórias.
- Quantidade de registros.
- Quantidade de colunas.
- Quantidade de valores nulos por coluna.

### 6.2. Validação de percentuais

Para as colunas configuradas em `percentage_columns`, verifica se os valores são numéricos e estão entre 0 e 100.

Valores preenchidos que não podem ser convertidos ou que estão fora do intervalo são registrados como problemas.

### 6.3. Validação binária

Para as colunas definidas em `binary_columns`, verifica se os valores preenchidos correspondem exclusivamente a 0 ou 1.

### 6.4. Validação de faixas

O módulo suporta limites mínimos e máximos por coluna, definidos em `ranges`.

Os valores preenchidos são verificados contra esses limites.

### 6.5. Tratamento dos valores nulos

O módulo contabiliza os valores nulos por coluna e registra essas informações no relatório.

Entretanto, a presença de nulos, isoladamente, não gera um problema bloqueante.

Essa decisão considera que determinados campos podem apresentar ausência legítima de informação na fonte, como `proficiencia` e `peso_aluno`.

A obrigatoriedade de preenchimento deve ser definida conforme o significado de cada campo.

### 6.6. Resultado da validação

O módulo utiliza os seguintes status:

| Status | Significado |
|---|---|
| `ok` | Nenhum problema identificado pelas regras implementadas |
| `atencao` | Foram encontrados problemas de estrutura ou domínio |
| `erro` | Ocorreu uma falha que impediu a validação |

É importante observar que o status `ok` não representa garantia de unicidade global ou integridade referencial. Essas verificações não estão implementadas nesse módulo.

## 7. Publicação controlada

Um dos principais mecanismos da camada Silver é a separação entre transformação, validação e publicação.

O processo segue esta sequência:

1. Leitura do arquivo Bronze.
2. Padronização dos nomes e tipos.
3. Aplicação das verificações durante a transformação.
4. Exportação para um arquivo candidato.
5. Validação independente do candidato.
6. Consolidação dos problemas encontrados.
7. Publicação somente quando não existem problemas bloqueantes.

Se a transformação ou validação encontrar problemas, o candidato é rejeitado.

Nesse caso:

- O relatório registra o motivo da rejeição.
- O campo `publicado` recebe `false`.
- O arquivo Silver anteriormente publicado, caso exista, é preservado.
- O arquivo candidato é removido ao final da execução.

Quando todas as verificações passam, a publicação acontece por meio de:

```python
candidate_path.replace(target_path)
```

A substituição é realizada no mesmo sistema de arquivos, utilizando a operação de renomeação/substituição do caminho.

Isso evita expor um arquivo parcialmente escrito como versão definitiva da Silver.

## 8. Relatórios e observabilidade

Os relatórios da camada Silver são armazenados em:

```text
reports/silver/
```

### 8.1. Relatórios individuais de transformação

Para cada dataset processado, é gerado:

```text
<dataset>_silver_report.json
```

Exemplos:

```text
dados_alunos_silver_report.json
municipio_silver_report.json
uf_silver_report.json
```

Esses relatórios registram informações como:

- Nome do dataset.
- Status do processamento.
- Motor utilizado.
- Data e hora em UTC.
- Caminho do arquivo de origem.
- Hash SHA-256 da origem.
- Caminho do arquivo de destino.
- Quantidade de linhas.
- Problemas encontrados.
- Resultado da validação.
- Indicador de publicação.
- Configurações de memória e threads, quando a publicação é bem-sucedida.

Quando o candidato é rejeitado, o relatório registra que o arquivo anterior foi preservado.

### 8.2. Resumo da execução de transformação

Arquivo:

```text
silver_run_summary.json
```

Consolida os resultados dos datasets processados pela função `main()`.

Apresenta:

- Data e hora da execução.
- Quantidade total de datasets.
- Resultado individual de cada dataset.
- Quantidade de datasets com erro.

A execução retorna código de saída `1` quando algum dataset não apresenta status `ok`; caso contrário, retorna `0`.

### 8.3. Relatórios individuais de validação

Para cada dataset validado, é gerado:

```text
<dataset>_validation_report.json
```

Os relatórios incluem:

- Status da validação.
- Motor de processamento.
- Data e hora em UTC.
- Caminho do arquivo.
- Quantidade de linhas.
- Quantidade de colunas.
- Nulos por coluna.
- Problemas identificados.
- Regras contempladas e verificações não realizadas.

### 8.4. Resumo da validação

Arquivo:

```text
silver_validation_summary.json
```

Consolida os resultados da validação independente dos arquivos existentes na Silver.

O resumo apresenta a quantidade total de datasets e quantos receberam status diferente de `ok`.

## 9. Execução

Os comandos devem ser executados a partir da raiz do projeto `fase_2`.

### 9.1. Transformar Bronze para Silver

```bash
python -m src.silver.transform_bronze_to_silver
```

Esse comando:

1. Localiza os arquivos Bronze.
2. Processa os datasets configurados.
3. Gera os arquivos candidatos.
4. Executa as validações.
5. Publica os candidatos aprovados.
6. Gera os relatórios individuais e o resumo da execução.

### 9.2. Validar os arquivos Silver existentes

```bash
python -m src.silver.validate_silver
```

Esse comando executa as verificações nos arquivos definitivos já existentes na Silver e gera os relatórios individuais e consolidados.

A validação independente não realiza uma nova transformação da Bronze.

## 10. Tratamento de falhas

A implementação contempla mecanismos para evitar a publicação de dados inconsistentes.

| Situação | Comportamento |
|---|---|
| Dataset não configurado | Interrompe o processamento individual |
| Arquivo Bronze inexistente | Registra erro |
| Arquivo fora da pasta Bronze | Rejeita a origem |
| Coluna obrigatória ausente | Rejeita a transformação |
| Colunas duplicadas após normalização | Rejeita a transformação |
| Conversão numérica inválida | Registra problema e rejeita o candidato |
| Valor binário diferente de 0 ou 1 | Registra problema e rejeita o candidato |
| Percentual fora de 0 a 100 | Registra problema e rejeita o candidato |
| Falha na validação | Rejeita o candidato |
| Candidato aprovado | Publica o arquivo na Silver |

As exceções são registradas nos logs e nos relatórios de execução.

O tratamento de falhas preserva a versão anteriormente publicada quando uma nova transformação não passa pelas verificações.

## 11. Limitações e pontos de evolução

A implementação atual contempla a transformação e validação dos seis datasets, mas existem aspectos que devem ser considerados na avaliação da qualidade e da maturidade da camada.

### 11.1. Unicidade das chaves

O `common.py` define `key_candidates` para os datasets, mas os módulos apresentados ainda não utilizam essas configurações para verificar a unicidade global das chaves.

O relatório da transformação registra explicitamente:

```json
{
  "duplicatas": {
    "status": "nao_verificadas"
  }
}
```

Portanto, a ausência de duplicatas não deve ser presumida.

Uma evolução é implementar a validação das chaves candidatas, considerando as combinações de campos definidas para cada dataset.

### 11.2. Integridade referencial

A implementação apresentada não executa joins entre os datasets para verificar integridade referencial.

As chaves estrangeiras e os relacionamentos são identificados no relatório como não verificados.

Uma evolução é implementar verificações de correspondência entre os identificadores de municípios e UFs, incluindo métricas de correspondência e limites mínimos configuráveis.

### 11.3. Configuração de faixas numéricas

O `common.py` apresenta a configuração `expected_ranges`, enquanto os módulos de transformação e validação consultam a chave `ranges`.

É necessário padronizar essas configurações para garantir que as faixas declaradas sejam efetivamente aplicadas.

Até essa adequação, não se deve considerar que todas as faixas de `expected_ranges` estejam sendo verificadas.

### 11.4. Formato de origem

A leitura dos arquivos utiliza o delimitador vírgula explicitamente.

Portanto, embora a camada Bronze possa conter CSVs com outros delimitadores, os arquivos utilizados pela Silver precisam estar compatíveis com essa configuração ou a leitura deverá ser adaptada.

### 11.5. Valores nulos

A implementação contabiliza nulos, mas não define uma política universal de rejeição por coluna.

Uma evolução é estabelecer regras específicas para os campos obrigatórios e opcionais de cada dataset, considerando as características da fonte de dados.

### 11.6. Seleção do arquivo de origem

A seleção do arquivo mais recente utiliza a data de modificação do sistema de arquivos.

Esse critério não equivale necessariamente à data de ingestão ou à data de referência dos dados.

Uma evolução é integrar a seleção aos metadados de ingestão e ao controle de versões da Bronze.

### 11.7. Processamento incremental

A implementação apresentada processa o arquivo selecionado para cada dataset, não demonstrando uma estratégia de transformação incremental por registros ou partições.

Uma evolução é implementar controle de versões, processamento por partição e identificação de alterações na origem.

### 11.8. Integração com a camada Gold

A Silver disponibiliza arquivos padronizados para consumo analítico, mas os códigos apresentados não demonstram a execução de joins, agregações analíticas ou construção de indicadores finais.

Essas operações pertencem ao processamento da camada Gold.

## 12. Resultado esperado

Ao final do processamento, a camada Silver disponibiliza os seis datasets em uma estrutura padronizada, com:

- Nomes de colunas normalizados.
- Identificadores preservados como texto.
- Tipos numéricos convertidos conforme a configuração.
- Campos binários e percentuais verificados.
- Colunas obrigatórias verificadas.
- Valores nulos contabilizados.
- Relatórios individuais e consolidados.
- Hash SHA-256 da origem.
- Publicação controlada dos arquivos aprovados.

A camada Silver funciona como etapa intermediária de padronização e controle da qualidade, preparando os dados para as integrações, agregações e indicadores analíticos que serão desenvolvidos na camada Gold.