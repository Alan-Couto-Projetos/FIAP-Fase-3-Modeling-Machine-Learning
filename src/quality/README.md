# Quality — Validação e Monitoramento da Qualidade dos Dados

## 1. Visão geral

A camada **Quality** é responsável por avaliar a qualidade estrutural, a consistência e a integridade dos arquivos CSV armazenados na camada Bronze da arquitetura Medallion.

O processo percorre os arquivos disponíveis em `data/bronze`, executa verificações específicas e registra os resultados em relatórios JSON na pasta `reports`.

O objetivo é identificar problemas que possam comprometer as etapas posteriores de transformação e disponibilização dos dados, fornecendo informações para análise e correção.

A implementação contempla seis módulos:

| Módulo | Responsabilidade |
|---|---|
| `validate_structure.py` | Verificar a estrutura e a integridade básica dos CSVs |
| `perfil_coluna.py` | Gerar perfil estatístico básico das colunas |
| `validate_null.py` | Identificar e contabilizar valores nulos |
| `validate_duplicated.py` | Identificar registros duplicados |
| `validate_relationship.py` | Verificar relacionamentos entre datasets |
| `validate_rules_bussiness.py` | Aplicar regras de negócio configuráveis |

## 2. Estrutura do projeto

A organização da camada segue a seguinte estrutura:

```text
fase_2/
│
├── data/
│   └── bronze/
│       ├── dados_alunos/
│       ├── municipio/
│       ├── uf/
│       ├── meta_alfabetizacao_brasil/
│       ├── meta_alfabetizacao_uf/
│       └── meta_alfabetizacao_municipio/
│
├── reports/
│   ├── estrutura_report.json
│   ├── perfil_colunas.json
│   ├── nulos_report.json
│   ├── duplicidades_report.json
│   ├── relacionamentos_report.json
│   └── regras_negocio_report.json
│
├── src/
│   ├── quality/
│   │   ├── validate_structure.py
│   │   ├── perfil_coluna.py
│   │   ├── validate_null.py
│   │   ├── validate_duplicated.py
│   │   ├── validate_relationship.py
│   │   └── validate_rules_bussiness.py
│   │
│   └── monitoring/
│       └── logging_config.py
│
└── README.md
```

Os arquivos CSV são identificados recursivamente dentro de `data/bronze`, permitindo trabalhar com diretórios organizados por dataset e data de ingestão.

## 3. Funcionamento das validações

### 3.1. Validação estrutural — `validate_structure.py`

Verifica a integridade estrutural dos arquivos CSV antes de sua utilização nas etapas seguintes.

**Verificações realizadas:**

- Existência do arquivo e confirmação de que o caminho corresponde a um arquivo.
- Identificação do tamanho em bytes.
- Detecção da codificação, testando `UTF-8-SIG` e `CP1252`.
- Identificação do delimitador entre vírgula, ponto e vírgula, tabulação e pipe.
- Verificação da existência do cabeçalho.
- Identificação de nomes de colunas vazios.
- Identificação de nomes de colunas duplicados, desconsiderando diferenças de maiúsculas, minúsculas e espaços externos.
- Verificação da quantidade de campos de cada registro em relação ao cabeçalho.
- Identificação de linhas vazias.
- Identificação de arquivos sem registros de dados.

O módulo percorre todas as linhas dos arquivos e registra exemplos de até dez linhas com quantidade incorreta de campos.

**Critério de classificação:**

| Status | Condição |
|---|---|
| `aprovado` | Nenhum erro estrutural identificado |
| `reprovado` | Arquivo ausente, vazio, sem cabeçalho, com problemas de codificação, colunas inválidas ou registros com quantidade incorreta de campos |

Linhas vazias e arquivos que possuem cabeçalho, mas não possuem registros, geram avisos. Isoladamente, esses avisos não alteram o status para reprovado.

**Relatório gerado:** `reports/estrutura_report.json`

O relatório registra o resumo da execução, os arquivos analisados, as estatísticas estruturais, os erros, os avisos e os exemplos de registros com problemas.

### 3.2. Perfil das colunas — `perfil_coluna.py`

