# Arquitetura da Plataforma de Dados

## 1. Visão geral

A plataforma implementa uma arquitetura Medallion com camadas Bronze, Silver e Gold. A execução atual ocorre em contêineres Docker Compose. Kafka funciona como mecanismo de eventos entre componentes; DuckDB executa transformações e validações analíticas. O Google Cloud/BigQuery é parte da procedência da fonte de dados, mas a execução corrente descrita neste documento não deve ser interpretada como uma implantação integralmente gerenciada no GCP.

## 2. Componentes e responsabilidades

| Componente | Responsabilidade |
|---|---|
| `bronze-watcher` | Observa arquivos da Bronze e publica eventos de ingestão quando detecta arquivos novos ou alterados, conforme implementação do watcher |
| `kafka` | Broker de eventos |
| `kafka-init` | Inicializa tópicos necessários à mensageria; pode encerrar com código 0 após concluir a tarefa |
| `consumer` | Gera metadados dos arquivos Bronze e executa verificações de qualidade configuradas |
| `silver-consumer` | Consome eventos de ingestão, executa transformação e validação Silver, registra auditoria e publica evento de sucesso ou encaminha falhas à DLQ |
| `gold-consumer` | Consome eventos de publicação Silver e aciona a construção da Gold |
| DuckDB | Motor SQL para leitura de CSV, transformação, agregação, validação de joins e gravação Parquet |
| Relatórios | Persistem resultados de qualidade, auditoria, execução e métricas de Gold em arquivos locais |

## 3. Fluxo de dados e eventos

```mermaid
flowchart TD
    A[Fontes educacionais / BigQuery e CSV] --> B[Arquivos data/bronze]
    B --> C[bronze-watcher]
    C -->|bronze.file.ingested| D[(Kafka: ingestion.completed)]
    D --> E[consumer: metadados e qualidade]
    D --> F[silver-consumer]
    F --> G[Transformação DuckDB]
    G --> H[data/silver: CSV tratados]
    F -->|silver.dataset.published| I[(Kafka: silver.published)]
    F -->|falha permanente ou bloqueio| J[(Kafka: silver.dlq)]
    I --> K[gold-consumer]
    K --> L[build_gold / DuckDB]
    H --> L
    L --> M[data/gold: Parquet ZSTD]
    L --> N[reports/gold: métricas e auditoria]
```

O diagrama descreve o fluxo lógico. A fonte BigQuery é uma origem informada para os dados de alunos, mas não implica que o watcher consulte BigQuery diretamente em cada execução. Os dados são processados a partir dos arquivos disponíveis no volume do projeto.

## 4. Camadas Medallion

### 4.1 Bronze

- Local: `data/bronze/`.
- Contém os CSVs de origem organizados por dataset e diretório de ingestão.
- Os dados brutos são preservados como ponto de partida para transformações.
- Metadados incluem fonte, modo de ingestão, data/hora, tamanho, hash SHA-256, delimitador, codificação, quantidade de linhas/colunas e status inicial de qualidade.
- A existência de um arquivo não comprova que todos os consumidores tenham concluído o processamento do evento associado.

### 4.2 Silver

- Local: `data/silver/<dataset>/<dataset>.csv`.
- Utiliza DuckDB para ler CSVs diretamente, normalizar nomes, converter tipos e aplicar verificações configuradas.
- IDs são preservados como texto para evitar perda de zeros à esquerda.
- Valores nulos não são imputados automaticamente.
- A transformação usa arquivo temporário e só substitui o destino após a conclusão das verificações bloqueantes.
- Relatórios ficam em `reports/silver/`.
- O pipeline atual mantém CSV como formato da Silver.

### 4.3 Gold

- Local: `data/gold/`.
- `src/gold/build_gold.py` lê os seis CSVs Silver e cria dez produtos analíticos.
- DuckDB é configurado com limite de memória padrão de `2GB` e `2` threads, configuráveis por `GOLD_DUCKDB_MEMORY_LIMIT` e `GOLD_DUCKDB_THREADS`.
- A saída é Parquet com compressão ZSTD.
- Produtos factuais/analíticos são particionados por `ano`; as dimensões não são particionadas por ano.
- Antes de publicar os produtos, a Gold valida taxas de correspondência de joins e unicidade das chaves das dimensões.
- Métricas por execução são gravadas em `reports/gold/gold_run_metrics.jsonl` e em um JSON individual por `run_id`.

