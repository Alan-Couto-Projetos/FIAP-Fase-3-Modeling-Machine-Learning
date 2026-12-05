# Camada Gold — Modelagem Analítica, Indicadores e Qualidade

## 1. Objetivo

A camada Gold transforma os dados tratados da camada Silver em produtos analíticos preparados para consultas, análises e visualizações.

A implementação utiliza **DuckDB** para executar consultas SQL, agregar indicadores, integrar dados geográficos e comparar os resultados de alfabetização com as metas disponíveis nas fontes.

Os produtos são publicados em formato **Parquet com compressão ZSTD**, permitindo consultas analíticas sem a necessidade de manter os resultados exclusivamente em arquivos CSV.

A construção é implementada em `src/gold/build_gold.py`, com parâmetros e caminhos definidos em `src/gold/config.py`. A validação estrutural dos arquivos publicados é implementada em `src/gold/validate_gold.py`.

## 2. Entradas da camada Gold

A construção depende dos seis conjuntos de dados publicados na Silver:

| Dataset lógico | Caminho esperado |
|---|---|
| Alunos | `data/silver/dados_alunos/dados_alunos.csv` |
| Município | `data/silver/municipio/municipio.csv` |
| UF | `data/silver/uf/uf.csv` |
| Metas Brasil | `data/silver/meta_alfabetizacao_brasil/meta_alfabetizacao_brasil.csv` |
| Metas por UF | `data/silver/meta_alfabetizacao_uf/meta_alfabetizacao_uf.csv` |
| Metas por município | `data/silver/meta_alfabetizacao_municipio/meta_alfabetizacao_municipio.csv` |

Os caminhos são definidos em `src/gold/config.py`, por meio de `DATASET_FILES`.

Antes de iniciar as transformações, o processo verifica se cada arquivo existe. A ausência de uma fonte provoca uma exceção e interrompe a execução.

Os arquivos são lidos pelo DuckDB com cabeçalho, delimitador vírgula e valores inicialmente tratados como texto (`all_varchar=true`). A resolução dos nomes das colunas utiliza a lista de aliases configurada em `ALIASES`.

Quando não existe uma coluna candidata para um conceito obrigatório, ou quando mais de uma candidata corresponde às colunas disponíveis, a execução falha explicitamente. Isso evita escolher silenciosamente uma coluna ambígua.

## 3. Tecnologia e configuração de execução

A construção da Gold utiliza DuckDB em memória e permite configurar seus limites operacionais por variáveis de ambiente:

| Parâmetro | Variável de ambiente | Padrão |
|---|---|---|
| Limite de memória | `GOLD_DUCKDB_MEMORY_LIMIT` | `2GB` |
| Número de threads | `GOLD_DUCKDB_THREADS` | `2` |
| Taxa mínima de correspondência dos joins | `MIN_JOIN_MATCH_RATE`, em `src/gold/config.py` | `0.95` |

O limite de correspondência de 95% é um limiar operacional inicial documentado no código. Ele exige que pelo menos 95% das linhas com chave válida à esquerda encontrem correspondência na relação à direita. A justificativa definitiva desse percentual deve ser confirmada pelo perfil das fontes e pelas regras de negócio.

## 4. Modelo analítico

A camada Gold gera dez produtos analíticos, organizados em dimensões, fatos, indicadores, comparações com metas e evolução temporal.

### 4.1 Dimensões

**`dim_uf`**

Representa as unidades federativas com os campos:

- `codigo_uf`: código ou identificador da UF encontrado na fonte;
- `nome_uf`: nome da UF, quando disponível.

Os registros são obtidos por seleção distinta das colunas geográficas da fonte Silver de UF.

**`dim_municipio`**

Representa os municípios com os campos:

- `id_municipio`;
- `nome_municipio`, quando disponível;
- `codigo_uf`, derivado do prefixo do identificador municipal.

