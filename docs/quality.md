# Qualidade dos Dados — `quality.md`

## 1. Objetivo

A camada de qualidade centraliza verificações sobre os arquivos CSV da camada Bronze, identificando problemas de leitura, estrutura, valores ausentes, duplicidades e integridade referencial.

Os módulos analisam os arquivos em `data/bronze` e geram relatórios JSON em `reports`, além de registrar informações por meio do sistema de logging do projeto.

As verificações implementadas neste conjunto de módulos são:

- **Perfil de colunas:** contabiliza valores nulos e preenchidos e apresenta exemplos de valores distintos.
- **Validação de nulos:** mede a ausência de valores por coluna e identifica campos obrigatórios com valores ausentes, quando configurados.
- **Validação de duplicidades:** identifica registros repetidos por linha completa ou por chaves de negócio, quando configuradas.
- **Validação de relacionamentos:** compara chaves de tabelas filhas com chaves existentes nas tabelas de referência, desde que os relacionamentos sejam configurados.
- **Validação estrutural:** verifica a existência e a integridade básica dos arquivos CSV, a codificação, o delimitador, o cabeçalho, os nomes das colunas e a consistência do número de campos por registro.
- **Regras de negócio:** mencionadas na inicialização do consumidor Bronze, mas sua implementação precisa ser documentada separadamente com base em `validate_rules_bussiness`.

## 2. Localização dos dados e relatórios

| Item | Caminho |
|---|---|
| Dados de entrada | `data/bronze/` |
| Perfil das colunas | `reports/perfil_colunas.json` |
| Relatório de valores nulos | `reports/nulos_report.json` |
| Relatório de duplicidades | `reports/duplicidades_report.json` |
| Relatório de relacionamentos | `reports/relacionamentos_report.json` |
| Relatório estrutural | `reports/estrutura_report.json` |

Os relatórios são gerados em formato JSON, permitindo consulta posterior por pessoas ou por outros componentes da pipeline. Os arquivos utilizam nomes fixos, portanto novas execuções podem sobrescrever os resultados anteriores.

## 3. Perfil de colunas

**Módulo:** `src/quality/perfil_coluna`

O perfil percorre os arquivos CSV encontrados recursivamente em `data/bronze` e gera um resumo de cada arquivo.

### 3.1. Leitura e interpretação

O módulo:

1. Tenta ler o arquivo utilizando `utf-8-sig` e, em seguida, `cp1252`.
2. Detecta o delimitador entre vírgula, ponto e vírgula, tabulação e pipe.
3. Lê os registros e identifica os cabeçalhos.
4. Conta valores nulos e preenchidos por coluna.
5. Registra até cinco exemplos distintos de valores preenchidos por coluna.
6. Salva os resultados em `reports/perfil_colunas.json`.

### 3.2. Critérios utilizados

São considerados nulos os valores vazios ou iguais, desconsiderando maiúsculas e minúsculas, a:

- `null`
- `none`
- `nan`
- `n/a`
- `na`
- `nat`

O valor vazio também é considerado nulo.

O perfil é **diagnóstico**: contabiliza valores e gera exemplos, mas não define, por si só, se um arquivo está aprovado ou reprovado.

Se ocorrer uma exceção durante a análise de um arquivo, o erro é registrado no resultado daquele arquivo e o processamento continua com os demais.

## 4. Validação estrutural

**Módulo:** `src/quality/validate_structure`

A validação estrutural verifica se os arquivos CSV podem ser lidos e se mantêm uma estrutura consistente entre o cabeçalho e os registros.

### 4.1. Verificações realizadas

O módulo executa as seguintes verificações:

1. Confirma que o caminho existe e corresponde a um arquivo.
2. Consulta o tamanho do arquivo e reprova arquivos com zero bytes.
3. Tenta decodificar o arquivo integralmente utilizando `utf-8-sig` e, em seguida, `cp1252`.
4. Detecta o delimitador entre vírgula, ponto e vírgula, tabulação e pipe.
5. Lê o cabeçalho utilizando o módulo `csv` do Python.
6. Identifica nomes de colunas vazios.
7. Identifica nomes de colunas duplicados, considerando diferenças de maiúsculas e minúsculas e espaços externos.
8. Percorre os registros para detectar erros de leitura e linhas com quantidade de campos diferente da quantidade de colunas do cabeçalho.
9. Conta registros, linhas vazias e linhas estruturalmente inconsistentes.
10. Registra até dez exemplos de linhas com quantidade incorreta de campos.

