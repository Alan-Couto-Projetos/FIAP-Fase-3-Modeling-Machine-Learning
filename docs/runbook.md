# Runbook — Operação e Recuperação da Pipeline

## 1. Objetivo

Este runbook descreve os procedimentos operacionais para iniciar a pipeline, verificar serviços, investigar falhas e validar a recuperação. Os comandos são executados no PowerShell, a partir da raiz do repositório `fase_2`, onde está o `docker-compose.yml`.

> Execute primeiro os comandos de diagnóstico. Não apague volumes Kafka, arquivos de controle do watcher, relatórios ou dados existentes como tentativa genérica de correção.

## 2. Pré-requisitos

- Docker Desktop em execução.
- Docker Compose disponível.
- Repositório na versão esperada.
- Arquivos Bronze presentes em `data/bronze/`.
- Configurações e dependências instaladas na imagem dos serviços.
- Credenciais de nuvem, quando necessárias para alguma operação específica, configuradas de forma segura e não versionadas no repositório.

## 3. Inicialização e estado dos serviços

### 3.1 Iniciar os serviços

```powershell
docker compose up -d
```

### 3.2 Conferir estado

```powershell
docker compose ps
docker compose ps -a
```

Serviços esperados incluem `kafka`, `kafka-init`, `bronze-watcher`, `consumer`, `silver-consumer` e `gold-consumer`, conforme a versão do Compose.

`kafka-init` pode terminar com `Exited (0)` após executar a inicialização. Avalie seu código de saída e os logs antes de classificar o estado como erro.

### 3.3 Consultar logs

```powershell
docker compose logs --tail=200 kafka
docker compose logs --tail=200 bronze-watcher
docker compose logs --tail=200 consumer
docker compose logs --tail=200 silver-consumer
docker compose logs --tail=200 gold-consumer
```

Acompanhar logs continuamente:

```powershell
docker compose logs -f silver-consumer
```

Pressione `Ctrl+C` para encerrar somente a visualização.

## 4. Verificação dos tópicos e grupos Kafka

Consulte os tópicos existentes:

```powershell
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 --list
```

Verifique os grupos de consumidores:

```powershell
docker compose exec kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:29092 --describe --group metadata-generator
docker compose exec kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:29092 --describe --group silver-transformer
docker compose exec kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:29092 --describe --group gold-builder
```

Interpretação:
- `CURRENT-OFFSET` e `LOG-END-OFFSET` iguais, com `LAG` zero, indicam que o grupo alcançou o final do log observado para aquela partição.
- Um grupo sem offset ou sem consumidor ativo pode estar iniciando, sem eventos atribuídos ou sem ter processado mensagens ainda.
- `LAG` positivo indica mensagens ainda não consumidas pelo grupo; não identifica sozinho a causa.

Para inspecionar eventos de ingestão:

```powershell
docker compose exec kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:29092 --topic ingestion.completed --from-beginning --max-messages 20
```

Esse comando pode exibir eventos antigos e dados de caminho de arquivos. Não compartilhe sua saída publicamente sem revisar informações sensíveis.

## 5. Conferir artefatos por camada

### Bronze

```powershell
Get-ChildItem .\data\bronze -Recurse -File
```

Verifique o CSV, o diretório do dataset e o `metadata.json` correspondente.

### Silver

```powershell
Get-ChildItem .\data\silver -Recurse -File
Get-ChildItem .\reports\silver -Recurse -File
```

Verifique se o CSV tratado existe e se os relatórios de validação indicam `ok`, `atencao` ou `erro`.

### Gold

```powershell
Get-ChildItem .\data\gold -Recurse -Filter *.parquet
Get-ChildItem .\reports\gold -Recurse -File
```

A Gold gera dez produtos Parquet. Produtos particionados por ano podem consistir em diretórios com vários arquivos Parquet.

## 6. Reprocessamento controlado

### 6.1 Reexecutar a construção Gold

Depois de confirmar que os seis arquivos Silver estão presentes e validados, execute:

```powershell
docker compose run --rm --no-deps gold-consumer python -c "from src.gold.build_gold import build_gold; print(build_gold())"
```

Esse comando cria uma execução pontual usando a configuração do serviço `gold-consumer`. Ele pode substituir diretórios de produtos Gold após a conclusão de cada produto; faça cópia de segurança antes de utilizá-lo em dados que não possam ser reconstruídos.

Confirme a saída do comando, os arquivos Parquet e os relatórios `reports/gold/gold_run_metrics.jsonl` e `reports/gold/gold_run_<run_id>.json`.

### 6.2 Reprocessar Silver

A transformação isolada, se a versão do projeto tiver os módulos e configuração descritos, pode ser executada pelo serviço de aplicação que possui o código Silver:

```powershell
docker compose run --rm --no-deps consumer python -m src.silver.transform_bronze_to_silver
docker compose run --rm --no-deps consumer python -m src.silver.validate_silver
```

