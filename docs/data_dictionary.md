# Dicionário de Dados

## 1. Objetivo e escopo

Este documento descreve as seis entidades de origem do projeto e os dez produtos analíticos gerados pela camada Gold. A pipeline utiliza dados educacionais de alfabetização, com processamento local em Docker Compose, Kafka para eventos e DuckDB para transformações.

**Fonte de verdade dos campos:** os arquivos CSV efetivamente presentes em `data/bronze/` e `data/silver/`, além de `src/silver/common.py` e `src/gold/config.py`. Os nomes de algumas colunas de entrada podem variar entre versões da fonte; a camada Gold resolve nomes por aliases explícitos e falha quando não encontra exatamente uma coluna candidata.

**Nota sobre tipos:** os CSVs de entrada são lidos com `all_varchar=true` pelo DuckDB. Os tipos abaixo descrevem o tipo lógico esperado após a transformação ou na saída Gold, não necessariamente o tipo físico do CSV Bronze.

## 2. Entidades de origem

| Dataset | Conteúdo | Origem registrada | Observações |
|---|---|---|---|
| `dados_alunos` | Registros individuais da avaliação de alfabetização | INEP via Base dos Dados; arquivo obtido via BigQuery | Base de maior volume; aproximadamente 3,87 milhões de linhas na execução observada |
| `municipio` | Cadastro/dimensões geográficas de municípios e seus vínculos com UF | Base dos Dados / INEP | Usado para enriquecer registros e agregar indicadores |
| `uf` | Cadastro geográfico das unidades federativas | Base dos Dados / INEP | Usado para enriquecer agregações estaduais |
| `meta_alfabetizacao_brasil` | Metas nacionais de alfabetização | Base dos Dados / INEP | Usada para comparação entre indicador e meta nacional |
| `meta_alfabetizacao_uf` | Metas de alfabetização por UF | Base dos Dados / INEP | Usada para comparação estadual |
| `meta_alfabetizacao_municipio` | Metas de alfabetização por município | Base dos Dados / INEP | Usada para comparação municipal |

A configuração de metadados identifica a fonte de `dados_alunos` como INEP via Base dos Dados, com modo de ingestão `bigquery`. Isso documenta a procedência informada no projeto, mas não significa que a pipeline atual execute uma consulta BigQuery ao vivo em cada inicialização.

## 3. Campos conceituais de entrada

Os nomes exatos devem ser confirmados nos cabeçalhos dos CSVs atuais. Os aliases abaixo são os aceitos pela camada Gold em `src/gold/config.py`.

| Conceito | Aliases aceitos pela Gold | Tipo lógico esperado | Significado |
|---|---|---|---|
| Ano de referência/avaliação | `ano`, `ano_referencia`, `ano_avaliacao`, `ano_meta` | Inteiro | Ano ao qual o resultado ou a meta se refere |
| Identificador do município | `id_municipio`, `codigo_municipio`, `municipio_id`, `id_municipio_7`, `codigo_ibge`, `id` | Texto | Identificador geográfico municipal; manter como texto para preservar zeros à esquerda |
| Código/sigla da UF | `sigla_uf`, `uf`, `sigla`, `codigo_uf`, `id_uf`, `uf_id` | Texto | Identifica a unidade federativa |
| Nome do município | `nome_municipio`, `municipio`, `nome`, `nome_municipio_sedes` | Texto | Nome descritivo do município |
| Nome da UF | `nome_uf`, `nome`, `estado`, `nome_estado` | Texto | Nome descritivo da unidade federativa |
| Identificador do aluno | `id_aluno`, `codigo_aluno`, `aluno_id` | Texto, opcional | Identificador individual, quando disponibilizado pela fonte |
| Identificador da escola | `id_escola`, `codigo_escola`, `escola_id` | Texto, opcional | Identificador da escola, quando disponibilizado pela fonte |
| Presença | `presenca`, `presente`, `aluno_presente` | Inteiro binário (0/1) | Indica presença do aluno |
| Resultado de alfabetização | `alfabetizado`, `resultado_alfabetizacao`, `aluno_alfabetizado` | Inteiro binário (0/1), pode ser nulo | Indica o resultado de alfabetização; ausência de resultado não deve ser tratada automaticamente como zero |
| Série/etapa | `serie`, `etapa`, `ano_escolar` | Inteiro ou texto categórico conforme origem | Série/etapa escolar do registro |
| Meta/percentual de meta | `meta_alfabetizacao`, `percentual_meta`, `meta`, `percentual`, `taxa_meta`, `meta_percentual`, `valor_meta`, `percentual_alfabetizacao`, `meta_alfabetizados` | Numérico | Valor da meta; a unidade/escala deve ser confirmada no dado real (porcentagem 0–100 ou proporção 0–1) |

