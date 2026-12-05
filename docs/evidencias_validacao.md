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

A reprodução independente e a integração contínua foram aprovadas.

## Publicação e integração contínua

| Indicador | Resultado |
|---|---|
| Commit inicial | 56347a2 |
| Segundo commit | ecf7463 |
| Arquivos versionados | 109 |
| Publicação da branch main | Aprovada |
| Primeiro GitHub Actions | Aprovado |
| Segundo GitHub Actions | Aprovado |
| Construção da imagem Docker | Aprovada |
| Validação das dependências | Aprovada |
| Execução dos testes isolados | Aprovada |
| Duração do primeiro workflow | 53 segundos |
| Warning identificado | Node.js 20 no checkout v4 |
| Tratamento | Atualização para checkout v5 |

A atualização do checkout deve ser confirmada
pela próxima execução do workflow.

A execução remota corresponde aos testes
selecionados pelo workflow, não à regressão
integral de 151 testes nem à execução
completa do pipeline operacional.

## Reprodução independente do repositório

Validação realizada em 05/12/2026,
a partir de uma nova clonagem da branch main,
no commit ecf7463.

| Indicador | Resultado |
|---|---|
| Clonagem independente | Aprovada |
| Identidade dos commits | Aprovada |
| Arquivos versionados | 109 |
| Caminhos proibidos | 0 |
| Build Docker sem cache | Aprovado |
| Validação das dependências | Aprovada |
| Módulos de testes executados | 13 |
| Testes isolados aprovados | 115 |
| Estado final do clone | Limpo |
| Código de saída | 0 |

Os testes foram executados em containers sem acesso
à rede e sem montagem dos dados operacionais.

A validação comprova a reprodução do
ambiente de código e testes isolados, sem depender
de credenciais, microdados ou volumes operacionais locais.

A regressão acumulada de 151 testes foi validada
separadamente, incluindo testes de integração
com infraestrutura e dados de teste.

As duas contagens representam escopos distintos
de validação e não devem ser somadas
como testes únicos.