A leitura utiliza `csv.reader` com `strict=True`, permitindo identificar determinados erros de formatação do CSV durante o processamento.

### 4.2. Estatísticas produzidas

O relatório individual contém:

- Caminho do arquivo.
- Status da validação.
- Erros e avisos encontrados.
- Tamanho em bytes.
- Codificação identificada.
- Delimitador utilizado.
- Quantidade de colunas.
- Quantidade de registros.
- Quantidade de linhas vazias.
- Quantidade de linhas com número incorreto de campos.
- Lista de nomes das colunas.
- Exemplos de linhas inconsistentes, quando encontrados.

### 4.3. Critérios de aprovação

| Status | Critério |
|---|---|
| `aprovado` | Nenhum erro estrutural foi identificado. Avisos isolados não alteram o status. |
| `reprovado` | Arquivo inexistente ou vazio, codificação não reconhecida, cabeçalho ausente, nomes de colunas vazios ou duplicados, falha de leitura ou quantidade incorreta de campos em uma ou mais linhas. |

A ausência de registros de dados, quando o arquivo possui cabeçalho, gera um aviso, mas não reprova automaticamente o arquivo.

A impossibilidade de identificar o delimitador também gera um aviso: o módulo utiliza a vírgula como alternativa. Se essa escolha resultar em inconsistências estruturais, elas poderão levar à reprovação.

### 4.4. Relatório consolidado

A função `validar_todos_csvs()` percorre os arquivos `*.csv` encontrados recursivamente em `data/bronze`, executa a validação individual e consolida os resultados.

O relatório `reports/estrutura_report.json` contém:

- Data e hora da execução, com fuso local.
- Diretório validado.
- Total de arquivos analisados.
- Quantidade de arquivos aprovados.
- Quantidade de arquivos reprovados.
- Resultados individuais de cada arquivo.

O consolidado considera aprovado um arquivo cujo status individual seja `aprovado`. Os demais resultados são contabilizados como reprovados.

**Limitação:** essa validação verifica a consistência estrutural dos CSVs, mas não confirma, por si só, se todas as colunas esperadas por um dataset estão presentes ou se seus valores respeitam regras semânticas de negócio.

## 5. Validação de valores nulos

**Módulo:** `src/quality/validate_null`

A validação examina os registros de cada CSV, calculando a quantidade de valores ausentes por coluna.

### 5.1. Estatísticas produzidas

Para cada arquivo, o relatório apresenta:

- Quantidade de registros analisados.
- Quantidade de colunas.
- Total de valores nulos.
- Quantidade de colunas que possuem nulos.
- Quantidade de linhas com pelo menos um valor nulo.
- Quantidade de linhas com número de campos diferente do cabeçalho.
- Quantidade e percentual de nulos por coluna.
- Indicação de coluna obrigatória.
- Exemplos de números de linha que contêm valores nulos.

As linhas totalmente vazias são ignoradas na contagem de registros. Se uma linha tiver menos campos que o cabeçalho, os campos ausentes são contabilizados como nulos. Linhas com mais campos que o cabeçalho são sinalizadas na estatística estrutural.

### 5.2. Critérios de aprovação

O módulo define três estados:

| Status | Critério |
|---|---|
| `aprovado` | Nenhum erro encontrado e nenhum valor nulo contabilizado. |
| `atencao` | Há valores nulos, mas não foram identificados erros bloqueantes. |
| `reprovado` | Foi identificado algum erro, como arquivo inexistente, arquivo vazio, falha de leitura ou nulos em coluna obrigatória configurada. |

Nulos em colunas opcionais geram avisos. Nulos em colunas obrigatórias geram erros.

**Limitação da configuração atual:** `COLUNAS_OBRIGATORIAS = {}`. Portanto, nenhuma coluna está definida como obrigatória neste módulo. Até que esse dicionário seja preenchido, a validação não reprova um arquivo por conter nulos em colunas específicas; esses nulos serão tratados como avisos.

