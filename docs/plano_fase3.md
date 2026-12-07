# Planejamento do Tech Challenge - Fase 3

## 1. Identificação

- Projeto: Predição e Inteligência Analítica para Alfabetização no Brasil
- Instituição: FIAP
- Início: 05/12/2026
- Base de engenharia: Fase 2 consolidada
- Tag de referência: fase2-concluida
- Commit de referência: 6c7996a

## 2. Objetivo geral

Desenvolver uma solução de Ciência de Dados e Machine Learning
capaz de prever a condição de alfabetização dos alunos avaliados
e produzir inteligência analítica para apoiar políticas públicas
educacionais.

## 3. Objetivos específicos

- Identificar fatores associados à alfabetização.
- Desenvolver um modelo supervisionado de classificação.
- Estimar riscos educacionais em nível municipal.
- Identificar municípios com características semelhantes.
- Construir cenários relacionados ao cumprimento de metas futuras.
- Produzir visualizações e informações estratégicas.
- Garantir reprodução, rastreabilidade e interpretabilidade.

## 4. Fontes de dados

### Base consolidada

- fact_alunos
- dim_municipio
- dim_uf
- gold_indicador_municipio
- gold_indicador_uf
- gold_indicador_brasil
- gold_comparacao_metas_municipio
- gold_comparacao_metas_uf
- gold_comparacao_metas_brasil
- gold_evolucao_alfabetizacao

As metas futuras também serão recuperadas das fontes Silver
originais, preservando anos-alvo, redes e versões.

### Fontes complementares propostas

- IBGE: população municipal.
- IBGE: PIB municipal.
- INEP: Censo Escolar.

A disponibilidade das fontes foi investigada preliminarmente.
A ingestão e integração serão implementadas nesta fase.

## 5. Produtos analíticos propostos

- gold_contexto_municipal
- gold_contexto_escolar
- gold_ml_alunos
- gold_metas_futuras
- gold_risco_educacional_municipio
- gold_clusters_municipios
- gold_projecao_metas

Os nomes e contratos definitivos serão validados durante
as respectivas etapas de desenvolvimento.

## 6. Estratégia metodológica

A unidade inicial de análise será o aluno avaliado.

A variável-alvo será a condição de alfabetização, respeitando
a semântica do dicionário oficial e os critérios de elegibilidade.

A análise exploratória orientará a seleção dos atributos
e a formulação das hipóteses analíticas.

A estratégia inicial contempla:

- Separação temporal entre treino e teste.
- Validação interna considerando grupos de escolas.
- Auditoria dos identificadores e prevenção de data leakage.
- Imputação de valores faltantes.
- Transformação de atributos numéricos.
- Codificação de atributos categóricos.
- Integração do pré-processamento ao modelo.
- Controle de aleatoriedade e registro de parâmetros.

O momento de previsão será definido explicitamente.
Os atributos deverão estar disponíveis naquele momento.

## 7. Modelagem proposta

- DummyClassifier como referência mínima.
- Regressão logística como modelo candidato interpretável.
- HistGradientBoostingClassifier como candidato adicional.
- K-Means para análise de similaridade territorial.

A escolha dos modelos finais dependerá da análise exploratória,
da validação estatística e dos recursos computacionais.

## 8. Avaliação

- Accuracy.
- Balanced accuracy.
- Precision.
- Recall.
- F1-score.
- ROC-AUC.
- PR-AUC.
- Matriz de confusão.
- Avaliação de calibração das probabilidades.
- Avaliação de desempenho por grupos relevantes.

Os resultados serão registrados somente após a execução real
dos experimentos.

## 9. Interpretabilidade

Serão investigados coeficientes da regressão logística,
importância de atributos e outras técnicas apropriadas.

A utilização de SHAP será avaliada conforme o modelo escolhido
e o custo computacional.

Associações encontradas não serão tratadas automaticamente
como relações causais.

## 10. Inteligência estratégica

A solução deverá abordar:

1. Fatores associados ao desempenho de alfabetização.
2. Municípios com maior risco educacional estimado.
3. Regiões com características semelhantes.
4. Riscos relacionados ao cumprimento de metas futuras.
5. Atributos com maior influência nas previsões.

As probabilidades previstas não equivalem ao ICA oficial.

As projeções futuras serão tratadas como cenários condicionais,
considerando a limitação do histórico disponível.

## 11. Etapas de desenvolvimento

| Etapa | Entrega | Estado |
|---|---|---|
| 01 | Planejamento | Em desenvolvimento |
| 02 | Auditoria da Gold | Pendente |
| 03 | Ingestão complementar | Pendente |
| 04 | Silver complementar | Pendente |
| 05 | Gold analítica | Pendente |
| 06 | Análise exploratória | Pendente |
| 07 | Engenharia de atributos | Pendente |
| 08 | Pré-processamento | Pendente |
| 09 | Modelagem supervisionada | Pendente |
| 10 | Otimização e avaliação | Pendente |
| 11 | Interpretabilidade | Pendente |
| 12 | Risco educacional | Pendente |
| 13 | Agrupamento territorial | Pendente |
| 14 | Projeções e metas futuras | Pendente |
| 15 | Visualizações | Pendente |
| 16 | Validação integrada | Pendente |
| 17 | Documentação final | Pendente |
| 18 | Vídeo executivo | Pendente |
| 19 | Encerramento | Pendente |

## 12. Versionamento

A tag fase2-concluida identifica a base de engenharia de dados
anterior ao desenvolvimento da Fase 3.

Cada etapa será desenvolvida em branch específica, com commits
incrementais, publicação no GitHub e Pull Request.

A integração à main deverá ocorrer após revisão e validação.

Não serão versionados:

- Credenciais.
- Microdados.
- Bancos de dados operacionais.
- Arquivos de backup.
- Relatórios operacionais sensíveis.
- Artefatos que permitam identificar alunos.

Resultados agregados e visualizações sanitizadas poderão ser
versionados após revisão de segurança.

## 13. Critérios de aceitação

Cada etapa deverá apresentar, quando aplicável:

- Código-fonte organizado.
- Testes automatizados.
- Resultados de execução.
- Documentação das decisões.
- Evidências de validação.
- Preservação da base operacional da Fase 2.
- Commit e publicação no GitHub.
- Pull Request revisado.

## 14. Entregáveis finais

- Repositório Git completo.
- Código-fonte organizado.
- Notebooks ou scripts analíticos.
- Pipeline reproduzível.
- Documentação técnica.
- README detalhado.
- Análises e visualizações.
- Vídeo executivo de até cinco minutos.

## 15. Referência acadêmica

Tech Challenge - Fase 3, FIAP.
Predição e Inteligência Analítica para Alfabetização no Brasil.

Requisitos analisados nas páginas 2 a 8 do enunciado oficial.