Gera um perfil básico dos dados presentes em cada coluna dos arquivos CSV da Bronze.

O módulo identifica automaticamente:

- Codificação do arquivo (`UTF-8-SIG` ou `CP1252`).
- Delimitador do CSV.
- Quantidade total de registros.
- Nome das colunas.
- Quantidade de valores nulos por coluna.
- Quantidade de valores preenchidos por coluna.
- Até cinco exemplos distintos de valores preenchidos por coluna.

São considerados nulos os seguintes valores:

```python
NULOS = {
    "",
    "null",
    "none",
    "nan",
    "n/a",
    "na",
    "nat"
}
```

A comparação não diferencia letras maiúsculas e minúsculas e remove espaços externos dos valores antes da classificação.

O módulo utiliza `csv.DictReader` e contadores para processar os registros, sem carregar todo o conteúdo do CSV em uma estrutura de dados na memória.

Caso não consiga processar um arquivo, registra a mensagem de erro correspondente e continua a análise dos demais arquivos.

**Relatório gerado:** `reports/perfil_colunas.json`

O relatório apresenta o perfil individual de cada arquivo. Diferentemente das outras validações, esse módulo não atribui status de aprovação ou reprovação.

### 3.3. Validação de valores nulos — `validate_null.py`

Identifica valores ausentes nos arquivos CSV e calcula sua distribuição por coluna.

São considerados nulos:

```python
VALORES_NULOS = {
    "",
    "null",
    "none",
    "nan",
    "n/a",
    "na",
    "nat"
}
```

**Indicadores calculados:**

- Quantidade de registros.
- Quantidade de colunas.
- Total de valores nulos.
- Quantidade de colunas que possuem nulos.
- Quantidade de linhas com pelo menos um valor nulo.
- Percentual de nulos por coluna.
- Linhas de exemplo em que foram encontrados valores nulos.

O módulo permite configurar colunas obrigatórias por dataset por meio de `COLUNAS_OBRIGATORIAS`.

**Critério de classificação:**

| Status | Condição |
|---|---|
| `aprovado` | Nenhum valor nulo identificado e nenhum erro |
| `atencao` | Existem valores nulos apenas em colunas não obrigatórias |
| `reprovado` | Existem valores nulos em colunas obrigatórias ou ocorreu um erro durante a validação |

Nulos em colunas opcionais não provocam reprovação automaticamente. Isso permite distinguir ausência de informação de uma violação de requisito obrigatório.

**Relatório gerado:** `reports/nulos_report.json`

O relatório contém a data de execução, o resumo dos arquivos aprovados, com atenção e reprovados, além das estatísticas detalhadas por arquivo e coluna.

**Observação:** no código atual, `COLUNAS_OBRIGATORIAS` está vazio. Portanto, a classificação de nulos em colunas obrigatórias somente será aplicada após a configuração das colunas correspondentes.

### 3.4. Validação de duplicidades — `validate_duplicated.py`

Identifica registros repetidos nos arquivos CSV da Bronze.

A implementação utiliza hash SHA-256 para identificar duplicidades, evitando comparar diretamente registros extensos durante a busca.

O processo contempla:

1. Identificação da codificação e do delimitador.
2. Leitura e validação do cabeçalho.
3. Normalização dos valores, removendo espaços externos.
4. Geração de hash para cada registro ou chave configurada.
5. Identificação de ocorrências repetidas.
6. Consolidação das estatísticas e exemplos.

Existem dois métodos de identificação:

**Duplicidade de linhas completas**

Quando não existem chaves de negócio configuradas, o módulo considera duplicados os registros que possuem todos os campos iguais após a remoção dos espaços externos.

**Duplicidade por chave de negócio**

Quando existem chaves configuradas para determinado dataset, somente os valores dessas colunas são utilizados para identificar repetições.

A configuração é realizada por meio de:

```python
CHAVES_DUPLICIDADE = {}
```

Chaves de negócio vazias não são utilizadas para declarar duplicidade.

**Indicadores calculados:**

- Quantidade de registros.
- Quantidade de registros únicos.
- Quantidade de registros duplicados.
- Quantidade de grupos duplicados.
- Percentual de registros duplicados.
- Exemplos de duplicidades, limitados a dez ocorrências.

