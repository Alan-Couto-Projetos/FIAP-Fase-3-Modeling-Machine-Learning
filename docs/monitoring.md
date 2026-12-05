# Monitoramento e investigação de falhas

## 1. Objetivo

Este documento descreve como acompanhar a execução da plataforma de dados, localizar registros de log e investigar falhas durante a ingestão, o processamento e a publicação das camadas Bronze, Silver e Gold.

O monitoramento utiliza logs gerados pela aplicação e pelos serviços executados em Docker Compose. Os registros ajudam a identificar erros, reconstruir a sequência de execução e localizar a etapa que precisa de investigação.

**Importante:** o registro de logs, por si só, não comprova a existência de alertas automáticos, métricas persistentes de desempenho ou monitoramento de latência ponta a ponta. Esses recursos precisam ser avaliados separadamente.

## 2. Configuração do logging

A configuração central está implementada em `src/monitoring/logging_config`.

A função `configurar_logger(nome, pasta)` cria um logger com as seguintes características:

| Propriedade | Comportamento |
|---|---|
| Nível mínimo | `INFO` |
| Destinos | Arquivo e console |
| Formato | Data/hora, nível, nome do logger e mensagem |
| Codificação do arquivo | UTF-8 |
| Modo de escrita | Acrescenta registros ao arquivo existente (`append`) |
| Diretório | `src/monitoring/<pasta>/` |
| Extensão | `.log` |

O diretório é criado automaticamente quando necessário. O nome do logger segue o formato `<pasta>.<nome>`.

Exemplo de formato de registro:

```text
2026-10-27 12:00:00,000 | INFO | messaging.consumer | Consumidor iniciado
```

Esse exemplo é ilustrativo; não representa um evento real observado no ambiente.

### 2.1 Prevenção de handlers duplicados

A função verifica `logger.handlers` antes de adicionar novos handlers. Isso evita a adição repetida de saídas quando o mesmo logger é configurado novamente no mesmo processo.

O logger também utiliza `propagate = False`, impedindo que seus registros sejam propagados para loggers ancestrais.

### 2.2 Limitações da configuração atual

O módulo fornecido não implementa:

- Rotação ou retenção automática dos arquivos de log.
- Envio de notificações por e-mail, mensagem ou outro canal.
- Exportação centralizada dos logs.
- Métricas de duração, volume processado ou latência.
- Alertas baseados em limites operacionais.

O nível `INFO` também significa que registros emitidos em níveis inferiores, como `DEBUG`, não serão registrados por esse logger.

## 3. Onde localizar os logs

Os arquivos são gravados em subpastas de:

```text
src/monitoring/
```

O caminho específico depende dos argumentos `nome` e `pasta` utilizados por cada componente. O módulo de configuração não define sozinho os nomes de todos os arquivos; para identificá-los, consulte as chamadas de `configurar_logger` nos módulos da aplicação.

Além dos arquivos da aplicação, os serviços Docker disponibilizam logs pelo próprio Docker Compose.

## 4. Acompanhamento dos serviços

Execute os comandos a partir da raiz do projeto, onde está localizado o `docker-compose.yml`.

### 4.1 Verificar os serviços

```powershell
docker compose ps
```

Verifique quais serviços estão em execução, quais encerraram e quais apresentam problemas de saúde.

Um contêiner encerrado não indica necessariamente uma falha: serviços executados como tarefas pontuais também podem terminar normalmente. Compare o estado com o comportamento esperado do serviço.

### 4.2 Consultar os logs recentes

```powershell
docker compose logs --tail=100
```

Para acompanhar os registros em tempo real:

```powershell
docker compose logs -f
```

Para investigar um serviço específico:

```powershell
docker compose logs --tail=200 consumer
docker compose logs --tail=200 bronze-watcher
docker compose logs --tail=200 silver-consumer
docker compose logs --tail=200 gold-consumer
docker compose logs --tail=200 kafka
```

Os nomes precisam corresponder aos serviços definidos no Compose. Se houver divergência, confira os nomes apresentados por `docker compose ps`.

Para sair do acompanhamento contínuo, pressione `Ctrl+C`. Isso interrompe a visualização, não necessariamente os contêineres.

### 4.3 Investigar encerramentos e reinicializações

```powershell
docker compose ps -a
docker compose logs --timestamps --tail=300 silver-consumer
```

Procure mensagens de exceção, falhas de conexão, encerramentos inesperados e repetição de erros. Quando necessário, examine o estado de um contêiner específico:

```powershell
docker inspect fase_2-silver-consumer-1
```

O nome exato do contêiner pode variar. Use `docker compose ps -a` para descobrir o nome atual.

## 5. Como reconhecer e investigar falhas

### 5.1 Ingestão Bronze

**Sinais a investigar:**
- Arquivo CSV ausente ou vazio.
- Falha ao ler o arquivo ou gerar metadados.
- Evento de ingestão não publicado ou não processado.
- Arquivo presente na Bronze, mas sem o processamento esperado.

**Procedimento:**

1. Confirme se o CSV está na pasta esperada em `data/bronze/`.
2. Verifique se o arquivo é legível e se possui cabeçalho.
3. Consulte os logs do `bronze-watcher` e do `consumer`.
4. Verifique se houve publicação e consumo do evento no tópico `ingestion.completed`.
5. Confira a existência do `metadata.json` correspondente e dos relatórios de qualidade.

A presença do arquivo não comprova, isoladamente, que o evento Kafka foi consumido nem que todas as validações foram concluídas.

### 5.2 Mensageria Kafka