O relatório é salvo em `reports/nulos_report.json`.

## 6. Validação de duplicidades

**Módulo:** `src/quality/validate_duplicated`

A validação identifica registros repetidos nos CSVs da Bronze. Ela remove espaços no início e no fim de cada campo antes de comparar os registros, mas não converte letras para minúsculas nem altera o conteúdo interno dos valores.

### 6.1. Métodos de identificação

O método padrão é `linhas_completas`: considera duplicados os registros cujos valores de todas as colunas são iguais após a remoção de espaços externos.

O código também permite utilizar `chaves_de_negocio`, comparando apenas as colunas configuradas em `CHAVES_DUPLICIDADE`.

Entretanto, **`CHAVES_DUPLICIDADE = {}` está vazio**. Assim, na configuração apresentada, a comparação é feita pela linha completa, e não por chaves de negócio.

O identificador de cada registro é calculado com SHA-256 a partir de uma representação JSON dos valores normalizados.

### 6.2. Estatísticas produzidas

O relatório contém:

- Quantidade de registros considerados.
- Quantidade de registros únicos.
- Quantidade de registros duplicados.
- Quantidade de grupos duplicados.
- Percentual de registros duplicados.
- Exemplos de duplicidades, limitados a dez ocorrências registradas.
- Método utilizado e chaves configuradas.
- Erros e avisos de leitura ou estrutura.

Linhas totalmente vazias são ignoradas. Registros com quantidade de campos diferente da esperada geram avisos e não são comparados para duplicidade. Quando chaves de negócio estão configuradas, registros com todas as colunas-chave vazias não são usados para declarar duplicidade.

### 6.3. Critérios de aprovação

| Status | Critério |
|---|---|
| `aprovado` | Nenhum erro de validação e nenhuma duplicidade encontrada. |
| `atencao` | Foram encontrados registros duplicados, sem erros de validação. |
| `reprovado` | Há erros como arquivo ausente, arquivo vazio, cabeçalho inválido, colunas duplicadas no cabeçalho ou falha de leitura. |

A presença de duplicidades, por si só, não altera o status para `reprovado`: ela gera `atencao`.

O relatório consolidado é salvo em `reports/duplicidades_report.json`.

**Observação:** o módulo identifica duplicidades, mas não remove registros nem altera os CSVs originais.

## 7. Validação de relacionamentos

**Módulo:** `src/quality/validate_relationship`

A validação foi estruturada para verificar a integridade referencial entre datasets da Bronze.

Cada relacionamento define:

- Nome do relacionamento.
- Dataset filho e coluna que contém a chave.
- Dataset pai e coluna de referência.

O módulo reúne os arquivos de cada dataset, carrega as chaves não vazias da tabela pai e verifica se as chaves preenchidas da tabela filha possuem correspondência.

Os valores são normalizados pela remoção de espaços externos. O código preserva zeros à esquerda e diferenças entre letras maiúsculas e minúsculas.

### 7.1. Resultados produzidos

Para cada relacionamento, são contabilizados:

- Arquivos filhos e pais utilizados.
- Quantidade de chaves distintas da tabela pai.
- Registros filhos analisados.
- Registros com chave vazia.
- Registros sem correspondência.
- Exemplos de chaves vazias e sem correspondência.
- Erros e avisos.

### 7.2. Critérios de aprovação

| Status | Critério |
|---|---|
| `aprovado` | Nenhum erro e nenhuma chave filha vazia. |
| `atencao` | Há chaves filhas vazias, sem outros erros. |
| `reprovado` | A tabela filha ou pai não foi encontrada, uma coluna configurada não existe, ocorreu falha de leitura ou existem chaves preenchidas sem correspondência na tabela pai. |

Chaves vazias geram avisos e não são contabilizadas como chaves sem correspondência.

### 7.3. Estado atual e limitação

A configuração apresentada contém:

`RELACIONAMENTOS = []`

Consequentemente, a função `validar_todos_relacionamentos()` não executa verificações de integridade referencial. Ela registra um aviso de que não existem relacionamentos configurados e gera um relatório com zero relacionamentos.