**Critério de classificação:**

| Status | Condição |
|---|---|
| `aprovado` | Nenhuma duplicidade ou erro identificado |
| `atencao` | Foram encontrados registros duplicados |
| `reprovado` | Arquivo ausente, vazio, cabeçalho inválido, erro de leitura ou outra falha impeditiva |

A presença de duplicidades gera atenção, mas não reprova automaticamente o arquivo.

**Relatório gerado:** `reports/duplicidades_report.json`

O relatório apresenta os resultados individuais, estatísticas consolidadas e exemplos de registros repetidos.

**Observação:** no código atual, `CHAVES_DUPLICIDADE` está vazio. Assim, a identificação é realizada por linhas completas, não por chaves de negócio específicas.

### 3.5. Validação de relacionamentos — `validate_relationship.py`

Verifica a integridade referencial entre datasets da camada Bronze.

A validação utiliza o conceito de tabela filha e tabela pai:

- A tabela pai contém os valores de referência.
- A tabela filha contém os valores que devem encontrar correspondência na tabela pai.

A implementação carrega as chaves distintas da tabela pai e verifica se os valores existentes na coluna de referência da tabela filha estão presentes nesse conjunto.

Antes da comparação, os valores passam por uma normalização que remove espaços externos, preservando zeros à esquerda e diferenças entre letras maiúsculas e minúsculas.

**Indicadores calculados:**

- Arquivos utilizados na tabela filha.
- Arquivos utilizados na tabela pai.
- Quantidade de chaves distintas na tabela pai.
- Quantidade de registros analisados na tabela filha.
- Quantidade de registros com chave vazia.
- Quantidade de registros sem correspondência.
- Exemplos de chaves vazias.
- Exemplos de valores sem correspondência.

**Critério de classificação:**

| Status | Condição |
|---|---|
| `aprovado` | Todas as chaves preenchidas possuem correspondência |
| `atencao` | Existem chaves vazias, mas nenhuma chave preenchida sem correspondência |
| `reprovado` | Existem chaves sem correspondência ou ocorreu erro na validação |

Chaves vazias geram avisos e não são comparadas com a tabela pai.

A configuração dos relacionamentos é feita por meio de:

```python
RELACIONAMENTOS = []
```

Cada relacionamento deve informar:

```python
{
    "nome": "municipio_uf",
    "tabela_filha": "municipio",
    "coluna_filha": "id_uf",
    "tabela_pai": "uf",
    "coluna_pai": "id_uf"
}
```

O exemplo é ilustrativo. Os nomes das colunas devem ser confirmados nos arquivos reais antes da ativação.

**Relatório gerado:** `reports/relacionamentos_report.json`

**Limitação da configuração atual:** `RELACIONAMENTOS` está vazio. Dessa forma, o módulo não executa verificações de integridade referencial até que os relacionamentos sejam definidos. Nesse cenário, o relatório é gerado com zero relacionamentos analisados.

### 3.6. Validação de regras de negócio — `validate_rules_bussiness.py`

Permite aplicar regras específicas de negócio aos dados de cada dataset.

A configuração é realizada individualmente por dataset, por meio de `REGRAS_NEGOCIO`.

A implementação oferece seis categorias de regras:

**1. Colunas obrigatórias**

Verifica se os campos configurados possuem valores preenchidos.

```python
"colunas_obrigatorias": [
    "id_municipio",
    "ano"
]
```

**2. Regras numéricas**

Valida se os valores numéricos estão dentro dos limites definidos.

```python
"regras_numericas": {
    "ano": {"min": 2000, "max": 2100},
    "percentual_alfabetizacao": {
        "min": 0,
        "max": 100
    }
}
```

A conversão aceita números inteiros e decimais, incluindo decimal com vírgula quando não existe ponto decimal.

Valores não numéricos ou não finitos são registrados como violações.

**3. Valores permitidos**

Verifica se os valores de uma coluna pertencem a uma lista predefinida.

```python
"valores_permitidos": {
    "situacao": [
        "Atingida",
        "Não atingida"
    ]
}
```