**Sinais a investigar:**
- Erros de conexão com o broker.
- Consumidor sem processamento de eventos.
- Mensagens repetidas ou eventos enviados para a fila de mensagens problemáticas.
- Falha de publicação de eventos.

**Procedimento:**

1. Verifique se o serviço Kafka está saudável:

   ```powershell
   docker compose ps
   ```

2. Consulte os logs do Kafka e do consumidor afetado.
3. Confira as variáveis de ambiente relacionadas a `KAFKA_BOOTSTRAP_SERVERS` e aos tópicos utilizados.
4. Verifique se produtor e consumidor utilizam endereços acessíveis a partir dos respectivos contêineres.
5. Para eventos da Silver, consulte o arquivo de auditoria `reports/silver_events.jsonl` e investigue registros de falha, nova tentativa ou envio para a DLQ.

O comportamento dos consumidores inclui confirmação manual de mensagens após determinadas etapas de processamento. Por isso, erros repetidos podem estar relacionados à ausência de confirmação, a novas tentativas ou à falha no tratamento de um evento. Confirme a causa nos registros antes de intervir.

### 5.3 Processamento Silver

**Sinais a investigar:**
- Transformação rejeitada por problemas de dados.
- Arquivo de saída ausente.
- Falha na validação.
- Evento bloqueado ou encaminhado para `silver.dlq`.

**Procedimento:**

1. Consulte os logs do `silver-consumer`.
2. Verifique o arquivo de auditoria `reports/silver_events.jsonl`.
3. Identifique o dataset, o caminho do arquivo e o identificador do evento, quando disponíveis.
4. Consulte os relatórios de transformação e validação gerados pela aplicação.
5. Confirme se o arquivo correspondente foi publicado em `data/silver/`.
6. Se houver erro de qualidade, determine se a causa é estrutural, de conversão, de regra de negócio ou de relacionamento.

Não substitua automaticamente um arquivo Silver existente após uma falha. A transformação foi projetada para preservar a saída anterior quando detecta problemas bloqueantes, permitindo investigar a nova tentativa sem perder a versão previamente publicada.

### 5.4 Processamento Gold

**Sinais a investigar:**
- Evento `silver.dataset.published` não processado.
- Falha na construção das tabelas analíticas.
- Um ou mais arquivos Parquet esperados ausentes.
- Erro na leitura dos dados de entrada.

**Procedimento:**

1. Consulte os logs do `gold-consumer`.
2. Verifique se o evento de publicação da Silver foi emitido.
3. Confirme a existência e a integridade dos arquivos da Silver necessários à construção.
4. Consulte os logs do processo de construção da Gold.
5. Verifique os artefatos esperados em `data/gold/`.

O consumidor Gold possui uma rotina de reconciliação para verificar artefatos ausentes e tentar reconstruir a camada. Portanto, a ausência de um arquivo deve ser investigada junto aos registros da rotina, e não interpretada isoladamente como falha definitiva.

## 6. Interpretação dos níveis de log

| Nível | Interpretação operacional |
|---|---|
| `DEBUG` | Detalhes de diagnóstico; não são registrados pelo logger configurado em `INFO`. |
| `INFO` | Eventos normais de execução, inicialização e progresso. |
| `WARNING` | Situação que merece atenção, mas que pode permitir a continuidade do processo. |
| `ERROR` | Falha que exige investigação. |
| `CRITICAL` | Falha grave, caso esse nível seja utilizado pelos componentes. |

A classificação depende de como cada módulo registra os eventos. Um `WARNING` não significa necessariamente que o processamento foi concluído com sucesso, e a ausência de `ERROR` não garante que todas as etapas foram executadas.

## 7. Checklist para investigação

Ao encontrar uma falha, siga esta sequência:

1. **Identifique a etapa:** Bronze, Kafka, Silver ou Gold.
2. **Registre o contexto:** horário aproximado, serviço, dataset e arquivo afetado.
3. **Consulte os logs:** examine as mensagens anteriores e posteriores ao erro.
4. **Localize a causa:** arquivo ausente, configuração, conectividade, qualidade ou transformação.
5. **Verifique os resultados:** metadados, relatórios de qualidade, auditoria e artefatos produzidos.
6. **Avalie o impacto:** determine se a execução foi bloqueada, parcialmente concluída ou se uma saída anterior foi preservada.
7. **Corrija a causa antes de repetir:** evite reinicializações ou exclusões de arquivos sem entender o problema.
8. **Confirme a recuperação:** execute novamente o fluxo necessário e verifique os resultados.

## 8. Limitações e melhorias recomendadas

O sistema de logging oferece registros locais para investigação, mas não constitui, isoladamente, uma solução completa de observabilidade.

Para fortalecer o monitoramento da plataforma, recomenda-se:

- Implementar rotação e retenção de logs.
- Registrar identificadores de correlação dos eventos entre Bronze, Silver e Gold.
- Persistir métricas por execução, incluindo duração, linhas de entrada e saída e status.
- Medir a latência entre a produção e o consumo de eventos.
- Configurar alertas para falhas, filas de mensagens problemáticas e atrasos excessivos.
- Consolidar os registros em um painel centralizado.
- Criar procedimentos de recuperação e testes que demonstrem falhas e alertas.

Essas melhorias devem ser consideradas pendências até que sua implementação e funcionamento sejam comprovados.

## 9. Resumo

O procedimento básico de investigação é consultar o estado dos contêineres, examinar os logs do serviço responsável e confrontar os registros com os artefatos e relatórios produzidos pela pipeline.

A configuração atual de logging fornece registros em arquivo e console no nível `INFO`. Recursos como alertas automáticos, retenção de logs, métricas de execução e monitoramento de latência precisam ser documentados como implementados somente após verificação no código e no ambiente.