# Camada Silver — Transformação, padronização e qualidade dos dados

## 1. Objetivo

A camada Silver transforma os arquivos brutos da camada Bronze em conjuntos de dados padronizados, tipados e validados, preparados para integração e utilização na camada Gold.

O processamento é implementado em Python e utiliza o DuckDB como motor SQL para leitura, transformação e validação dos arquivos CSV.

As principais responsabilidades são:

- Localizar os arquivos de origem na Bronze.
- Padronizar os nomes das colunas.
- Normalizar valores textuais e representações de nulos.
- Converter colunas para os tipos de dados esperados.
- Validar o esquema e os domínios dos valores.
- Gerar relatórios de transformação e qualidade.
- Publicar os dados somente quando as verificações bloqueadoras forem aprovadas.
- Preservar a versão anteriormente publicada quando uma nova transformação for rejeitada.

## 2. Organização dos módulos

A implementação está dividida em três módulos principais.

| Módulo | Responsabilidade |
|---|---|
| `src/silver/common` | Configurações dos datasets, caminhos, normalização de valores, localização de arquivos e utilitários |
| `src/silver/transform_bronze_to_silver` | Transformação dos CSVs, verificações durante o processamento e publicação |
| `src/silver/validate_silver` | Validação independente do CSV candidato ou do arquivo Silver publicado |

O módulo `common` centraliza as regras estruturais de cada dataset, evitando que a configuração de colunas obrigatórias e tipos esperados fique espalhada por toda a implementação.

## 3. Organização dos arquivos

Os arquivos transformados são armazenados em `data/silver`, enquanto os relatórios são gravados em `reports/silver`.

```text
data/
├── bronze/
│   └── ...
└── silver/
    ├── dados_alunos/
    │   └── dados_alunos.csv
    ├── meta_alfabetizacao_brasil/
    │   └── meta_alfabetizacao_brasil.csv
    ├── meta_alfabetizacao_municipio/
    │   └── meta_alfabetizacao_municipio.csv
    ├── meta_alfabetizacao_uf/
    │   └── meta_alfabetizacao_uf.csv
    ├── municipio/
    │   └── municipio.csv
    └── uf/
        └── uf.csv

reports/
└── silver/
    ├── dados_alunos_silver_report.json
    ├── dados_alunos_validation_report.json
    ├── silver_run_summary.json
    ├── silver_validation_summary.json
    └── ...
```

Os relatórios individuais são gerados por dataset. Os arquivos de resumo consolidam os resultados de uma execução ou de uma rodada de validação.

## 4. Localização dos arquivos de origem

A função `find_dataset_files()` procura os arquivos configurados dentro de `data/bronze`, utilizando os padrões de nome definidos para cada dataset.

Quando encontra mais de um arquivo correspondente, seleciona aquele com o maior tempo de modificação (`mtime`). Em caso de empate, o nome do arquivo também participa do critério de seleção.

Essa estratégia permite localizar a versão mais recentemente modificada segundo os metadados do sistema de arquivos, mas não garante que ela seja necessariamente a versão de negócio mais recente.

A função `transform_dataset()` também verifica se:

- O dataset está configurado.
- O arquivo de origem está localizado dentro da Bronze.
- O arquivo existe.

Essas verificações evitam que o processamento utilize um dataset desconhecido ou leia, por esse caminho, um arquivo localizado fora do diretório de origem autorizado.

## 5. Configuração dos datasets

A configuração centralizada em `DATASETS` define os padrões de arquivos, as colunas obrigatórias, os tipos esperados, os domínios de valores e os candidatos a chave de cada conjunto de dados.

| Dataset | Principais campos e regras configuradas |
|---|---|
| `dados_alunos` | Identificadores de município, escola e aluno; ano, caderno, série e rede como inteiros; proficiência e peso como numéricos; presença, preenchimento do caderno e alfabetização como binários |
| `meta_alfabetizacao_brasil` | Ano, rede, taxa de alfabetização, participação e metas anuais |
| `meta_alfabetizacao_municipio` | Ano, município, rede, taxa de alfabetização, nível de alfabetização e metas |
| `meta_alfabetizacao_uf` | Ano, sigla da UF, rede, taxa de alfabetização, participação e metas |
| `municipio` | Ano, município, série, rede, taxa de alfabetização, média de Português e proporções por nível |
| `uf` | Ano, sigla da UF, série, rede, taxa de alfabetização, média de Português e proporções por nível |

