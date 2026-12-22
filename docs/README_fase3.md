# Tech Challenge FIAP — Predição e inteligência analítica para alfabetização no Brasil

## Contexto e objetivo

A alfabetização infantil orienta políticas públicas de educação. A Fase 3
reaproveita a engenharia de dados da Fase 2 para investigar associações
educacionais e territoriais e avaliar, de maneira retrospectiva, um modelo
supervisionado para o alvo binário `alfabetizado` (1 = sim, 0 = não).
O foco é inteligência territorial para planejamento e investigação, não decisões
individuais automatizadas nem inferência causal.

## Dados

Gold histórica da Fase 2 (Indicador Criança Alfabetizada, dimensões territoriais,
metas e alunos), enriquecida com contexto municipal de população, PIB e valor
adicionado (IBGE), além de infraestrutura e matrículas do Censo Escolar (Inep),
via Base dos Dados. A Bronze e Silver complementares e a Gold analítica são
separadas dos conjuntos operacionais originais.
Snapshot analítico: `60d74b02185e45d792e958871d670158`.
Desenvolvimento 2023: 1.502.809 avaliações válidas de aluno-ano em 4.871 municípios;
holdout temporal 2024: 1.851.852 registros em 5.517 municípios.

## Pipeline e decisão de modelagem

1. Auditoria da Gold histórica, ingestão complementar e construção da Gold analítica.
2. EDA 2023 (perfil, estatística descritiva, distribuições, correlações, associações).
3. Governança temporal: 27 candidatos, 24 contextuais elegíveis, dois excluídos
   e um bloqueado; seis derivados, grupos A/B/C com 24/29/30 atributos.
4. Validação cruzada aninhada por município, cinco folds externos e três internos
   por externo. Transformações ajustadas no treino de cada fold; 2024 reservado.
5. Baseline de prevalência, regressão logística, Random Forest e Gradient Boosting.
6. Random Forest B selecionada para otimização por desempenho OOF e definição
   prévia da configuração principal; calibração sigmoidal e limiar 0,60 congelados.
7. Avaliação temporal autorizada, uma inferência definitiva após recuperação
   documentada de exceção contextual, sem reajuste.
8. Interpretabilidade, risco agregado, KMeans territorial, cenários condicionais
   e dashboard integrado.

## Métricas e interpretação

A Random Forest otimizada e calibrada obteve Log Loss OOF de 0,664094,
contra 0,679016 do baseline. Em 2024: 0,658714 contra 0,674280 do baseline,
ROC AUC 0,600164, Balanced Accuracy 0,571293 (limiar 0,60).
O ganho é modesto; não justifica uso prospectivo, triagem individual ou inferência
de causalidade. Consulte a tabela completa em [resultados auditados](resultados_fase3.md).

## Insights e aplicação em políticas públicas

- Risco contextual 2023 ponderado de 41,4070% versus 41,6142% observado;
  grupos territoriais identificam diferenças de escala e risco, não diagnósticos individuais.
- Cluster 2 reúne 1.945 municípios com 44,7744% de risco ponderado;
  os resultados auxiliam a levantar hipóteses sobre necessidades territoriais.
- Dos 5.352 municípios da rede Municipal, 1.937 ficariam abaixo da meta 2030
  mesmo no cenário hipotético de +4 pontos percentuais ao ano.
- Importância de variáveis e explicações podem orientar estudos e coleta de
  evidências, não estabelecer efeitos de intervenções.

## Limitações e evolução

Os contextos são compartilhados por município; alunos avaliados não equivalem a
todos os matriculados. Disponibilidade histórica exata não comprovada. As
explicações, risco e agrupamentos são in-sample; cenários são condicionais,
não previsões. Populações e redes distintas não podem ser comparadas diretamente.
Não foram usadas variáveis categóricas como preditores por governança; não se
alega execução de encoding categórico. Decomposição por caminho é alternativa
a SHAP, não SHAP. Para evoluir: reconstruir snapshots point-in-time, ampliar
séries temporais, avaliar novos períodos independentes, melhorar discriminação,
calibração, equidade e avaliar intervenções sob desenho causal apropriado.

## Navegação

- [Relatório técnico](relatorio_tecnico_fase3.md)
- [Reprodutibilidade e execução segura](reprodutibilidade_fase3.md)
- [Matriz de requisitos do desafio](matriz_requisitos_fase3.md)
- [Validação integrada e rastreabilidade](validacao_integrada_fase3.md)
- [Progresso das 19 etapas](progresso_documentacao_fase3.md)

O vídeo executivo e o encerramento são etapas posteriores. Dados, relatórios
locais e o modelo binário não são redistribuídos neste pacote.