Para ativar a validação, é necessário confirmar os nomes reais das colunas e preencher a configuração com os relacionamentos efetivos entre os datasets.

O relatório é salvo em `reports/relacionamentos_report.json`.

## 8. Matriz consolidada de critérios

| Verificação | Aprovação | Atenção | Reprovação |
|---|---|---|---|
| Perfil de colunas | Não aplica status de aprovação | Não aplica status de aprovação | Erros são registrados por arquivo, sem status formal de qualidade |
| Estrutura | Arquivo estruturalmente consistente, sem erros | Avisos, como delimitador não identificado ou linhas vazias | Arquivo inválido, cabeçalho ausente, colunas vazias ou duplicadas, falha de leitura ou número incorreto de campos |
| Valores nulos | Nenhum nulo ou erro | Nulos em colunas opcionais | Erros de leitura ou nulos em colunas obrigatórias configuradas |
| Duplicidades | Nenhuma duplicidade ou erro | Registros duplicados | Erros de arquivo, cabeçalho ou leitura |
| Relacionamentos | Todas as chaves filhas preenchidas encontram correspondência | Chaves filhas vazias | Chaves sem correspondência ou falha de validação |

A matriz descreve o comportamento dos módulos apresentados, não uma regra global que combine automaticamente todos os relatórios.

## 9. Execução e integração

Os módulos possuem funções próprias para executar as verificações individualmente ou em lote:

- `main()` em `src/quality/perfil_coluna`.
- `validar_todos_csvs()` em `src/quality/validate_structure`.
- `validar_todos_nulos()` em `src/quality/validate_null`.
- `validar_duplicatas()` em `src/quality/validate_duplicated`.
- `validar_todos_relacionamentos()` em `src/quality/validate_relationship`.

O consumidor de metadados da Bronze também chama rotinas de qualidade durante sua inicialização, conforme a configuração descrita no módulo de mensageria.

A execução dessas verificações gera relatórios e logs, mas a existência dos relatórios não comprova que todos os resultados foram utilizados como condição obrigatória para impedir a publicação dos dados.

## 10. Limitações conhecidas

1. **Colunas obrigatórias:** `COLUNAS_OBRIGATORIAS` está vazio na validação de nulos.
2. **Chaves de negócio:** `CHAVES_DUPLICIDADE` está vazio; a validação compara linhas completas.
3. **Relacionamentos:** `RELACIONAMENTOS` está vazio; não há validação referencial efetiva com a configuração apresentada.
4. **Perfil não bloqueante:** o perfil de colunas é diagnóstico e não estabelece um critério formal de aprovação.
5. **Relatórios sobrescritos:** os relatórios utilizam caminhos fixos e não constituem, por si só, um histórico imutável de execuções.
6. **Regras de negócio:** precisam ser documentadas com base na implementação de `validate_rules_bussiness`.
7. **Validação estrutural:** verifica a consistência física do CSV, mas não substitui as verificações de esquema e semântica específicas de cada dataset.
8. **Bloqueio de publicação:** a execução das verificações não demonstra, isoladamente, que todas elas bloqueiam a publicação na pipeline. Esse comportamento deve ser confirmado no código que coordena a validação e a publicação.
9. **Política global de aprovação:** os módulos possuem status e critérios próprios; não foi demonstrada uma política única que combine automaticamente todos os relatórios e defina a aprovação final da Bronze.

## 11. Evoluções recomendadas

Para tornar a camada de qualidade mais consistente e demonstrável:

- Configurar as colunas obrigatórias de cada dataset com base no esquema real.
- Definir quais duplicidades são proibidas e, quando aplicável, configurar chaves de negócio.
- Ativar e testar os relacionamentos entre as seis entidades da Bronze.
- Definir explicitamente quais verificações são bloqueantes e quais são informativas.
- Avaliar a integração do relatório estrutural com o fluxo de publicação.
- Persistir resultados por execução, preservando histórico e permitindo auditoria.
- Criar testes com arquivos inválidos para demonstrar reprovação e verificar se a publicação é realmente bloqueada.
- Registrar métricas de qualidade e relacioná-las aos eventos e às execuções da pipeline.
