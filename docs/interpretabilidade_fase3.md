# Etapa 11 — Interpretabilidade do modelo congelado

## Objetivo e escopo
Explicar a Random Forest B_enriquecida congelada na Etapa 10:
29 candidatos, 64 arvores, calibrador sigmoidal e limiar 0.60.
Fonte: desenvolvimento 2023, 1502809 registros e 4871 municipios.
A mesma probabilidade contextual e atribuida a todos os registros de um
municipio. O resultado e descritivo in-sample, nao medida de generalizacao.
O holdout 2024 permanece fora da analise. Nao ha treino, ajuste de
preprocessamento/calibrador, nova selecao de modelo ou consulta BigQuery.

## 11.1 — Importancia global
Usa a reducao de impureza (MDI) da floresta ajustada. O mapeamento
preserva nomes e ordem do contrato, incluindo atributos removidos pelo
VarianceThreshold com importancia zero. A soma das importancias dos
atributos mantidos deve ser 1. MDI pode favorecer variaveis de maior
cardinalidade e dividir importancia entre variaveis correlacionadas.

## 11.2 — Permutacao municipal
Cada linha representa um municipio e suas contagens de classes;
nao se expande a base individual. Cinco permutacoes com semente 42,
mesmas permutacoes para cada atributo/bloco. Desloca os valores
transformados de um municipio inteiro; mantem alvo, pesos e modelo.
Metrica: aumento de Log Loss calibrado relativamente a referencia
in-sample. Produz uma media ponderada pela quantidade de registros
e uma media de perdas municipais com pesos iguais. Desvio padrao
amostral entre repeticoes e apenas variabilidade Monte Carlo, nao IC.
Valores negativos sao preservados. Permutacao individual pode criar
combinacoes economicamente incoerentes, em especial com razoes.
Como sensibilidade adicional, permuta conjuntamente o bloco
territorial/economico (populacao, PIB, VA e participacoes) e o
bloco escolar (demais candidatos e razoes escolares). Isso conserva
as relacoes dentro de cada bloco, nao entre blocos, e nao garante
coerencia contrafactual completa.

## 11.3 — Explicabilidade por caminho
Para cada arvore, parte da probabilidade de classe 1 no no raiz e
acumula a diferenca entre probabilidades de filho e pai no atributo
usado na divisao. A media entre as arvores e aditiva em probabilidade
bruta; verifica-se a reconstrucao contra predict_proba (erro maximo
1e-10). A calibracao sigmoidal e nao linear e nao e decomposta.
Publicam-se medias assinadas e absolutas, ponderadas e municipais,
e tres perfis contextuais anonimos selecionados por rank de
probabilidade (minimo, mediano e maximo, sem selecao por alvo).
Nao e SHAP, nem tem propriedades de Shapley. Foi escolhida como
alternativa explicita de interpretabilidade, sem novas dependencias.
O desafio recomenda Feature Importance e SHAP; esta implementacao
cobre Feature Importance, permutacao e uma decomposicao verificavel
alternativa a SHAP. Nenhuma atribuicao constitui efeito causal,
avaliacao individual ou recomendacao de intervencao.

## 11.4 — Visualizacao e auditoria
Dashboard HTML local com ranking de MDI, permutacao e contribuicoes,
incluindo perfis anonimos. Manifesto inclui todas as repeticoes,
contribuicoes, verificacoes, hashes e regressao. Preflight valida
o recibo real da auditoria 10 (SHA256 fixado), o log de 424 testes,
modelo e congelamento, codigo 10 integrado a origin/main, cadeia
anterior, ambiente, 29 arquivos operacionais e workflow 10.
Le os recibos de 2024 para rastreabilidade, nao a particao de 2024.
O hash fisico desta particao nao e recalculado. O usuario confirmou
merge e CI 10; nao foi realizada consulta remota independente.
Ao final revalida entradas e acrescenta um passo isolado ao CI.

## Validacao
18 testes sinteticos executados e aprovados na entrega.
Recibo real 10 validado estruturalmente e por SHA256 na entrega.
Regressao esperada: 442 testes em 32 modulos. Somente sera considerada
aprovada apos execucao no repositorio real. Resultados de importancia
real, CI remoto da Etapa 11 e merge ainda pendentes.

## Evidencias finais da Etapa 11

Data: 21/12/2026.

- Registros analisados: 1502809.
- Municipios analisados: 4871.
- Atributos analisados e mantidos: 29.
- Blocos de permutacao: 2.
- Repeticoes por permutacao: 5.
- Testes novos: 18.
- Testes acumulados aprovados: 442.
- Modulos testados: 32.
- Tempo acumulado: 83,403 segundos.
- Arquivos operacionais preservados: 29.
- Novos modelos reais ajustados: 0.
- Holdout 2024 relido: nao.
- Erro maximo de aditividade: 8.326672684688674e-16.
- Regressao local: aprovada.
- Integridade dos relatorios: aprovada.
- CI remoto e merge: pendentes.

Resultados principais:

- Permutacao escolar: 0.05149828830624188.
- Permutacao territorial/economica: 0.015917167380108753.
- Principal atributo MDI: matriculas por sala utilizada.
- Principal atributo por permutacao: matriculas por sala utilizada.

Relatorios:
interpretabilidade_2023_985f96d855274509b761d4a6050e49eb.

Os resultados sao descritivos, nao causais, e restritos
ao modelo congelado e ao desenvolvimento de 2023.