Os nomes das colunas obrigatórias e os demais detalhes devem ser consultados diretamente no objeto `DATASETS`, em `src/silver/common`.

### Candidatos a chave

O código também define candidatos a chave para cada dataset:

- `dados_alunos`: `id_aluno` ou `ano` + `id_aluno`.
- `meta_alfabetizacao_brasil`: `ano` + `rede`.
- `meta_alfabetizacao_municipio`: `ano` + `id_municipio` + `rede`.
- `meta_alfabetizacao_uf`: `ano` + `sigla_uf` + `rede`.
- `municipio`: `ano` + `id_municipio` + `serie` + `rede`.
- `uf`: `ano` + `sigla_uf` + `serie` + `rede`.

**Importante:** esses campos estão definidos como candidatos a chave, mas os módulos apresentados não executam uma verificação geral de unicidade com base neles. O relatório de publicação registra explicitamente que a unicidade global não foi verificada.

## 6. Processo de transformação

### 6.1. Leitura com DuckDB

O arquivo de origem é lido com `read_csv_auto`, configurado para:

- Utilizar a primeira linha como cabeçalho.
- Interpretar a vírgula como delimitador.
- Ler inicialmente as colunas como texto.
- Não ignorar erros de leitura.
- Considerar representações como string vazia, `NULL`, `null`, `NA` e `N/A` como valores nulos.
- Utilizar uma amostra de até 20.000 linhas para a detecção inicial do CSV.

O processamento utiliza uma conexão DuckDB em memória, com limite configurado de 1 GB de memória, dois threads e um diretório temporário específico para o dataset.

Esses parâmetros são configurações do motor de processamento; não representam, por si só, uma medição do consumo real de recursos.

### 6.2. Padronização dos nomes das colunas

Os nomes das colunas são convertidos para minúsculas, recebem substituição de caracteres não alfanuméricos por `_` e têm sequências repetidas de sublinhados reduzidas.

Exemplo ilustrativo:

| Nome original | Nome padronizado |
|---|---|
| `ID Município` | `id_município` |
| `Taxa de Alfabetização` | `taxa_de_alfabetização` |
| `Ano` | `ano` |

A normalização preserva caracteres Unicode que são considerados letras ou dígitos pela expressão regular utilizada.

Se dois nomes diferentes resultarem no mesmo nome padronizado, a transformação gera um erro para evitar ambiguidades nas colunas.

### 6.3. Verificação do esquema

Antes da transformação, o código compara as colunas disponíveis com as colunas obrigatórias configuradas para o dataset.

Se uma coluna obrigatória estiver ausente, a transformação é interrompida e o candidato não é publicado.

Essa verificação assegura a presença dos campos esperados pelo pipeline, mas não comprova, sozinha, que os valores de todas as colunas tenham significado válido para o negócio.

### 6.4. Normalização e tipagem

A transformação aplica tratamentos diferentes conforme a configuração de cada coluna.

| Categoria | Tratamento aplicado |
|---|---|
| Identificadores | Conversão para texto, remoção de espaços nas extremidades e substituição de texto vazio por nulo |
| Colunas textuais | Conversão para texto, remoção de espaços nas extremidades e substituição de texto vazio por nulo |
| `sigla_uf` | Além da limpeza textual, conversão para maiúsculas |
| Colunas inteiras | Conversão com `TRY_CAST` para `BIGINT` |
| Colunas binárias | Conversão com `TRY_CAST` para `BIGINT` |
| Colunas numéricas | Conversão com `TRY_CAST` para `DOUBLE` |
| Colunas percentuais | Conversão com `TRY_CAST` para `DOUBLE` |
| Colunas sem categoria específica | Conversão para texto, remoção de espaços e tratamento de texto vazio |

Os valores que não podem ser convertidos para os tipos numéricos previstos podem se tornar nulos na tabela transformada. O código registra problemas de conversão para que eles possam ser tratados pelo fluxo de publicação.

A transformação não elimina automaticamente todas as linhas que apresentam nulos.

## 7. Regras de qualidade

A implementação combina verificações realizadas durante a transformação com validações independentes executadas por `validate_dataset()`.

### 7.1. Colunas obrigatórias

O dataset precisa conter todas as colunas definidas em `required`.