A identificação da UF utiliza um mapeamento explícito dos prefixos de códigos IBGE definidos no código. O identificador municipal é tratado como texto para preservar zeros à esquerda.

O processo verifica se há chaves duplicadas nas dimensões de municípios e UFs. Caso encontre duplicações, lança `QualityGateError` e interrompe a construção.

### 4.2 Fato de alunos

**`fact_alunos`**

É o conjunto de dados em nível de registro de aluno, derivado da fonte Silver de alunos.

Campos publicados:

- `ano`;
- `id_municipio`;
- `id_escola`, quando disponível;
- `id_aluno`, quando disponível;
- `presenca`;
- `alfabetizado`.

O ano é convertido para inteiro, e as identificações geográficas e de alunos são tratadas como texto.

Essa tabela fornece a base para os indicadores agregados de alfabetização.

### 4.3 Indicadores de alfabetização

**`gold_indicador_municipio`**

Produz indicadores por município e ano:

- `alunos_registrados`;
- `alunos_presentes`;
- `alunos_presentes_com_resultado`;
- `alunos_alfabetizados`;
- `percentual_alfabetizados`.

O percentual de alfabetização é calculado por:

\[
\text{Percentual} =
\frac{\text{Alunos presentes alfabetizados}}
{\text{Alunos presentes com resultado}}
\times 100
\]

O denominador considera alunos presentes com resultado de alfabetização não nulo. Resultados ausentes não são tratados automaticamente como zero. Se não houver alunos elegíveis no denominador, o percentual será nulo.

**`gold_indicador_uf`**

Agrega os indicadores municipais por UF e ano, somando as quantidades de alunos e recalculando o percentual a partir dos totais. O percentual estadual não é calculado pela média simples dos percentuais municipais.

**`gold_indicador_brasil`**

Agrega os indicadores municipais por ano para produzir o resultado nacional, identificando o Brasil pelo código `BR` e pelo nome `Brasil`. O percentual nacional também é recalculado a partir das quantidades agregadas.

### 4.4 Comparação com metas

O código transforma colunas anuais de metas, como `meta_alfabetizacao_2024`, em registros por ano de referência e ano da meta.

As três visões de metas resultantes são:

- `target_municipio`;
- `target_uf`;
- `target_brasil`.

Essas visões são utilizadas para construir os seguintes produtos:

**`gold_comparacao_metas_municipio`**

Compara o percentual de alfabetização municipal com a meta correspondente. Inclui o percentual observado, a meta, a diferença em pontos percentuais e o indicador booleano `atingiu_meta`.

**`gold_comparacao_metas_uf`**

Aplica a comparação no nível estadual, incluindo o ano da meta, o percentual observado, a diferença em pontos percentuais e o resultado de atingimento.

**`gold_comparacao_metas_brasil`**

Aplica a comparação no nível nacional, com a meta correspondente ao Brasil.

Nos três produtos, `atingiu_meta` fica nulo quando o percentual observado ou a meta é nulo. Caso contrário, é verdadeiro quando o percentual observado é maior ou igual à meta.

O join das metas considera a chave geográfica, o ano de referência e o ano da meta. Portanto, o código exige correspondência entre o ano do indicador e o ano da meta para preencher essa comparação.

### 4.5 Evolução temporal

**`gold_evolucao_alfabetizacao`**

Registra a evolução do percentual de alfabetização por município ao longo dos anos disponíveis.

O cálculo utiliza a função de janela `LAG`, particionada por município e ordenada por ano, para produzir:

- `percentual_alfabetizados`;
- `percentual_ano_anterior`;
- `variacao_pontos_percentuais`.

A variação corresponde à diferença entre o percentual do ano corrente e o percentual do ano anterior disponível para aquele município. Para o primeiro ano disponível, não existe percentual anterior e a variação é nula.

## 5. Regras de qualidade e bloqueio

A construção Gold implementa verificações que podem impedir a publicação.

### 5.1 Correspondência dos joins

