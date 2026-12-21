# Etapa 08.5 — Dependências, regressão e rastreabilidade

## Validação já observada no projeto

- Etapa 07: 179 testes locais e CI/merge aprovados.
- Etapa 08.1: 20 testes e divisões reais aprovados.
- Etapas 08.2/08.3: 17 testes e 6 auditorias reais aprovados.
- Total observado até 08.3: 216 testes.
- 29 arquivos históricos de referência e 29 atuais, 0 divergências SHA256,
  conforme PowerShell do usuário em 20/12/2026.
- Ambiente .venv, Python 3.11.7, pip check sem conflitos, scikit-learn 1.8.0,
  NumPy 2.4.6, SciPy 1.17.1, pandas 2.2.3, DuckDB 2.0.0, PyArrow 26.0.0,
  joblib 1.6.0, threadpoolctl 3.8.0, cloudpickle 3.1.3.

## Validação desta entrega

22 testes unitários sintéticos executados com sucesso no ambiente de entrega.
O JSON real de contrato e os JSON reais de splits/smoke fornecidos pelo usuário
foram verificados em separado: SHA256, identidade, cardinalidades, mapa de
municípios, 5+15 folds e seis auditorias conciliadas. Não se reabriu o Parquet
real e não se repetiu a etapa 08.1 nem o smoke real nesta entrega.
O relatório de smoke anterior não contém hashes próprios da cadeia de
insumos/código; o gate fixa o hash do relatório, cruza com contrato e splits,
verifica os insumos em disco e o código anterior. Não se afirma uma prova
criptográfica de que o smoke foi gerado sob a versão exata da .venv atual.

Pendente no repositório real: executar 20 módulos, 238 testes esperados
(216 + 22), sem falhas ou skips, confirmar a cadeia SHA256 antes/depois e
aprovação remota do CI. O log detalhado da regressão fica em
reports/analytics/preparacao_ml/, protegido pelo Gitignore.
O gate escreve somente novos relatórios, sem sobrescrever anteriores.
Não executa SQL BigQuery nem modifica histórico Gold ou bases operacionais.
O teste de hash histórico não prova integridade de containers, volumes
externos, offsets Kafka ou serviços remotos, que não são tocados.

## Dependências e CI

Novo requirements-ml.txt com cinco pins; não regravar requirements-lock.txt,
não alterar Python global, Dockerfile, Docker Compose, streaming ou volumes.
O ambiente local já contém os pins. O gate verifica todos os pins históricos
e de ML e executa pip check. O workflow real foi fornecido em 21/12/2026 e usa Docker. A correção
mantém os quatro steps originais e os 29 módulos anteriores intactos.
Acrescenta três steps: construir a imagem pipeline-testes-ml:ci derivada da
imagem pipeline-testes:ci, verificar pip check e executar os quatro módulos
novos isoladamente, sem rede. Dockerfile.ml instala dependências ML com
constraints do lock; o Dockerfile operacional permanece inalterado.
O patch verifica o inventário completo confirmado, é idempotente e bloqueia
configurações parciais ou divergentes. O gate registra também SHA256 de ambos
os Dockerfiles. O YAML real, a sintaxe Bash e as chamadas Docker simuladas
foram validados; a construção efetiva e execução no GitHub Actions ainda
estão pendentes. Nenhum container operacional foi iniciado ou modificado.

## Progresso das 19 etapas

Situação em 20/12/2026: 07/19 integradas (36,84%); etapa 08 em andamento,
08.1 a 08.3 aprovadas localmente, 08.4/08.5 entregues e aguardando regressão
real e integração. Após merge da 08: 8/19 (42,11%).

| Etapa | Situação |
|---|---|
| 01 Planejamento | Integrada |
| 02 Auditoria Gold | Integrada |
| 03 Ingestão complementar | Integrada |
| 04 Silver complementar | Integrada |
| 05 Gold analítica | Integrada |
| 06 EDA | Integrada |
| 07 Engenharia de atributos / preparação ML | Integrada (92a7641) |
| 08 Pré-processamento ML | Em andamento; 08.4/08.5 pendentes de validação local e CI |
| 09 Modelagem supervisionada | Pendente |
| 10 Otimização e avaliação | Pendente |
| 11 Interpretabilidade | Pendente |
| 12 Risco educacional | Pendente |
| 13 Agrupamento territorial | Pendente |
| 14 Projeções e metas futuras | Pendente |
| 15 Visualizações | Pendente |
| 16 Validação integrada | Pendente |
| 17 Documentação final | Pendente |
| 18 Vídeo executivo | Pendente |
| 19 Encerramento | Pendente |

## Evidencias finais da Etapa 08

Data: 21/12/2026.

- Modulos testados localmente: 20.
- Testes aprovados: 238.
- Arquivos operacionais preservados: 29.
- Divergencias SHA256: 0.
- Configuracao do CI Docker: concluida.
- Regressao local: aprovada.
- Aprovacao remota do CI: pendente.
- Treinamento autorizado: false.

Relatorio:
auditoria_preprocessamento_2023_0480b9a69dad47eaa301a358f8aee83c.json