## 5. Tópicos e contratos de eventos

| Tópico | Evento / uso |
|---|---|
| `ingestion.completed` | Eventos `bronze.file.ingested`, incluindo `event_id`, `dataset`, `file_path`, `ingestion_timestamp` e `status` |
| `silver.published` | Evento de publicação de dataset Silver, consumido pelo construtor Gold |
| `silver.dlq` | Eventos encaminhados para investigação após falha permanente, bloqueio ou tentativas esgotadas |

O consumidor de metadados usa o grupo `metadata-generator`; o consumidor Silver usa `silver-transformer`; o consumidor Gold usa `gold-builder`.

### 5.1 Confirmação e falhas

- Consumidores utilizam confirmação manual de mensagens em etapas relevantes.
- O consumidor Silver possui tentativas configuradas por `SILVER_MAX_ATTEMPTS` (padrão informado no Compose: `3`) e intervalo de espera `SILVER_RETRY_BACKOFF_SECONDS` (padrão: `2` segundos).
- A Silver pode encaminhar eventos inválidos ou bloqueados para `silver.dlq`.
- A Gold possui rotina de reconciliação para reconstruir artefatos ausentes.
- Não se deve declarar processamento exatamente uma vez: a existência de `event_id` não comprova deduplicação transacional nem execução exactly-once.

## 6. Rede e execução Docker

No Compose compartilhado durante o desenvolvimento, os serviços utilizam o endereço interno `kafka:29092`. A porta `9092` é publicada no host para acesso local. Dentro dos contêineres, use o endereço interno configurado no Compose; `localhost` dentro de um contêiner aponta para o próprio contêiner, não para o broker.

Os serviços principais são iniciados com `docker compose up -d`. O `kafka-init` pode aparecer como `Exited (0)` porque é uma tarefa de inicialização que termina após criar/configurar os tópicos; isso não significa necessariamente falha.

Os diretórios do projeto são montados nos contêineres, permitindo que os arquivos de dados e relatórios persistam no diretório do host. O volume nomeado `kafka_data` persiste dados do broker, conforme a configuração do Compose.

## 7. Monitoramento e artefatos

| Caminho | Conteúdo |
|---|---|
| `src/monitoring/` | Logs de aplicação organizados por subpastas |
| `reports/` | Relatórios de qualidade e execução |
| `reports/silver_events.jsonl` | Auditoria append-only dos eventos Silver, conforme código documentado |
| `reports/gold/gold_run_metrics.jsonl` | Histórico append-only de métricas de execução Gold |
| `reports/gold/gold_run_<run_id>.json` | Métricas detalhadas de uma execução Gold |
| `data/.arquivos_publicados.json` | Estado usado pelo watcher para evitar republicar arquivos sem alteração, conforme comportamento observado/documentado |

A localização e a retenção de logs dependem dos módulos e da configuração em uso. Os relatórios locais não equivalem a um sistema centralizado de observabilidade.

## 8. GCP: estado da integração

- Projeto BigQuery citado no desenvolvimento: `arched-flame-378415`.
- A fonte de alunos é identificada como INEP via Base dos Dados e o modo de ingestão foi configurado como `bigquery`.
- A execução atual foi descrita como Docker Compose.
- Não foram fornecidas evidências de job gerenciado no GCP, ID de execução em nuvem, custo real ou implantação de armazenamento/compute gerenciado.
- Portanto, este documento não afirma que toda a pipeline está implantada e operando no GCP.

## 9. Limitações e evoluções recomendadas

1. Confirmar a configuração final do listener Kafka e os endereços de bootstrap em todos os serviços.
2. Implementar ou validar deduplicação durável por `event_id`.
3. Garantir verificação de entrega e erro nos produtores de publicação/DLQ.
4. Padronizar métricas de duração e volume entre Bronze, Silver e Gold.
5. Adicionar alertas automáticos e observabilidade centralizada.
6. Registrar evidências de uma execução real em GCP caso a avaliação exija implantação de nuvem.
