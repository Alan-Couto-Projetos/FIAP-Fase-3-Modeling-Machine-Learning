# Evidências de validação — Base de engenharia de dados

**Data de consolidação:** 05/12/2026

## Regressão acumulada

| Indicador | Resultado |
|---|---:|
| Testes previstos | 151 |
| Testes aprovados | 151 |
| Testes restantes na última rodada | 28 |
| Testes aprovados na última rodada | 28 |
| Código de saída da última rodada | 0 |

## Integração PostgreSQL

| Operação | Código de saída |
|---|---:|
| Criação da rede temporária | 0 |
| Criação do PostgreSQL temporário | 0 |
| Validação da conexão e configuração | 0 |
| Testes de controle de estado | 0 |
| Testes de integração Gold/PostgreSQL | 0 |
| Remoção do PostgreSQL temporário | 0 |
| Remoção da rede temporária | 0 |

## Integridade operacional

| Indicador | Resultado |
|---|---:|
| Arquivos anteriores | 29 |
| Arquivos posteriores | 29 |
| Divergências SHA256 | 0 |
| Datasets no snapshot validado | 7 |

## Auditoria lógica do streaming

| Indicador | Resultado |
|---|---:|
| Eventos persistidos | 10.492 |
| Identificadores distintos | 10.492 |
| Eventos oficiais | 10.439 |
| Eventos simulados | 53 |
| Divergências temporais Gold | 0 |
| Latências inválidas | 0 |

## Escopo e limitações

A regressão foi executada em etapas complementares, utilizando testes isolados e integração com PostgreSQL temporário.

Os testes finais não exigiram uma nova publicação no BigQuery nem o reprocessamento dos dados operacionais.

Esta documentação apresenta resultados agregados e sanitizados. Os relatórios brutos permanecem no ambiente local, evitando a exposição de credenciais, caminhos pessoais e microdados educacionais.

A reprodução por clonagem e a execução do GitHub Actions constituem verificações posteriores à publicação inicial.

## Publica??o e integra??o cont?nua

| Indicador | Resultado |
|---|---|
| Commit inicial | 56347a2 |
| Arquivos versionados no commit inicial | 109 |
| Publica??o da branch main | Aprovada |
| GitHub Actions | Aprovado |
| Constru??o da imagem Docker | Aprovada |
| Valida??o das depend?ncias | Aprovada |
| Execu??o dos testes isolados | Aprovada |
| Dura??o do workflow | 53 segundos |
| Avisos do workflow | 1, aguardando revis?o |

A execu??o remota corresponde aos testes selecionados
pelo workflow, n?o ? regress?o integral de 151 testes
nem ? execu??o completa do pipeline operacional.