Confirme que esses módulos estão incluídos na imagem atual e que os caminhos configurados correspondem aos arquivos reais. O procedimento manual não substitui automaticamente a publicação de eventos Kafka nem garante que todos os consumidores downstream sejam acionados.

### 6.3 Não apagar o estado do watcher sem diagnóstico

O arquivo `data/.arquivos_publicados.json` é utilizado para lembrar assinaturas dos arquivos publicados. Excluí-lo pode fazer o watcher tratar arquivos existentes como novos e republicar eventos. Só altere esse estado em um procedimento de reprocessamento planejado, com os consumidores e possíveis duplicidades considerados.

## 7. Matriz de falhas e ações

| Sintoma | Diagnóstico inicial | Ação segura |
|---|---|---|
| Kafka indisponível ou `Connection refused` | `docker compose ps`, logs do Kafka, endereço de bootstrap e listeners | Corrigir saúde/configuração do broker; verificar que os consumidores usam `kafka:29092` na rede interna do Compose |
| Watcher ativo, mas sem eventos | Verificar arquivos, logs do watcher e `data/.arquivos_publicados.json` | Confirmar se houve alteração real no arquivo e se o watcher está configurado para o caminho correto |
| Metadados ausentes | Verificar logs do `consumer`, arquivo Bronze e evento correspondente | Corrigir erro de leitura, caminho ou geração de metadata e reprocessar conforme procedimento |
| Silver não publicada | Verificar `silver-consumer`, `reports/silver_events.jsonl`, relatórios de transformação e `silver.dlq` | Corrigir a causa de validação/conversão antes de repetir |
| Evento bloqueado por join | Verificar métricas de correspondência e chaves geográficas | Conferir zeros à esquerda, normalização de chaves, cobertura das dimensões e limiar de 95% |
| Gold ausente | Conferir seis fontes Silver, logs do `gold-consumer` e relatório de execução Gold | Validar entradas e executar construção Gold controlada |
| Código de saída 137 | Verificar limites do contêiner, memória disponível e logs | Reduzir paralelismo/volume ou ajustar limites com base em medição; não assumir que o limite interno do DuckDB é o limite total do contêiner |
| Contêiner reiniciando | `docker compose ps -a`, logs e `docker inspect` | Corrigir a primeira exceção relevante antes de reiniciar repetidamente |
| `kafka-init` encerrado com código 0 | Consultar estado e logs da tarefa | Considerar conclusão normal se os tópicos esperados existem |

## 8. Diagnóstico de um contêiner específico

```powershell
docker inspect fase_2-silver-consumer-1 --format "{{.Name}} | Status={{.State.Status}} | Reinícios={{.RestartCount}} | Erro={{.State.Error}}"
```

O nome do contêiner pode mudar. Use `docker compose ps -a` para descobrir o nome atual.

Para investigar apenas os últimos 15 minutos:

```powershell
docker compose logs --since 15m --timestamps consumer silver-consumer gold-consumer
```

Procure a primeira falha na sequência temporal, não apenas a última mensagem.

## 9. Critérios de recuperação

Considere a recuperação confirmada somente após verificar os itens aplicáveis:

- [ ] Kafka está saudável e os tópicos necessários existem.
- [ ] Os consumidores estão ativos, quando deveriam estar ativos.
- [ ] O grupo Kafka consumiu os eventos esperados ou não há atraso inexplicado.
- [ ] O arquivo Bronze está presente e os metadados foram gerados.
- [ ] A Silver foi publicada e seu relatório não apresenta bloqueios pendentes.
- [ ] Os eventos Silver foram publicados ou a falha foi registrada na DLQ.
- [ ] Os dez produtos Gold esperados existem e a execução terminou com `status = ok`.
- [ ] Os relatórios e logs da recuperação foram preservados para auditoria.

## 10. Segurança e cautelas

- Não publique credenciais, tokens, conteúdo de `.env` ou saídas de logs com dados sensíveis.
- Não use `docker compose down -v` como primeira medida: a opção `-v` remove volumes nomeados e pode apagar estado persistido do Kafka.
- Não exclua dados Bronze, Silver, Gold ou relatórios antes de avaliar dependências e capacidade de reconstrução.
- Em caso de falha repetida, preserve o `run_id`, `event_id`, dataset, horário, logs e relatório da execução.
- Registre no histórico do projeto toda alteração manual usada para recuperar o pipeline.

## 11. Limitações operacionais conhecidas

- O runbook não pressupõe alertas automáticos; a identificação de falhas depende de inspeção de logs, relatórios e estado dos serviços.
- A deduplicação exatamente uma vez não está comprovada.
- Os procedimentos manuais podem não publicar todos os eventos downstream.
- A execução atual é Docker Compose; não há neste material evidência suficiente para documentar uma recuperação de job gerenciado no GCP.
