# Etapa 15 — Visualizações integradas

## Objetivo

Comunicar as evidências auditadas das etapas 10–14 em um painel HTML
autocontido, sem dependências JavaScript externas, sem consulta ao BigQuery,
sem ler a Gold ML ou partição de teste e sem ajuste ou inferência de modelos.

## Painel

| Seção | Fonte | Unidade e interpretação |
|---|---|---|
| Avaliação temporal | Auditoria 10 | 1.851.852 registros aluno-ano, 5.517 municípios; teste retrospectivo de 2024 previamente concluído |
| Interpretabilidade | Manifesto 11 | Top 10 MDI entre 29 atributos, desenvolvimento 2023; importância não causal |
| Risco | Manifesto 12 | 1.502.809 registros, 4.871 municípios; estimativa in-sample; taxa ponderada por avaliados |
| Agrupamentos | Manifesto 13 | KMeans exploratório de 2023; risco ponderado, volume estimado, ARI e silhouette |
| Metas | Manifesto 14 | 5.352 municípios, rede municipal, base 2024, horizontes condicionais 2025–2030; não são previsões |

Não há nova agregação de dados individuais. O dashboard contém somente
indicadores de recibos, não identificadores individuais. Os totais de cada
população devem ser interpretados separadamente; não há união de denominadores.
Os 657 municípios sem cluster permanecem explicitamente sem classificação.
Não se utiliza mapa porque não há geometria auditada nesta entrega.
A apresentação por código UF evita inventar coordenadas.
As barras MDI usam a maior importância como escala visual, com percentual
absoluto exibido; a importância total é reconciliada a 1.
A acurácia balanceada usa exclusivamente o limiar congelado de 0,60.

## Reprodutibilidade e integridade

Os cinco manifestos são fixados por caminho e SHA256. Os artefatos declarados
nesses recibos e respectivos logs são verificados por hash; o código anterior
é conferido com origin/main, inclusive conversões LF/CRLF previstas.
A cadeia de manifestos, denominadores, contagens, matrizes e volumes são
reconciliados. A referência histórica de 29 arquivos é verificada antes e
depois. A etapa apenas lê recibos, confere hashes (incluindo os arquivos
históricos operacionais) e grava novos artefatos sob reports/ ignorado pelo Git.
A saída contém index.html, indicadores.json, regressao.txt e manifest.json.
Nenhuma modificação na Gold. CI ampliado aditivamente após validação.

## Evidências prévias à validação real

20 testes unitários sintéticos aprovados no ambiente de preparação.
A transformação e renderização HTML foram também executadas sobre os cinco
manifestos reais anteriormente enviados pelo usuário. Isso não substitui a
validação integrada na máquina Windows, que inclui os caminhos reais, hashes,
histórico, Git, CI e execução dos novos testes locais.
506 testes anteriores são evidências verificadas, não reexecutadas nesta
etapa local. São esperados 526 testes acumulados em 36 módulos.
O CI remoto completo e o merge da Etapa 15 permanecem pendentes.

## Evidencias finais da Etapa 15

Data: 22/12/2026.

- Secoes do dashboard: 5.
- Manifestos anteriores auditados: 5.
- Artefatos anteriores conferidos: 12.
- Arquivos de codigo conferidos: 4.
- Reproducao independente dos indicadores: aprovada.
- Reproducao independente do HTML: aprovada.
- Divergencias nos artefatos auditados: 0.
- Novos testes executados e aprovados: 20.
- Testes anteriores verificados: 506.
- Testes acumulados esperados no CI: 526.
- Modulos acumulados: 36.
- Arquivos operacionais preservados: 29.
- Novas inferencias: 0.
- Modelos reajustados: 0.
- Particao de teste ML 2024 relida: nao.
- Uso prospectivo autorizado: nao.
- CI remoto e merge: pendentes.

Relatorio:
visualizacoes_integradas_eb64d75501fa4bc696afb34ba5a139a9/manifest.json

SHA256:
aa813febedb562f2098f22d5101253d1ca36c81609a7aeb13b08faddbb0e04aa