A ausência de uma coluna obrigatória interrompe o processamento e impede a publicação do novo arquivo.

### 7.2. Conversões numéricas

O processo identifica valores preenchidos na origem que não puderam ser convertidos para números.

Para colunas configuradas como inteiras, também identifica valores que não representam números inteiros.

Esses problemas são adicionados à lista de ocorrências da transformação e participam da decisão de publicação.

### 7.3. Valores binários

As colunas configuradas em `binary_columns` devem conter apenas os valores `0` e `1`, desconsiderando valores nulos.

Valores fora desse domínio são registrados como problemas de transformação ou validação.

### 7.4. Percentuais

As colunas configuradas em `percentage_columns` devem conter valores numéricos entre `0` e `100`, inclusive.

Valores negativos, acima de `100` ou não numéricos são identificados pelo processo de validação correspondente.

Essa regra é aplicada às colunas configuradas como percentuais; ela não deve ser interpretada como uma validação universal de todas as colunas numéricas do dataset.

### 7.5. Faixas configuradas

A transformação e o validador suportam regras de faixa mínima e máxima no formato de dicionário ou de par de valores.

Porém, há uma diferença importante na implementação: em `src/silver/common`, o exemplo de configuração de `meta_alfabetizacao_municipio` utiliza a chave `expected_ranges`, enquanto as rotinas de transformação e validação consultam `ranges`.

Consequentemente, essa regra específica de `nivel_alfabetizacao` não é aplicada por esses trechos enquanto a configuração permanecer somente em `expected_ranges`. Essa diferença deve ser corrigida ou explicitamente resolvida na configuração antes de afirmar que a faixa está sendo validada em execução.

### 7.6. Valores nulos

O validador contabiliza os nulos de cada coluna e inclui essas contagens no relatório.

Entretanto, a presença de nulos não bloqueia a publicação automaticamente. A aceitação depende das demais regras e do significado de cada campo.

Isso é relevante para colunas como `proficiencia` e `peso_aluno`, nas quais valores ausentes podem ocorrer na fonte original.

### 7.7. Unicidade e relacionamentos

Os módulos apresentados não realizam a validação global de unicidade dos candidatos a chave nem verificam chaves estrangeiras e relacionamentos entre datasets.

O relatório de validação registra essas verificações como não realizadas. Portanto, a conformidade com regras de unicidade, integridade referencial e correspondência entre bases precisa ser tratada em uma etapa adicional caso seja requisito do projeto.

## 8. Validação antes da publicação

A transformação não grava diretamente sobre o arquivo Silver definitivo.

O fluxo segue estas etapas:

1. Cria um arquivo candidato com nome exclusivo.
2. Executa as transformações e as verificações associadas.
3. Exporta o resultado para CSV.
4. Executa `validate_dataset()` sobre o arquivo candidato exato.
5. Combina os problemas bloqueadores encontrados.
6. Publica o candidato se não houver problemas bloqueadores.
7. Registra o resultado em relatório JSON.

Se houver problemas bloqueadores, o candidato é rejeitado e o arquivo Silver anteriormente publicado, caso exista, é preservado.

Quando a validação e as verificações da transformação passam, o arquivo candidato substitui o arquivo definitivo por meio de `Path.replace()`, no mesmo sistema de arquivos.

Esse mecanismo reduz o risco de deixar um arquivo definitivo parcialmente gravado durante a publicação. Ele não equivale, por si só, a um sistema completo de versionamento ou recuperação histórica.

## 9. Relatórios gerados

Os relatórios persistidos em `reports/silver` permitem consultar o resultado do processamento.

### 9.1. Relatório da transformação

Arquivo:

`reports/silver/{dataset}_silver_report.json`

Entre os campos registrados estão:

- Dataset processado.
- Status da execução.
- Motor de processamento.
- Data e hora em UTC.
- Caminho relativo da origem, quando disponível.
- Hash SHA-256 da origem.
- Caminho de destino.
- Quantidade de linhas de origem e destino.
- Colunas identificadas.
- Resultado da validação.
- Problemas encontrados.
- Indicador de publicação.
- Configurações de memória e threads no relatório de sucesso.

Em caso de falha, o relatório registra o erro e indica que o arquivo não foi publicado.

### 9.2. Relatório de validação

Arquivo:

`reports/silver/{dataset}_validation_report.json`

