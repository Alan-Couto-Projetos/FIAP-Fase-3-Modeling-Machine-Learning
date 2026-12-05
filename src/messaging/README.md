# Messaging — Comunicação Assíncrona com Apache Kafka

## 1. Objetivo

O módulo `messaging` implementa a comunicação assíncrona entre as etapas da arquitetura Medallion, utilizando Apache Kafka como mecanismo de mensageria.

A comunicação por eventos permite desacoplar a ingestão, a transformação e a publicação dos dados, possibilitando que cada etapa seja executada por consumidores independentes.

O fluxo contempla:

- Publicação de eventos após a ingestão de arquivos na camada Bronze;
- Consumo dos eventos para geração de metadados;
- Transformação e validação dos dados na camada Silver;
- Publicação de eventos após a disponibilização dos dados Silver;
- Construção e publicação dos produtos Gold no BigQuery;
- Tratamento de falhas, retentativas e encaminhamento para Dead Letter Queue (DLQ);
- Registro de auditoria dos eventos processados.

## 2. Arquitetura de mensageria

A comunicação entre as camadas ocorre por meio de tópicos Kafka.

```text
                 INGESTÃO
                     |
                     v
              Arquivo na Bronze
                     |
                     v
             Producer de ingestão
                     |
                     v
          Kafka: ingestion.completed
                     |
          +----------+-----------+
          |                      |
          v                      v
   Consumer Metadata      Consumer Silver
          |                      |
          v                      v
   metadata.json          Transformação Silver
                                 |
                                 v
                         Validação da Silver
                                 |
                       +---------+---------+
                       |                   |
                    Sucesso               Falha
                       |                   |
                       v                   v
                silver.published       silver.dlq
                       |
                       v
                 Gold Consumer
                       |
                       v
                 build_gold()
                       |
                       v
                publish_all_gold()
                       |
                       v
                  BigQuery
```

O consumidor de metadados e o consumidor Silver recebem mensagens do tópico `ingestion.completed`, cada um com seu próprio grupo de consumidores.

O consumidor Gold recebe eventos do tópico `silver.published`.

## 3. Estrutura dos arquivos

Os componentes de mensageria estão organizados no pacote `src/messaging`.

| Arquivo | Responsabilidade |
|---|---|
| `producer.py` | Publicação de eventos de ingestão no Kafka |
| `schemas.py` | Definição do contrato dos eventos de ingestão |
| `consumer.py` | Consumo dos eventos de ingestão e geração de metadados |
| `silver_consumer.py` | Transformação, validação e publicação de eventos Silver |
| `gold_consumer.py` | Construção da Gold e publicação dos produtos no BigQuery |

## 4. Produtor de eventos — producer.py

O módulo `producer.py` implementa a publicação de mensagens utilizando a biblioteca `confluent_kafka`.

A função `publicar_evento(evento)` recebe um dicionário contendo os dados do evento e publica a mensagem no tópico:

```text
ingestion.completed
```

### Funcionamento

1. Inicializa o produtor Kafka utilizando a variável de ambiente `KAFKA_BOOTSTRAP_SERVERS`.
2. Utiliza `localhost:9092` como valor padrão.
3. Publica o evento no tópico `ingestion.completed`.
4. Utiliza o nome do dataset como chave da mensagem.
5. Serializa o evento para JSON e codifica o conteúdo em UTF-8.
6. Executa `flush(timeout=10)` para aguardar a entrega das mensagens pendentes.
7. Encerra a execução com erro caso existam mensagens não confirmadas após o timeout.

A chave baseada no dataset permite agrupar mensagens relacionadas ao mesmo conjunto de dados conforme as regras de particionamento do Kafka.

## 5. Contrato dos eventos — schemas.py

O módulo `schemas.py` centraliza a estrutura dos eventos de ingestão.

A função `criar_evento_ingestao()` gera um identificador único utilizando UUID e registra o horário de criação em UTC.

### Estrutura do evento

```json
{
  "event_id": "uuid-do-evento",
  "event_type": "bronze.file.ingested",
  "dataset": "dados_alunos",
  "file_path": "caminho/do/arquivo.csv",
  "ingestion_timestamp": "2026-10-22T12:00:00+00:00",
  "status": "completed"
}
```

### Campos

