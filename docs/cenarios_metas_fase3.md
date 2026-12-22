# Etapa 14 — Cenários condicionais e metas municipais

## 14.1 — Fonte e comparabilidade

Fonte congelada da Silver histórica:
data/silver/meta_alfabetizacao_municipio/meta_alfabetizacao_municipio.csv.
O diagnóstico anterior identificou 10.704 linhas, 5.352 para cada ano
de referência 2023 e 2024, rede Municipal. Metas de 2025–2030 completas
naquele diagnóstico. São exigidos esquema exato, chaves únicas, ambas
versões com mesma cobertura, percentuais entre 0 e 100 e hash histórico.
A versão 2024 das metas é usada, sem afirmar que é a publicação mais
recente hoje. A taxa agregada de 2024 da própria fonte é a base, portanto
rede e indicador comparáveis à meta publicada. Taxas ausentes não são
imputadas; zero é valor válido. Não se abre o parquet analítico 2024
nem se repetem inferências do modelo congelado. O hash dos arquivos
operacionais históricos é conferido sem alterar seus conteúdos.

O cluster 2023 é associado por código municipal apenas para estratificação
descritiva. A taxa estimada do modelo (Etapa 12) não é comparada à meta
oficial; ela tem universo e metodologia diferentes. Municípios sem cluster
continuam na análise com campo vazio.

## 14.2 — Cenários de evolução

Para ano-alvo y, h = y - 2024, taxa base b (percentual) e meta t:

- Cenário estagnação: b.
- Cenário +2 pp/ano: min(100, b + 2h).
- Cenário +4 pp/ano: min(100, b + 4h).
- Sensibilidade de tendência: b + h*(b - taxa_2023), limitada a [0,100].
- Incremento anual mínimo para atingir a meta: max(0,t-b)/h.
- Gap residual no cenário +4 pp/ano: max(0,t - cenário).
- Gap inicial t-b é apresentado com sinal.

Os incrementos são hipóteses analíticas arbitrárias, não resultados
estimados por aprendizado de máquina. A extrapolação de dois pontos é
frágil e não determina a classificação de cenário. Classificação:
atinge em estagnação, atinge com 2 pp, atinge com 4 pp, não atinge
mesmo com 4 pp, ou sem taxa base. Os intervalos não são probabilidades
nem certificação de resultado. Resumos apresentam contagens cumulativas
de atingimento por cenário e contagens exclusivas por status.

2025 e 2026 são horizontes em relação à base de 2024, não previsões
de anos futuros a partir da data atual. Não se usa dado realizado
posterior a 2024, não há avaliação temporal adicional. A projeção
prospectiva validada depende de comprovação temporal de atributos,
novas observações e validação de modelo específica.

## 14.3 — Produtos e auditoria

Previstos 32.112 registros (5.352 municípios x seis anos-alvo), CSV,
HTML e manifesto com indicadores por ano e cluster, inclusive sem
cluster. O log verifica os novos testes. O script confere a integração
do commit c4766ae, hashes do manifesto, código e artefatos da Etapa 13,
log anterior, e os 29 arquivos históricos antes e depois do cálculo.
Não consulta BigQuery, não altera Silver/Gold, não treina nem executa
inferência supervisionada; nenhuma autorização prospectiva.

24 testes sintéticos aprovados no ambiente de desenvolvimento do pacote.
Os 482 testes anteriores foram reportados aprovados pelo usuário após
merge da Etapa 13; os logs anteriores são verificados no ambiente local.
A regressão acumulada de 506 testes em 35 módulos é esperada no CI,
não reexecutada localmente nesta etapa. Os resultados reais dependem
da fonte local e ainda não foram calculados no ambiente de entrega.

## Evidencias finais da Etapa 14

Data: 22/12/2026.

- Municipios analisados: 5352.
- Registros analiticos: 32112.
- Ano-base: 2024.
- Horizontes: 2025 a 2030.
- Rede analisada: Municipal.
- Municipios associados aos clusters: 4695.
- Municipios sem cluster: 657.
- Municipios sem taxa-base: 0.
- Meta 2030 no cenario estagnacao: 1141.
- Meta 2030 no cenario +2 pp/ano: 2328.
- Meta 2030 no cenario +4 pp/ano: 3415.
- Nao atingiriam 2030 mesmo com +4 pp/ano: 1937.
- Percentual correspondente: 36.1921%.
- Cluster 1 abaixo da meta no cenario acelerado: 665.
- Cluster 2 abaixo da meta no cenario acelerado: 1060.
- Sem cluster abaixo da meta no cenario acelerado: 212.
- Novos testes executados e aprovados: 24.
- Testes anteriores verificados: 482.
- Testes acumulados esperados no CI: 506.
- Modulos acumulados: 35.
- Recalculo independente dos cenarios: aprovado.
- Divergencias nos artefatos: 0.
- Arquivos operacionais preservados: 29.
- Modelo supervisionado reajustado: nao.
- Particao de teste ML 2024 relida: nao.
- Uso prospectivo autorizado: nao.
- CI remoto e merge: pendentes.

Os resultados representam cenarios condicionais,
nao previsoes estatisticamente validadas.

Relatorio:
cenarios_metas_2024_72d34bc2f03046eab96066fb84dec534/manifest.json

SHA256 do manifesto:
7938583b9bfa1e51f6cd129aa84516f86154108389862daccad3f6780bf30d55