A função `join_match_rate` mede a proporção de linhas com chave válida na relação esquerda que encontram correspondência na relação direita. Chaves nulas ou vazias na esquerda não entram no denominador.

A taxa é calculada como:

\[
\text{Taxa de correspondência} =
\frac{\text{Linhas correspondentes}}
{\text{Linhas com chave válida à esquerda}}
\times 100
\]

O processo verifica as seguintes relações antes de publicar os produtos:

1. Alunos → Município;
2. Município → UF;
3. Metas municipais → Município.

Se a taxa for inferior a `MIN_JOIN_MATCH_RATE`, o processo lança `QualityGateError` e interrompe a construção antes do início do ciclo de publicação dos produtos.

**Limitação:** o código apresentado não aplica a mesma medição explicitamente às relações de metas por UF e Brasil. Essas comparações são executadas por `LEFT JOIN`, mas não possuem uma verificação independente de taxa de correspondência equivalente à das três relações listadas.

### 5.2 Unicidade das dimensões

O código verifica a existência de chaves duplicadas em `dim_municipio` e `dim_uf`. Uma duplicação gera erro e interrompe a execução.

Essa verificação protege os joins contra multiplicação inesperada de registros causada por chaves duplicadas nas dimensões.

### 5.3 Validação dos arquivos publicados

O módulo `src/gold/validate_gold.py` verifica os diretórios de produtos encontrados em `data/gold`.

Para cada diretório, o processo:

- verifica a existência de arquivos Parquet;
- tenta ler os arquivos com DuckDB;
- conta as linhas;
- identifica as colunas;
- registra a quantidade de arquivos e o tamanho total em bytes.

Se um diretório não contiver arquivos Parquet, ou se a leitura falhar, o produto é marcado como erro. O relatório geral também recebe status de erro e o processo termina com código de saída diferente de zero.

Essa validação é estrutural: ela confirma a possibilidade de leitura dos arquivos e registra suas características. Não equivale a uma validação completa dos valores, da unicidade de todas as chaves, das relações entre todos os produtos ou da correção de todos os indicadores.

## 6. Publicação dos produtos

Os produtos são gravados em `data/gold`, cada um em seu próprio diretório.

A função `copy_parquet_atomic` utiliza um diretório temporário de staging. O DuckDB grava o resultado em Parquet com compressão ZSTD; em seguida, o diretório temporário é renomeado para o destino.

Os produtos de fatos, indicadores, comparações e evolução são configurados para particionamento por `ano`. As dimensões `dim_uf` e `dim_municipio` não são particionadas por ano.

A publicação dos dez produtos começa somente depois que as verificações bloqueantes de joins e de unicidade das dimensões tiverem sido aprovadas.

**Observação operacional:** o código remove o diretório de destino existente antes de renomear o staging. Embora utilize staging, essa sequência não garante, por si só, uma substituição atômica e sem janela de indisponibilidade em todos os sistemas de arquivos. Além disso, se uma falha ocorrer durante a publicação de vários produtos, alguns produtos podem já ter sido substituídos antes da falha. Portanto, a implementação não representa uma transação única para os dez produtos.

## 7. Monitoramento e relatórios

A execução de `build_gold()` gera um identificador único (`run_id`) e registra métricas como:

- horário inicial e final em UTC;
- status da execução;
- duração total;
- duração e quantidade de linhas das etapas;
- quantidade de linhas, tamanho em bytes, arquivos Parquet e compressão dos produtos publicados;
- resultados das verificações de correspondência dos joins;
- limite de memória e número de threads configurados;
- mensagem de erro, quando a execução falha.

Os relatórios são gravados em:

| Arquivo | Finalidade |
|---|---|
| `reports/gold/gold_run_metrics.jsonl` | Histórico de execuções, uma entrada JSON por linha |
| `reports/gold/gold_run_<run_id>.json` | Detalhamento de uma execução específica |
| `reports/gold/gold_validation_latest.json` | Resultado mais recente da validação estrutural dos produtos |

