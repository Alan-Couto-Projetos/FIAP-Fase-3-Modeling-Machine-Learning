# Runbook — Monitoramento e resposta a incidentes

## Escopo e responsável

O monitor `src.monitoring.pipeline_monitor` é independente dos consumidores e roda no host com Docker Compose acessível. O responsável designado para este projeto é o operador/engenheiro de dados, que configura o destinatário `ALERT_TO`, acompanha as notificações, investiga, recupera e confirma normalização. Não existe plantão 24 h comprovado. O monitor precisa estar em execução; se o host inteiro estiver desligado, não há alerta externo garantido.

## Operação

A partir da raiz, em manutenção planejada: `python -m src.monitoring.pipeline_monitor --mode maintenance --interval 60 --output reports/monitoring`. Esse modo espera Kafka e PostgreSQL saudáveis e observa novos relatórios; não exige consumidores ativos. No período de operação integral, usar `--mode active` em vez de `maintenance`, somente após os cinco serviços estarem ativos. Executar uma única instância por diretório de estado. `--once` realiza uma verificação; `--baseline` apenas na primeira execução em diretório sem estado, para não disparar incidentes históricos de relatório. Não apagar o estado para silenciar incidentes. Ctrl+C encerra a execução manual; em produção, configurar supervisão/agendamento externo (não implementado nesta entrega).

Saídas: `reports/monitoring/alerts.jsonl` e `monitor_state.json`. O monitor identifica containers ausentes/parados, infraestrutura sem healthcheck saudável e novos relatórios com status de erro ou ilegíveis dentre os padrões monitorados. Incidentes de serviço repetidos são suprimidos; a normalização registra recuperação. Falhas de relatórios são eventos pontuais, não incidentes persistentes. A alteração de modo não prova recuperação técnica de um serviço. O monitor não mede lag/DLQ automaticamente nesta versão. `docker compose ps -a`, `kafka-consumer-groups.sh --describe` e offsets dos tópicos DLQ são diagnósticos complementares somente de leitura.

## Canal de notificação

Sem `ALERT_SMTP_HOST`, o monitor emite console e JSONL (`console_only`), sem entrega remota. Para SMTP com STARTTLS, configurar `ALERT_SMTP_HOST`, `ALERT_SMTP_PORT` (padrão 587), `ALERT_SMTP_USER`, `ALERT_SMTP_PASSWORD`, `ALERT_FROM`, `ALERT_TO` no ambiente do processo; nunca versionar senhas. `smtp_accepted` significa aceitação pelo servidor SMTP, não garante chegada à caixa de entrada. Conferir recebimento e registrar evidência redigida. `smtp_failed` registra tipo de erro e fica pendente para nova tentativa no próximo ciclo. Evitar rodar uma segunda instância no mesmo diretório. Em falhas/crashes no envio, duplicação de e-mail ainda pode ocorrer.

## Resposta

| Ocorrência | Ação do responsável |
|---|---|
| Kafka/PostgreSQL indisponível | Conferir Docker, healthcheck e logs; restaurar serviço sem apagar volumes ou offsets. |
| Consumidor inesperadamente parado | Conferir ExitCode, logs, lag e falha original; iniciar somente após resolver causa e conferir estado. |
| Quality Gate ou relatório de falha | Verificar relatório e regra bloqueante; preservar Gold anterior; corrigir dados/código em ambiente isolado. |
| Ingestão ou publicação BigQuery com erro | Conferir job ID, erro, credenciais/permissões e custos; não republicar indiscriminadamente. |
| DLQ crescente ou lag persistente | Inspecionar offsets e logs sem consumir/confirmar mensagens; investigar causa antes de replay. |
| SMTP falhou | Conferir configuração, STARTTLS, permissões e caixa de entrada; não divulgar segredos. |

Registrar horário, componente, evidência, diagnóstico, ação e confirmação. Não usar `docker compose down -v`, reset de offsets ou exclusão de snapshots para recuperar falhas. Quando o serviço esperado voltar a ficar saudável, verificar a recuperação e fechar o incidente com o responsável.

## Evidências de 30/11/2026

Modo maintenance: 0 incidentes e exit 0. Ensaio active em diretório isolado, com cinco serviços intencionalmente encerrados: cinco alertas CRITICAL e exit 1; segunda verificação sem cinco alertas adicionais. Testes unitários originais: 6/6 local e Docker. Isso comprova detecção do estado real em cenário controlado e persistência, não uma falha inesperada em produção. Entrega SMTP e execução periódica real ainda requerem evidência. A revisão adicional do monitor exige revalidação do teste de falha de relatório. Nenhum teste precisa parar Kafka/PostgreSQL ou reiniciar consumidores operacionais.
