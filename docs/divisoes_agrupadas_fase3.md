# Etapa 08.1 — Divisoes de desenvolvimento agrupadas

## Escopo

Branch fase3/08-preprocessamento-ml, base main 92a7641 (PR 7).
Snapshot 60d74b02185e45d792e958871d670158.
Contrato 07.4: contrato_modelagem_53d9b21aed0f492d9c9ab54b9581b715.json,
SHA256 48080be457f28dcf3da1de3c171c7c8eee6ff34fca4080f2f9cbd392f99b16bf.

Apenas Parquet de 2023, caminho explicito e SHA256 auditado.
Cardinalidade esperada 1.502.809 alunos/ano elegiveis em 4.871 municipios;
classe 0: 625.382; classe 1: 877.427. O alvo alfabetizado e lido pelo
DuckDB somente para calcular contagens agrupadas por municipio/ano.
Nao se extraem identificadores de alunos, nem rotulos individuais,
nem atributos preditores nesta subetapa. Nao existe treino, imputacao,
normalizacao, selecao de features, nova consulta BigQuery ou leitura
do Parquet 2024. Os 29 arquivos operacionais sao auditados antes e depois.

## Algoritmo e reproducibilidade

O contrato anterior propunha estratificacao aproximada com grupos
disjuntos, 5 folds externos, 3 internos e semente 42. A implementacao
usa algoritmo guloso deterministico de balanceamento por contagem de
classes e total de registros, sem expandir a tabela para 1,5 milhao
de observacoes e sem depender de scikit-learn nesta fase. Nao e a
implementacao StratifiedGroupKFold do scikit-learn.

1. Agrupar as contagens de registros e classes 0/1 por municipio.
2. Ordenar os municipios pela maior contribuicao relativa a cada classe,
   depois pelo tamanho; usar SHA256 derivado da semente como desempate.
3. Inicializar todos os folds com um municipio e distribuir os seguintes
   minimizando o crescimento marginal da soma de cargas quadraticas
   normalizadas por contagem global da classe 0, classe 1 e total.
4. Validar cobertura, ausencia de sobreposicao, reconciliacao de registros,
   classes e grupos. Exigir ambas as classes em treino e validacao.
5. Para cada fold externo, repetir a distribuicao em 3 folds internos,
   restritos aos municipios restantes no treino externo.
6. Semente externa 42; sementes internas 43, 44, 45, 46, 47, derivadas
   deterministicamente para cada fold externo.
7. Gerar hash canonico das atribuicoes (JSON ASCII, chaves ordenadas,
   separadores compactos, municipios ordenados).

O numero do fold e base 0: externos 0..4; internos 0..2. Para avaliar o
fold externo f, usar treino onde fold_externo != f e validacao onde
fold_externo == f. No treino externo, usar folds_internos[str(f)] para
determinar a validacao/treino internos. Nenhum municipio de validacao
externa possui atribuicao ao fold interno correspondente.

As mesmas divisoes serao usadas nas configuracoes A, B e C para
comparabilidade. A validacao externa representa transferibilidade entre
municipios em 2023, nao teste temporal. O teste de 2024 pode conter
municipios ja vistos; permanece intocado ate congelamento do modelo.

## Criterios de aceite propostos

- Exatamente cinco folds externos, cada um com tres folds internos.
- Cobertura de todos os 4.871 municipios sem duplicacao nos folds externos.
- Cada municipio pertence a exatamente um fold interno por contexto
  externo em que participa do treino (quatro contextos).
- Ausencia de municipios em comum entre treino/validacao externa ou interna.
- Ambas as classes em todos os subconjuntos.
- Desvio de tamanho de cada fold de validacao em relacao ao ideal
  N/k: no maximo 15% relativos.
- Desvio absoluto da prevalencia da classe 1 do fold em relacao ao
  conjunto pai: no maximo 0,05 (5 pontos percentuais).
- Reconciliacao exata de classes, registros e municipios.
- Integridade SHA256 das entradas e dos 29 arquivos operacionais.

Os limites de balanceamento sao decisoes tecnicas propostas, nao garantias
teoricas: grupos municipais sao indivisiveis, portanto a estratificacao
e aproximada. Se os dados reais violarem um limite, a execucao bloqueia
sem publicar sucesso. Nao ajustar automaticamente nem consultar 2024;
revisar a causa e documentar qualquer alteracao antes de treinar.

## Saida

JSON unico em reports/analytics/preparacao_ml/divisoes_agrupadas_2023_*.json,
protegido pelo Gitignore. Registra contagens agregadas por fold, mapa
municipal de folds (sem labels por municipio), hash do mapa e das entradas,
criterios de qualidade e flags fechadas. Nao grava matriz de treinamento,
nem modifica Gold ou o contrato da Etapa 07.

## Validacao da entrega

20 testes sinteticos aprovados, incluindo simulacao de 4.871 municipios,
reprodutibilidade com ordem embaralhada, duplicacoes, classes invalidas,
vazamento externo/interno e falhas de balanceamento. Consulta agregada
testada em SQLite para verificar a projecao e a contagem; DuckDB nao
disponivel neste ambiente. Contrato agregado real anexado reconciliado
com os relatorios da Etapa 07. Validacao com Parquet real e auditoria
historica no Windows ainda pendentes. Nenhuma autorizacao de treinamento.