O arquivo JSONL é acrescentado ao longo das execuções, permitindo preservar o histórico de métricas. O relatório de validação, por sua vez, utiliza um nome fixo e é substituído a cada execução.

A implementação registra falhas no log e propaga a exceção de construção, permitindo que o processo termine com erro. O código apresentado não demonstra, por si só, o envio de alertas externos nem a medição da latência entre a produção de um evento e sua ingestão.

## 8. Como executar

Execute os comandos a partir da raiz do projeto.

### Construir os produtos Gold

```powershell
python -m src.gold.build_gold
```

A execução depende de todos os seis arquivos Silver estarem disponíveis nos caminhos definidos em `src/gold/config.py`.

### Validar os produtos publicados

```powershell
python -m src.gold.validate_gold
```

O comando retorna erro se não encontrar produtos Parquet válidos nos diretórios examinados.

### Construir a Gold pelo serviço Docker

Se o serviço `gold-consumer` estiver definido no `docker-compose.yml`, a construção manual também pode ser executada pelo contêiner:

```powershell
docker compose run --rm --no-deps gold-consumer python -c "from src.gold.build_gold import build_gold; print(build_gold())"
```

Esse comando executa a construção diretamente. Ele não demonstra, isoladamente, que a construção será iniciada automaticamente ao subir o Compose; esse comportamento depende da implementação do consumidor e dos eventos Kafka.

## 9. Produtos esperados

Após uma construção bem-sucedida, a camada Gold contém os seguintes dez produtos:

| Produto | Granularidade ou finalidade |
|---|---|
| `dim_uf` | Dimensão geográfica de UFs |
| `dim_municipio` | Dimensão geográfica de municípios |
| `fact_alunos` | Registros de alunos |
| `gold_indicador_municipio` | Indicadores por município e ano |
| `gold_indicador_uf` | Indicadores por UF e ano |
| `gold_indicador_brasil` | Indicadores nacionais por ano |
| `gold_comparacao_metas_municipio` | Comparação municipal com metas |
| `gold_comparacao_metas_uf` | Comparação estadual com metas |
| `gold_comparacao_metas_brasil` | Comparação nacional com metas |
| `gold_evolucao_alfabetizacao` | Evolução anual por município |

A quantidade efetiva de linhas de cada produto deve ser obtida dos relatórios de execução, pois depende dos dados presentes na Silver.

## 10. Limitações e próximos aprimoramentos

- **Limiar de joins:** o percentual mínimo de 95% é inicial e deve ser avaliado com dados reais, justificativa de negócio e documentação dos registros não correspondentes.
- **Cobertura das verificações:** a taxa de correspondência não é medida explicitamente para os joins de metas por UF e Brasil.
- **Qualidade das metas:** os produtos comparam metas quando as chaves e os anos coincidem, mas o código apresentado não garante que todos os indicadores tenham uma meta correspondente.
- **Validação de conteúdo:** `validate_gold.py` verifica leitura, linhas, colunas, quantidade de arquivos e tamanho, mas não recalcula os indicadores nem valida todas as regras de negócio.
- **Publicação de múltiplos produtos:** uma falha durante o ciclo de publicação pode deixar produtos de execuções diferentes coexistindo.
- **Reconciliação de arquivos removidos:** a construção é acionada pela chamada ao processo ou pelo consumidor correspondente; a validação estrutural não recria produtos ausentes.
- **Alertas e latência:** o código registra métricas e erros, mas não demonstra alertas externos ou cálculo de latência ponta a ponta.
- **Custo de infraestrutura:** memória, threads e tamanho dos arquivos são registrados, mas não constituem, isoladamente, uma medição monetária de FinOps.

A camada Gold fornece, assim, uma base analítica para visualizações de alfabetização, comparações com metas e acompanhamento temporal, com verificações bloqueantes de integridade referencial selecionadas e relatórios operacionais por execução.