Inclui:

- Status da validação.
- Quantidade de linhas e colunas.
- Contagem de nulos por coluna.
- Problemas identificados.
- Regras executadas.
- Indicação de que unicidade global, chaves estrangeiras e joins não foram verificados por esse módulo.

### 9.3. Resumo de execução

Arquivo:

`reports/silver/silver_run_summary.json`

Gerado pela função `main()` do módulo de transformação, consolida os resultados dos datasets processados e a quantidade de execuções com erro.

### 9.4. Resumo de validação

Arquivo:

`reports/silver/silver_validation_summary.json`

Gerado pelo `main()` do validador, reúne os resultados da validação dos datasets configurados e contabiliza aqueles cujo status é diferente de `ok`.

## 10. Logs e rastreabilidade

Os módulos de transformação e validação utilizam o mecanismo `configurar_logger` para registrar eventos de processamento.

Entre os eventos documentados no código estão:

- Publicação bem-sucedida de um dataset.
- Rejeição de um candidato.
- Falha durante a transformação.
- Falha durante a validação.

O hash SHA-256 da origem é registrado no relatório de transformação, permitindo relacionar o processamento ao conteúdo do arquivo de origem.

Os relatórios JSON são gravados com uma estratégia de escrita temporária: o conteúdo é escrito em um arquivo `.tmp` e depois substitui o arquivo de relatório definitivo.

Isso reduz a possibilidade de deixar o relatório final parcialmente escrito, mas não fornece histórico automático de todas as execuções, pois o relatório de cada dataset utiliza um nome fixo e pode ser sobrescrito.

## 11. Execução manual

O módulo de transformação possui uma função `main()` que procura os arquivos Bronze configurados e tenta processar os datasets.

O comando abaixo executa essa rotina a partir da raiz do projeto:

```powershell
python -m src.silver.transform_bronze_to_silver
```

O módulo de validação também pode ser executado independentemente:

```powershell
python -m src.silver.validate_silver
```

O código retorna código de saída `1` quando a rotina correspondente encontra datasets com erro ou status diferente de `ok`, e `0` quando todos os resultados atendem ao critério de sucesso da rotina.

Esses comandos descrevem a execução direta dos módulos Python. A execução automática por Docker Compose e Kafka deve ser documentada em conjunto com os consumidores e a configuração de mensageria.

## 12. Limitações e pontos de atenção

Com base nos módulos apresentados:

- Os candidatos a chave são configurados, mas a unicidade global não é validada.
- A integridade referencial entre datasets e a taxa de correspondência dos joins não são verificadas por esses módulos.
- Os valores nulos são contabilizados, mas não bloqueiam a publicação por si só.
- A configuração `expected_ranges` não corresponde à chave `ranges` consultada pelas funções de transformação e validação.
- O relatório por dataset pode ser sobrescrito por uma execução posterior.
- O relatório de validação registra a quantidade de nulos, mas isso não significa que todas as regras de completude estejam implementadas.
- Os limites de memória e threads são parâmetros configurados, não medições de consumo real.
- O código apresentado não demonstra alertas externos nem métricas de latência entre a produção de um evento e sua ingestão.
- O mecanismo de seleção por `mtime` não garante, por si só, que o arquivo escolhido seja a versão mais recente segundo a data de negócio.
- A configuração central de logging e o comportamento dos consumidores Kafka precisam ser consultados para documentar o fluxo operacional completo.

## 13. Relação com a camada Gold

A camada Silver fornece arquivos CSV padronizados e submetidos às verificações implementadas, servindo como entrada para a construção dos produtos analíticos da Gold.

A camada Gold deve documentar separadamente as dimensões, fatos, indicadores, regras de agregação, critérios de junção e validações dos produtos finais.

A validação de Silver não garante automaticamente a correção semântica de todas as métricas analíticas produzidas posteriormente.

## 14. Referências do código

| Arquivo ou módulo | Responsabilidade |
|---|---|
| `src/silver/common` | Configurações, caminhos, normalização, seleção de arquivos e utilitários |
| `src/silver/transform_bronze_to_silver` | Transformação, verificações, relatórios e publicação do CSV |
| `src/silver/validate_silver` | Validação independente e relatórios de qualidade |
| `src/monitoring/logging_config.py` | Configuração dos loggers utilizados pelos módulos |