A comparação não diferencia maiúsculas e minúsculas.

**4. Formatos de data**

Verifica se as datas correspondem ao formato configurado.

```python
"datas": {
    "data_referencia": "%Y-%m-%d"
}
```

**5. Valores únicos**

Verifica se os valores de determinadas colunas não se repetem.

```python
"valores_unicos": [
    "id_registro"
]
```

Valores considerados nulos são ignorados nessa verificação.

**6. Regras condicionais**

Permite validar uma coluna somente quando outra coluna atende a determinada condição.

```python
"regras_condicionais": [
    {
        "nome": "percentual_para_ativos",
        "coluna_condicao": "situacao",
        "valor_condicao": "ativa",
        "coluna_validada": "percentual",
        "min": 0,
        "max": 100
    }
]
```

O módulo também verifica a existência das colunas configuradas e a quantidade de campos de cada registro em relação ao cabeçalho.

**Critério de classificação:**

| Status | Condição |
|---|---|
| `aprovado` | Existem regras configuradas e nenhuma violação foi identificada |
| `atencao` | Nenhuma regra está configurada para o dataset |
| `reprovado` | Foram identificadas violações, colunas configuradas inexistentes ou erros de processamento |

As violações são contabilizadas integralmente, mas o relatório armazena no máximo cem exemplos por arquivo.

Valores nulos em regras numéricas, categóricas, de data e condicionais são ignorados. A obrigatoriedade de preenchimento deve ser configurada separadamente.

**Relatório gerado:** `reports/regras_negocio_report.json`

O relatório registra os arquivos analisados, regras configuradas, quantidade de registros verificados, total de violações e exemplos dos problemas encontrados.

**Limitação da configuração atual:** `REGRAS_NEGOCIO` está vazio. Portanto, as regras específicas de negócio ainda precisam ser definidas para cada dataset. Enquanto não houver configuração, os arquivos recebem status `atencao`, e não `aprovado`.

## 4. Relatórios e rastreabilidade

Os resultados das validações são persistidos em arquivos JSON na pasta `reports`.

| Relatório | Conteúdo |
|---|---|
| `estrutura_report.json` | Integridade estrutural dos arquivos |
| `perfil_colunas.json` | Perfil básico das colunas |
| `nulos_report.json` | Estatísticas e ocorrências de valores nulos |
| `duplicidades_report.json` | Registros repetidos e estatísticas de duplicidade |
| `relacionamentos_report.json` | Integridade referencial entre datasets |
| `regras_negocio_report.json` | Violações das regras de negócio |

Os relatórios de validação registram a data e hora da execução e apresentam informações por arquivo ou relacionamento, conforme o módulo.

Os arquivos são gravados com codificação UTF-8 e formatação JSON indentada, facilitando sua leitura e utilização em etapas posteriores de monitoramento.

**Importante:** os relatórios são sobrescritos a cada execução. A implementação atual não mantém histórico versionado de cada execução nesses arquivos.

## 5. Padronização de leitura dos CSVs

Os módulos de Quality utilizam mecanismos para lidar com diferentes formatos de arquivos.

**Codificações testadas:**

- `utf-8-sig`
- `cp1252`

**Delimitadores identificados:**

- Vírgula (`,`)
- Ponto e vírgula (`;`)
- Tabulação (`\t`)
- Pipe (`|`)

A identificação automática utiliza `csv.Sniffer`, com alternativas de fallback nos módulos que implementam esse mecanismo.

A normalização dos valores é feita de acordo com a finalidade da validação. Em geral, são removidos espaços externos e preservados os valores internos, especialmente códigos e identificadores.

## 6. Logging

Os módulos utilizam a função `configurar_logger`, disponibilizada em:

```text
src/monitoring/logging_config.py
```

Os logs da camada são direcionados para:

```text
src_logger/quality_logger/
```

O logging permite registrar a execução das validações, os status dos arquivos e os problemas encontrados durante o processamento.

Os relatórios JSON complementam os logs, fornecendo informações estruturadas para análise posterior.

## 7. Execução

Os módulos podem ser executados individualmente a partir da raiz do projeto `fase_2`.

Exemplos:

```bash
python -m src.quality.validate_structure
```

```bash
python -m src.quality.perfil_coluna
```

```bash
python -m src.quality.validate_null
```

```bash
python -m src.quality.validate_duplicated
```

```bash
python -m src.quality.validate_relationship
```

```bash
python -m src.quality.validate_rules_bussiness
```

A execução individual permite investigar cada dimensão da qualidade separadamente.

Para executar a camada de forma integrada, os módulos devem ser chamados pelo mecanismo de orquestração definido no projeto. A execução individual dos comandos acima não representa, por si só, uma execução única coordenada.

## 8. Critérios de qualidade contemplados

A camada implementa verificações relacionadas às seguintes dimensões:

| Dimensão | Implementação |
|---|---|
| Integridade estrutural | Cabeçalho, codificação, delimitador e quantidade de campos |
| Completude | Identificação e contabilização de valores nulos |
| Unicidade | Identificação de registros duplicados |
| Integridade referencial | Comparação de chaves entre tabelas |
| Validade | Limites numéricos, formatos de data e valores permitidos |
| Consistência | Regras condicionais de negócio |
| Observabilidade | Logs e relatórios JSON |
| Perfil dos dados | Distribuição de nulos e exemplos de valores por coluna |

## 9. Limitações e pontos de evolução

A implementação oferece uma estrutura modular de validação, mas alguns pontos ainda dependem de configuração ou evolução.

### 9.1. Parametrização das regras

As seguintes estruturas estão vazias nos códigos apresentados:

```python
COLUNAS_OBRIGATORIAS = {}
CHAVES_DUPLICIDADE = {}
RELACIONAMENTOS = []
REGRAS_NEGOCIO = {}
```

Consequentemente:

- A validação de nulos não possui colunas obrigatórias configuradas.
- A identificação de duplicidades utiliza linhas completas, sem chaves de negócio específicas.
- A validação de relacionamentos não executa comparações enquanto não houver relacionamentos configurados.
- A validação de regras de negócio não aplica regras específicas enquanto não houver configuração por dataset.

### 9.2. Tratamento de duplicidades

A identificação de duplicidades é realizada em memória por meio de um dicionário de hashes. Em arquivos muito grandes, essa estrutura pode consumir uma quantidade significativa de memória.

Uma evolução possível é utilizar processamento em banco analítico, como DuckDB, para conjuntos de dados de maior volume.

### 9.3. Integridade referencial

A validação atual verifica a existência de correspondências entre chaves da tabela filha e da tabela pai, mas não calcula uma taxa percentual de correspondência nem aplica um limite mínimo configurável.

Essa evolução pode permitir estabelecer critérios quantitativos de qualidade para cada relacionamento.

### 9.4. Histórico de qualidade

Os relatórios atuais são sobrescritos em cada execução. Uma evolução possível é armazenar relatórios com identificadores de execução, permitindo acompanhar a evolução dos indicadores ao longo do tempo.

### 9.5. Regras de qualidade bloqueantes

Os módulos individuais classificam os resultados, mas os códigos apresentados não demonstram, por si só, um mecanismo centralizado que interrompa toda a pipeline quando uma validação reprova.

A integração com a orquestração deve definir quais resultados são bloqueantes e quais são apenas informativos.

### 9.6. Cobertura de regras

A existência de uma função de validação não significa que todas as regras possíveis já estejam aplicadas aos datasets. A cobertura efetiva depende da parametrização e da execução das verificações.

## 10. Resultado esperado

Ao final da execução, a camada Quality disponibiliza relatórios estruturados sobre a condição dos arquivos da Bronze, permitindo:

- Identificar problemas de estrutura e leitura.
- Quantificar valores ausentes.
- Detectar registros repetidos.
- Verificar relacionamentos entre datasets, quando configurados.
- Aplicar regras específicas de negócio, quando configuradas.
- Disponibilizar evidências para análise e monitoramento.
- Apoiar a decisão de prosseguir com as transformações para a camada Silver.

A camada Quality funciona como um componente de controle da confiabilidade dos dados, contribuindo para que as etapas seguintes da arquitetura Medallion utilizem informações com problemas identificados e documentados.