| Campo | Descrição |
|---|---|
| `event_id` | Identificador único do evento |
| `event_type` | Tipo do evento publicado |
| `dataset` | Nome do dataset ingerido |
| `file_path` | Caminho do arquivo na Bronze |
| `ingestion_timestamp` | Data e hora da ingestão em UTC |
| `status` | Situação informada pelo produtor |

O tipo `bronze.file.ingested` identifica eventos relacionados à disponibilização de arquivos na camada Bronze.

## 6. Consumidor de metadados — consumer.py

O consumidor de metadados recebe os eventos do tópico `ingestion.completed` e executa a geração de metadados dos arquivos CSV.

### Configuração Kafka

| Parâmetro | Configuração |
|---|---|
| Tópico | `ingestion.completed` |
| Consumer Group | `metadata-generator` |
| `auto.offset.reset` | `earliest` |
| `enable.auto.commit` | `False` |
| Bootstrap padrão | `localhost:9092` |

### Inicialização

Antes de iniciar o consumo contínuo, o consumidor:

1. Localiza os arquivos CSV existentes na Bronze;
2. Gera os metadados iniciais dos arquivos encontrados;
3. Executa as validações estruturais;
4. Executa a validação de valores nulos;
5. Executa a validação de duplicidades;
6. Executa a validação de relacionamentos;
7. Executa as regras de negócio;
8. Gera o perfil das colunas.

Essa rotina permite processar arquivos já existentes na Bronze, mesmo que tenham sido disponibilizados antes da inicialização do consumidor.

### Processamento dos eventos

Para cada mensagem recebida:

1. Decodifica o payload em UTF-8;
2. Converte o conteúdo JSON em um objeto Python;
3. Verifica se o tipo de evento é `bronze.file.ingested`;
4. Resolve o caminho do arquivo informado;
5. Verifica se o arquivo está localizado dentro da camada Bronze;
6. Confirma a existência do arquivo;
7. Identifica o dataset;
8. Determina a fonte e o modo de ingestão;
9. Executa `gerar_metadata()`;
10. Confirma o offset Kafka somente após a geração bem-sucedida dos metadados.

### Identificação das fontes

O consumidor diferencia a origem dos dados:

| Dataset | Fonte | Modo de ingestão |
|---|---|---|
| `dados_alunos` | Google BigQuery / INEP via Base dos Dados | `bigquery` |
| Demais datasets | Base dos Dados / INEP | `basedosdados_csv` |

### Tratamento de falhas

O consumidor utiliza confirmação manual de mensagens.

Caso ocorra uma falha durante o processamento, a mensagem não é confirmada, permitindo que permaneça disponível para reprocessamento conforme o comportamento do grupo de consumidores e a configuração de offsets.

O código atual não implementa uma DLQ própria para esse consumidor.

## 7. Consumidor Silver — silver_consumer.py

O consumidor Silver realiza o processamento orientado a eventos da camada Bronze para a camada Silver.

Sua responsabilidade é transformar os arquivos recebidos, validar os resultados e publicar eventos somente após a conclusão bem-sucedida do processamento.

### Configuração Kafka

| Parâmetro | Configuração |
|---|---|
| Tópico de origem | `ingestion.completed` |
| Consumer Group | `silver-transformer` |
| Tópico de publicação | `silver.published` |
| Tópico de erros | `silver.dlq` |
| `auto.offset.reset` | `earliest` |
| `enable.auto.commit` | `False` |
| Bootstrap padrão | `kafka:9092` |

As configurações de tópicos e parâmetros de retentativa podem ser ajustadas por variáveis de ambiente.

### Fluxo de processamento

O consumidor executa as seguintes etapas:

1. Recebe o evento `bronze.file.ingested`;
2. Valida o formato e os campos do evento;
3. Verifica se o arquivo pertence à camada Bronze;
4. Confirma a existência do arquivo;
5. Verifica se o dataset está configurado;
6. Identifica o evento por `event_id` ou calcula uma identidade baseada no caminho e conteúdo do arquivo;
7. Executa a transformação Bronze → Silver;
8. Avalia o resultado da transformação;
9. Verifica a existência do arquivo de saída;
10. Executa a validação da Silver;
11. Registra o resultado na auditoria;
12. Publica o evento de disponibilização da Silver;
13. Confirma o offset da mensagem original.

O consumidor não aceita validar um arquivo antigo como se fosse o resultado da transformação atual: exige que o transformador retorne `output_path` ou `arquivo_destino` e verifica a existência desse arquivo.