A camada Silver configura colunas de identificadores, inteiros, numéricas, binárias e percentuais por dataset em `src/silver/common.py`. Para os datasets de município e UF, a configuração indica `taxa_alfabetizacao`, `media_portugues` e campos `proporcao_aluno_nivel_0` a `proporcao_aluno_nivel_8` como numéricos, com taxa e proporções sujeitas a validação de intervalo percentual quando aplicável. A configuração de alunos contempla campos como `ano`, `serie`, `rede`, `presenca`, `alfabetizado`, `proficiencia` e `peso_aluno`; confirme a configuração atual para a lista completa.

## 4. Convenções de tipos e qualidade

- **Identificadores geográficos:** tratados como texto na Silver/Gold para preservar zeros à esquerda.
- **Inteiros:** anos, séries e códigos categóricos numéricos são convertidos para inteiros quando configurados.
- **Numéricos:** medidas como proficiência, peso e médias são convertidas para `DOUBLE` quando configuradas.
- **Binários:** presença e alfabetização aceitam somente `0` e `1`.
- **Percentuais:** validação configurada para o intervalo de `0` a `100`.
- **Nulos:** não são imputados automaticamente; no indicador Gold, resultados ausentes não são contados como alfabetização zero.
- **Chaves:** candidatas configuradas na Silver não equivalem, por si só, a uma restrição de unicidade efetivamente aplicada. A Gold valida unicidade das chaves das dimensões `dim_municipio` e `dim_uf`.

## 5. Produtos da camada Gold

Os arquivos são gravados em `data/gold/` como Parquet com compressão ZSTD. Os produtos particionados por `ano` são publicados em diretórios que podem conter múltiplos arquivos Parquet.

| Produto | Grão / chave lógica | Campos e significado principais |
|---|---|---|
| `dim_uf` | Uma linha por `codigo_uf` | `codigo_uf` (texto, chave); `nome_uf` (texto, quando disponível) |
| `dim_municipio` | Uma linha por `id_municipio` | `id_municipio` (texto, chave); `nome_municipio` (texto, pode ser nulo se a origem não tiver nome reconhecido); `codigo_uf` (texto) |
| `fact_alunos` | Uma linha por registro de aluno da Silver | `ano` (inteiro); `id_municipio` (texto); `id_escola` (texto, opcional/nulo); `id_aluno` (texto, opcional/nulo); `presenca` (inteiro); `alfabetizado` (inteiro, pode ser nulo) |
| `gold_indicador_municipio` | Município × ano | `ano`, `id_municipio`, `nome_municipio`, `codigo_uf`, `alunos_registrados`, `alunos_presentes`, `alunos_presentes_com_resultado`, `alunos_alfabetizados`, `percentual_alfabetizados` |
| `gold_indicador_uf` | UF × ano | `ano`, `codigo_uf`, `nome_uf`, contagens de alunos e `percentual_alfabetizados` |
| `gold_indicador_brasil` | Brasil × ano | `ano`, `codigo_uf` fixado como `BR`, `nome_uf` fixado como `Brasil`, contagens e `percentual_alfabetizados` |
| `gold_comparacao_metas_municipio` | Município × ano do indicador/meta | Indicador municipal, `meta_percentual`, `diferenca_pontos_percentuais`, `atingiu_meta` |
| `gold_comparacao_metas_uf` | UF × ano do indicador/meta | Indicador estadual, meta, diferença em pontos percentuais e indicador booleano de atingimento |
| `gold_comparacao_metas_brasil` | Brasil × ano do indicador/meta | Indicador nacional, meta, diferença em pontos percentuais e indicador booleano de atingimento |
| `gold_evolucao_alfabetizacao` | Município × ano | Série temporal municipal; inclui ano, município, UF, contagens e percentual de alfabetização conforme consulta da Gold |

