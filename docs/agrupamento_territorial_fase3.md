# Etapa 13 — Agrupamento territorial exploratório

## 13.1 — Base analítica
Objetivo: responder quais municípios possuem perfis educacionais semelhantes.
Reutiliza exclusivamente o CSV municipal de 2023 da Etapa 12, cujo manifesto
é fixado por SHA256. São 4.871 municípios e 1.502.809 registros avaliados.
Não abre parquet, BigQuery, modelo congelado ou holdout. A verificação de
integridade lê apenas os recibos, artefatos e arquivos históricos necessários.
Não reajusta aprendizado supervisionado. Ajusta apenas KMeans exploratório.

## 13.2 — Preparação e escolha de k
Uma linha por município, mesmo peso para cada município. Duas dimensões:
risco contextual estimado (1 - probabilidade calibrada de alfabetização) e
log1p(número de registros avaliados). StandardScaler ajustado nesta base
retrospectiva, para distância euclidiana em escala comparável. Não entram
como atributos classe observada, UF, identificador, rankings, volume
estimado (redundante) nem faixa categórica. A taxa observada caracteriza
os grupos depois da seleção. O porte é da base avaliada, não população.
A base pequena é sinalizada, não removida.

KMeans Lloyd, 20 inicializações, sementes 42 e 43, candidatos k=2 a 6.
Seleção: maior Silhouette em amostra determinística comum de até 1.500
municípios; mínimo de 5% dos municípios por grupo (restrição analítica
proposta, não oficial). Empates exatos favorecem menor k. Davies-Bouldin,
Calinski-Harabasz, inércia e ARI entre sementes são diagnósticos adicionais,
não critérios da seleção. ARI não mede estabilidade temporal. IDs de
cluster são atribuídos pela ordem crescente de risco do centroide, com
desempate pelo porte; não representam uma escala formal de severidade.

## 13.3 — Perfis
CSV municipal com atributos e cluster, manifesto com métricas por candidato,
centroides e perfis de grupo (taxas ponderadas, risco médio por município,
volume esperado, mediana do porte, pequenas bases e composição por UF).
HTML local com comparação dos grupos e dos candidatos.

Ensaio independente com o CSV real recebido e scikit-learn 1.8.0:
k=2; Silhouette amostral 0,383398; ARI de sementes 1,0. O primeiro
grupo teve 2.926 municípios, 330.556 registros e risco ponderado 29,465%;
o segundo 1.945 municípios, 1.172.253 registros e risco ponderado 44,774%.
O valor de Silhouette indica separação apenas moderada; não há evidência
de grupos perfeitamente definidos. O resultado integrado deve ser
confirmado no ambiente do usuário (diferenças numéricas de plataforma
podem ocorrer).

## 13.4 — Limitações e auditoria
Agrupamento educacional, não uma regionalização geográfica contígua nem
classificação socioeconômica abrangente. O resultado depende das duas
variáveis, padronização, escolhas de k e cobertura do conjunto de avaliação.
Não representa previsão, causalidade, diagnóstico individual ou decisão
automática de investimento público. O risco deriva de modelo in-sample.

20 testes novos passaram aqui. Na execução local são verificados os
462 testes anteriores por hash de seu log, executados somente os 20 novos
e ampliado o CI. A regressão acumulada de 482 testes específicos em 34
módulos é esperada no CI, não declarada como reexecutada localmente.
Não altera Gold, modelo congelado ou 29 arquivos históricos.

## Evidencias finais da Etapa 13

Data: 22/12/2026.

- Municipios analisados: 4871.
- Registros avaliados: 1502809.
- Configuracoes avaliadas: k de 2 a 6.
- Clusters selecionados: 2.
- Silhouette Score: 0.3833980052978368.
- ARI entre sementes: 1.0.
- Municipios no cluster 1: 2926.
- Municipios no cluster 2: 1945.
- Risco ponderado cluster 1: 29.4650%.
- Risco ponderado cluster 2: 44.7744%.
- Participacao do cluster 2 no volume estimado: 84.3478%.
- Novos testes executados e aprovados: 20.
- Testes anteriores verificados: 462.
- Testes acumulados esperados no CI: 482.
- Modulos acumulados: 34.
- Reproducao independente dos agrupamentos: aprovada.
- Divergencias nos artefatos: 0.
- Arquivos operacionais preservados: 29.
- Modelo supervisionado reajustado: nao.
- Particao 2024 relida: nao.
- Uso prospectivo autorizado: nao.
- CI remoto e merge: pendentes.

Relatorio:
agrupamento_territorial_2023_349f9200fcf14d94a522cb1bfec32b00/manifest.json

SHA256 do manifesto:
5af797e1a1711452bfa5e35ba99784f2943812eb901b99fd1314e92e1b410f18