### Validação de qualidade

A função `validar_resultado()` verifica:

- Formato do retorno das funções de transformação e validação;
- Status da execução;
- Existência de violações bloqueantes;
- Validade das taxas de correspondência dos joins;
- Atendimento ao percentual mínimo de correspondência.

O limiar de correspondência é configurado pela variável:

```text
SILVER_MIN_JOIN_MATCH_RATE
```

Valor padrão:

```text
0.95
```

Assim, quando a validação fornece métricas de correspondência dos joins, taxas inferiores a 95% bloqueiam a publicação dos dados.

### Retentativas

Falhas transitórias podem ser reprocessadas de acordo com os parâmetros:

| Variável | Padrão | Descrição |
|---|---:|---|
| `SILVER_MAX_ATTEMPTS` | 3 | Número máximo de tentativas |
| `SILVER_RETRY_BACKOFF_SECONDS` | 2 | Intervalo-base entre tentativas |

O intervalo é progressivo, calculado pela multiplicação do valor-base pelo número da tentativa.

Exemplo com os valores padrão:

| Tentativa | Espera antes da próxima tentativa |
|---|---:|
| 1 | 2 segundos |
| 2 | 4 segundos |

Eventos inválidos e violações de qualidade bloqueantes não são repetidos indefinidamente, pois não são tratados como falhas transitórias.

### Dead Letter Queue — DLQ

Após falha permanente ou esgotamento das tentativas, o consumidor encaminha a mensagem para:

```text
silver.dlq
```

O payload da DLQ contém:

- Identificador do evento;
- Tipo `silver.processing.failed`;
- Data e hora da falha em UTC;
- Número de tentativas;
- Descrição do erro;
- Evento original;
- Payload original;
- Tópico de origem;
- Partição;
- Offset Kafka.

O offset original somente é confirmado depois que a publicação na DLQ é concluída com sucesso.

Se a publicação na DLQ falhar, a mensagem original não é confirmada, permitindo uma nova tentativa de processamento.

### Auditoria

Os eventos processados são registrados em:

```text
reports/silver_events.jsonl
```

O arquivo utiliza o formato JSON Lines, acrescentando um registro por linha sem sobrescrever as execuções anteriores.

Os principais status registrados são:

| Status | Significado |
|---|---|
| `validated` | Transformação e validação concluídas |
| `committed` | Offset Kafka confirmado |
| `retry` | Falha transitória com possibilidade de nova tentativa |
| `invalid` | Evento inválido |
| `blocked` | Processamento bloqueado por qualidade |
| `dead_lettered` | Evento encaminhado à DLQ |

O arquivo também registra informações de execução, como dataset, caminhos de entrada e saída, quantidade de linhas, tentativa, tópico, partição e offset, quando disponíveis.

### Reconciliação inicial da Silver

Antes de iniciar o consumo contínuo, a função `reconciliar_silver_ausente()` verifica os datasets configurados.

Para cada dataset:

1. Localiza o arquivo correspondente na Bronze;
2. Verifica se existe uma Silver válida;
3. Reprocessa o dataset quando a Silver está ausente ou inválida;
4. Valida o arquivo gerado;
5. Confirma que todos os datasets foram reconciliados.

Após a reconciliação, publica um evento de lote no tópico `silver.published`.

### Eventos de publicação Silver

O consumidor publica dois formatos de evento.

**Publicação individual:**

```json
{
  "event_id": "uuid-do-evento",
  "event_type": "silver.dataset.published",
  "dataset": "dados_alunos",
  "output_path": "data/silver/dados_alunos/dados_alunos.csv",
  "published_at_utc": "2026-10-22T12:00:00+00:00"
}
```

**Publicação em lote:**

```json
{
  "event_type": "silver.batch.published",
  "event_id": "hash-dos-datasets",
  "datasets": [
    "dados_alunos",
    "municipio",
    "uf"
  ],
  "published_at_utc": "2026-10-22T12:00:00+00:00"
}
```

O evento individual identifica a publicação de um dataset. O evento em lote sinaliza a conclusão da reconciliação dos datasets configurados.

## 8. Consumidor Gold — gold_consumer.py

O consumidor Gold recebe eventos publicados pela camada Silver e coordena a construção e publicação dos produtos analíticos.