### 5.1 Definições das métricas Gold

- `alunos_registrados`: quantidade de registros na tabela fato no grupo.
- `alunos_presentes`: registros com `presenca = 1`.
- `alunos_presentes_com_resultado`: registros com `presenca = 1` e `alfabetizado` não nulo.
- `alunos_alfabetizados`: registros com `presenca = 1` e `alfabetizado = 1`.
- `percentual_alfabetizados`: `100 × alunos_alfabetizados / alunos_presentes_com_resultado`. Se o denominador for zero, o resultado fica nulo.
- `diferenca_pontos_percentuais`: percentual observado menos meta percentual.
- `atingiu_meta`: booleano; nulo se o indicador ou a meta for nulo, verdadeiro se o indicador for maior ou igual à meta, falso caso contrário.

## 6. Relacionamentos e chaves

| Origem | Destino | Relacionamento | Tratamento |
|---|---|---|---|
| `fact_alunos.id_municipio` | `dim_municipio.id_municipio` | Muitos registros de alunos para um município | A Gold mede a taxa de correspondência antes da publicação |
| `dim_municipio.codigo_uf` | `dim_uf.codigo_uf` | Muitos municípios para uma UF | A Gold mede a taxa de correspondência antes da publicação |
| `meta_alfabetizacao_municipio` | cadastro de município | Meta associada ao identificador municipal | Taxa de correspondência verificada antes da publicação |
| Indicador municipal | meta municipal | Município e ano | `LEFT JOIN`; anos de meta nulos podem atuar como correspondência ampla conforme a consulta implementada |
| Indicador estadual | meta estadual | UF e ano | Comparação por geografia e ano conforme os campos reconhecidos |
| Indicador Brasil | meta Brasil | Brasil e ano | Chave geográfica `BR` |

A taxa mínima configurada para os joins de qualidade da Gold é **95%** (`MIN_JOIN_MATCH_RATE = 0.95`). Esse é um limiar operacional inicial configurado no código, não uma garantia estatística de completude dos dados. A publicação é bloqueada quando um dos joins medidos fica abaixo do limite.

## 7. Volume observado

Em uma execução registrada durante o desenvolvimento, foram observados os seguintes volumes de saída:

| Produto | Linhas observadas |
|---|---:|
| `dim_uf` | 25 |
| `dim_municipio` | 5.550 |
| `fact_alunos` | 3.867.999 |
| `gold_indicador_municipio` | 10.392 |
| `gold_indicador_uf` | 50 |
| `gold_indicador_brasil` | 2 |
| `gold_comparacao_metas_municipio` | 10.392 |
| `gold_comparacao_metas_uf` | 50 |
| `gold_comparacao_metas_brasil` | 2 |
| `gold_evolucao_alfabetizacao` | 10.392 |

Esses números são resultados observados em uma execução de desenvolvimento e não devem ser tratados como volumes fixos esperados para todas as versões dos dados.

## 8. Pendências para manter o dicionário atualizado

1. Validar os cabeçalhos atuais dos seis CSVs Bronze e Silver e registrar a lista exata de colunas de cada um.
2. Confirmar unidade e escala dos campos de meta antes de comparar valores.
3. Definir e documentar chaves de negócio e grão esperado das tabelas de origem.
4. Confirmar os campos exatos de `gold_evolucao_alfabetizacao` na versão corrente de `src/gold/build_gold.py`.
5. Atualizar este documento sempre que mudar `src/silver/common.py`, `src/gold/config.py` ou as consultas de `src/gold/build_gold.py`.