### Configuração Kafka

| Parâmetro | Configuração |
|---|---|
| Tópico de origem | `silver.published` |
| Consumer Group | `gold-builder` |
| `auto.offset.reset` | `earliest` |
| `enable.auto.commit` | `False` |
| Bootstrap padrão | `kafka:9092` |

A variável `GOLD_KAFKA_TOPIC` permite alterar o tópico de origem, enquanto `GOLD_KAFKA_GROUP_ID` permite configurar o grupo de consumidores.

### Produtos Gold esperados

O consumidor verifica a disponibilidade dos dez produtos:

| Produto | Descrição |
|---|---|
| `dim_uf` | Dimensão de unidades federativas |
| `dim_municipio` | Dimensão de municípios |
| `fact_alunos` | Fato de dados dos alunos |
| `gold_indicador_municipio` | Indicadores de alfabetização municipal |
| `gold_indicador_uf` | Indicadores de alfabetização por UF |
| `gold_indicador_brasil` | Indicadores nacionais |
| `gold_comparacao_metas_municipio` | Comparação municipal entre metas e resultados |
| `gold_comparacao_metas_uf` | Comparação estadual entre metas e resultados |
| `gold_comparacao_metas_brasil` | Comparação nacional entre metas e resultados |
| `gold_evolucao_alfabetizacao` | Evolução dos indicadores de alfabetização |

### Reconciliação da Gold

A função `reconciliar_gold_ausente()` verifica se cada produto possui arquivos Parquet disponíveis no diretório correspondente.

São considerados ausentes ou inválidos os produtos que:

- Não possuem diretório;
- Não possuem arquivos Parquet;
- Possuem arquivos Parquet vazios.

Quando há produtos ausentes ou inválidos, o consumidor executa `build_gold()` para reconstruir a camada.

Após a reconstrução, realiza uma nova verificação dos dez produtos esperados.

### Publicação inicial no BigQuery

Antes de iniciar o consumo contínuo, o módulo:

1. Reconcilia a camada Gold;
2. Executa `publish_all_gold()`;
3. Verifica se o resultado contém dez confirmações de publicação.

Essa etapa permite reconciliar os produtos Gold com o BigQuery durante a inicialização.

### Processamento dos eventos Silver

O consumidor aceita dois tipos de evento:

- `silver.dataset.published`;
- `silver.batch.published`.

Para eventos individuais, exige `event_id` e `dataset`.

Para eventos em lote, exige `event_id` e uma lista não vazia em `datasets`.

Após validar o evento, executa:

1. `build_gold()` para construir e validar os produtos analíticos;
2. `publish_all_gold()` para publicar os produtos no BigQuery;
3. Confirmação manual do offset Kafka somente após a execução das etapas anteriores.

Eventos de outros tipos são ignorados e confirmados.

Em caso de falha na construção ou publicação, o consumidor registra o erro e encerra a execução com código de retorno `1`, sem confirmar a mensagem. O reprocessamento dependerá da reinicialização do consumidor e da disponibilidade do offset.

## 9. Política de confirmação das mensagens

Os consumidores utilizam:

```python
"enable.auto.commit": False
```

Isso desabilita a confirmação automática de offsets e permite controlar quando uma mensagem é considerada processada.

| Consumidor | Momento da confirmação |
|---|---|
| Metadata | Após gerar os metadados |
| Silver | Após transformar, validar e publicar o evento Silver |
| Gold | Após construir a Gold e publicar os produtos no BigQuery |

Essa estratégia reduz o risco de confirmar uma mensagem antes da conclusão das operações associadas.

**Importante:** a confirmação manual não garante, isoladamente, processamento exatamente uma vez. Em caso de falha entre a execução de uma operação e o commit do offset, a mensagem pode ser processada novamente. Por isso, operações de transformação e publicação devem considerar idempotência e controle de duplicidades.

## 10. Variáveis de ambiente

As principais variáveis utilizadas pelo módulo são:

| Variável | Padrão | Finalidade |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` ou `kafka:9092`, conforme o módulo | Endereço dos brokers Kafka |
| `KAFKA_INGESTION_TOPIC` | `ingestion.completed` | Tópico de eventos da Bronze |
| `KAFKA_SILVER_PUBLISHED_TOPIC` | `silver.published` | Tópico de publicação Silver |
| `KAFKA_DLQ_TOPIC` | `silver.dlq` | Tópico de mensagens com falha |
| `SILVER_MAX_ATTEMPTS` | `3` | Máximo de tentativas Silver |
| `SILVER_RETRY_BACKOFF_SECONDS` | `2` | Intervalo-base de retentativa |
| `SILVER_MIN_JOIN_MATCH_RATE` | `0.95` | Correspondência mínima dos joins |
| `GOLD_KAFKA_GROUP_ID` | `gold-builder` | Grupo de consumidores Gold |
| `GOLD_KAFKA_TOPIC` | `silver.published` | Tópico consumido pela Gold |

Os endereços `localhost:9092` e `kafka:9092` dependem do ambiente de execução. Em execução dentro da rede Docker, utiliza-se normalmente o nome do serviço Kafka. Fora da rede Docker, utiliza-se o endereço exposto ao host.

## 11. Dependências

O módulo utiliza principalmente:

- `confluent-kafka`: comunicação com Apache Kafka;
- `json`: serialização e desserialização de eventos;
- `hashlib`: geração de identificadores baseados em hash;
- `uuid`: geração de identificadores únicos;
- `pathlib`: manipulação e validação de caminhos;
- `datetime`: registro de timestamps;
- `logging_config`: configuração centralizada de logs.

As funções de transformação, validação e publicação são importadas dos respectivos módulos Bronze, Silver e Gold.

## 12. Execução

Os comandos abaixo pressupõem que a execução seja realizada na raiz do projeto e que as dependências estejam instaladas.

### Consumidor de metadados

```bash
python -m src.messaging.consumer
```

### Consumidor Silver

```bash
python -m src.messaging.silver_consumer
```

### Consumidor Gold

```bash
python -m src.messaging.gold_consumer
```

### Publicação de evento

O produtor é chamado pelos módulos de ingestão após a disponibilização do arquivo na Bronze.

A infraestrutura Kafka deve estar disponível antes da inicialização dos consumidores.

## 13. Logs e monitoramento

Os componentes utilizam a configuração centralizada de logs por meio de:

```python
configurar_logger()
```

Os logs permitem acompanhar:

- Inicialização e encerramento dos consumidores;
- Recebimento e processamento de eventos;
- Publicação e confirmação de mensagens;
- Falhas de comunicação com Kafka;
- Retentativas;
- Violações de qualidade;
- Encaminhamento para DLQ;
- Reconciliação das camadas;
- Publicação dos produtos Gold no BigQuery.

A auditoria persistente específica do consumidor Silver é armazenada em `reports/silver_events.jsonl`.

## 14. Limitações e pontos de atenção

- O consumidor de metadados não possui DLQ nem política própria de retentativas.
- O consumidor Gold não possui DLQ nem retentativas internas; em caso de falha, encerra o processo sem confirmar o evento.
- O consumidor Silver possui retentativas e DLQ, mas a auditoria JSONL não funciona como mecanismo transacional de deduplicação.
- A confirmação manual de offsets permite reprocessamento, mas não assegura processamento exatamente uma vez.
- A reconciliação inicial Silver publica um evento em lote após verificar os datasets.
- A reconciliação inicial Gold e a publicação inicial no BigQuery acontecem na importação do módulo, antes da função principal de consumo.
- O código de publicação inicial Gold verifica a quantidade de resultados retornados por `publish_all_gold()`. A confirmação individual da integridade de cada tabela depende do contrato dessa função.
- A existência de tópicos como `silver.published` e `silver.dlq` precisa ser garantida pela configuração da infraestrutura Kafka.
- A disponibilidade dos dados no BigQuery depende da execução bem-sucedida do módulo de publicação e das credenciais configuradas.

## 15. Resultado esperado

O módulo Messaging permite integrar as etapas da arquitetura Medallion por meio de eventos assíncronos.

O fluxo implementado contempla:

- Ingestão Bronze com publicação de eventos;
- Geração de metadados por consumidor;
- Processamento e validação orientados a eventos na Silver;
- Auditoria e encaminhamento de falhas para DLQ na Silver;
- Publicação de eventos de conclusão da Silver;
- Construção e publicação dos produtos Gold no BigQuery.

Com essa estrutura, as etapas de processamento deixam de depender exclusivamente de chamadas sequenciais entre módulos e passam a utilizar eventos Kafka como mecanismo de integração.