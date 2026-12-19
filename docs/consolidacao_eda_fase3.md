# Consolidacao metodologica da EDA - Fase 3

## Escopo e rastreabilidade

Snapshot 60d74b02185e45d792e958871d670158. Desenvolvimento 2023,
particao de teste 2024 nao aberta pela EDA. Nenhum treinamento,
imputacao, remocao estatistica ou aprovacao de features.

Relatorios de evidencia (locais, ignorados pelo Git):
- perfil_2023_3b4f94396f5a47d59bdfa9d91f617866.json
- descritiva_2023_11f4228a4b1c44e08336b1c92d6c397c.json
- visualizacoes_2023_06d2a0e6bfb04501917e3455228c485b/manifest.json
- correlacoes_2023_5455c036396d461e965cdf3461da236c.json
- associacoes_2023_79672b30e8c44093b3fb897a520f555c.json

As evidencias foram produzidas entre 14 e 19/12/2026, horario local.

## Perfil e descritiva

1502809 registros aluno/ano, 4871 municipios representados, 625382
registros classe 0 e 877427 classe 1. 27 candidatos: 25 numericos
e dois categoricos. 26 completos, dos quais cand_serie constante;
um numerico integralmente nulo (matriculas no segundo ano).
24 numericos variaveis e completos; cand_rede possui dois codigos.
Sem imputacao ou exclusao de observacoes por IQR.

Media da populacao municipal associada a aluno/ano: 530091;
media nos municipios representados: 33245; razao aproximada 15,95.
As duas unidades respondem a perguntas distintas: ponderacao por
quantidade de registros elegiveis versus peso igual por municipio.
Nao representam estimativas nacionais com pesos amostrais oficiais.

As visualizacoes somam 27 (24 numericas, duas categoricas, um alvo).
Histogramas normalizados por contagem valida; intervalos P05-P95,
quartis e mediana, nao bigodes de Tukey.

## Correlacoes entre candidatos

276 pares por unidade e dois coeficientes por par, total 1104.

| Controle | Pearson | Spearman |
|---|---:|---:|
| Pares abs(r) >= 0,90 aluno/ano | 38 | 34 |
| Pares abs(r) >= 0,90 municipio | 24 | 17 |
| Inversoes de sinal entre unidades | 64 | 67 |
| Diferenca absoluta >= 0,20 | 32 | 94 |

Matriculas basicas x anos iniciais: Pearson 0,9967 por aluno/ano
e 0,9940 por municipio. PIB x VA servicos: 0,9953 e 0,9856.
Escolas publicas x percentual rural: Spearman -0,3641 e 0,4376.
Ruralidade x internet: Pearson -0,6985 e -0,6286.
Sinaliza redundancias e sensibilidade a ponderacao, nao causalidade
nem multicolinearidade comprovada de um modelo ainda inexistente.

## Associacao com o alvo

- Taxa de alfabetizacao entre registros elegiveis: 58,3858%.
- Media das taxas dos 4871 municipios: 60,9178%.
- Municipios com taxa observada zero: 0; com taxa observada um: 53.
  Estes extremos nao implicam alfabetizacao universal dos habitantes.
- Maior associacao individual ponto-bisserial: internet aprendizagem,
  0,10996 (fraca). Spearman individual: 0,10842.
- Maior Pearson municipal: internet aprendizagem, 0,31867;
  biblioteca, 0,31565. Spearman municipal: 0,32967 e 0,32053.
- Rede codigo 2: 61,3297% (131522 registros); codigo 3: 58,1034%
  (1371287 registros). V de Cramer: 0,01850. Serie constante:
  V indefinido. Codigos originais nao foram reinterpretados.

As taxas se referem ao recorte elegivel, nao a todos os alunos.
Associacao individual e associacao municipal nao sao equivalentes.
Ausencia de associacao linear forte nao implica ausencia de
informacao preditiva, especialmente em relacoes nao lineares.
Nao ha p-valores, afirmacao causal ou inferencia de independencia
entre estudantes com contextos municipais repetidos.

## Restricoes para engenharia de atributos

Recomenda-se investigar atributos relativos, por exemplo PIB per
capita, escolas por habitante e matriculas por sala, somente apos
validar unidades, denominadores, escopo e disponibilidade temporal.
Unidades monetarias ainda devem ser confirmadas. Investigar
redundancia dos volumes economicos e educacionais; nao excluir
pares por limiar de correlacao automaticamente. Serie constante
e matriculas integralmente nulas sao candidatos a exclusao da
matriz de treino. Nenhuma decisao libera treinamento.
Nao utilizar a taxa municipal do proprio ano como feature.
Pre-processamento estatistico ajustado somente no treino.

## Auditoria integrada

Valida cinco relatorios, HTML e tres entradas upstream (manifesto
integrado Gold, manifesto ML e Parquet exclusivamente de 2023):
nove artefatos por SHA256. Confere contratos, pareamento, classes,
contingencias, V de Cramer, medias e rastreabilidade. Nao recalcula
integralmente as estatisticas nem abre os dados de 2024; leitura
do Parquet 2023 nesta auditoria ocorre somente para SHA256.
Nao substitui a verificacao historica separada da Fase 2.
Resultados da auditoria local e regressao final devem ser
confirmados antes da integracao a main.

## Reproducao

    python -m src.analysis.audit_eda --run-id <run_id> --profile-report <perfil.json> --descriptive-report <descritiva.json> --visual-report <manifest.json> --correlation-report <correlacoes.json> --association-report <associacoes.json>

    python -m unittest discover -s tests -p "test_eda_integrated_audit.py" -v

O manifesto local e gerado em reports/analytics/eda/
auditoria_integrada_2023_<tentativa>.json.
Versionar somente codigo, testes, configuracao e documentacao.

## Evidencias da auditoria integrada

Data de validacao: 19/12/2026.

Snapshot de referencia:
60d74b02185e45d792e958871d670158.

Tentativa da auditoria:
14330ac156444e68b1ff4de10c0ecc41.

| Controle | Resultado |
|---|---:|
| Relatorios validados | 5 |
| Artefatos SHA256 validados | 9 |
| Registros aluno/ano | 1502809 |
| Municipios representados | 4871 |
| Classe 0 | 625382 |
| Classe 1 | 877427 |
| Candidatos | 27 |
| Visualizacoes | 27 |
| Coeficientes de correlacao | 1104 |
| Coeficientes de associacao numerica | 96 |
| Testes especificos da EDA aprovados individualmente | 62 |
| Testes acumulados aprovados individualmente | 135 |
| Falhas | 0 |

Tempo observado da auditoria integrada:
0,409 segundo.

Manifesto integrado:

    reports/analytics/eda/
    auditoria_integrada_2023_14330ac156444e68b1ff4de10c0ecc41.json

SHA256 do manifesto:

68efac5bbad6bb8addc809bbe54fea434b42e7dc9f503f2351cba89a37c36b4a

### Governanca

- Particao de teste acessada pela EDA: false.
- Treinamento autorizado: false.
- Features aprovadas: nenhuma.
- Nenhuma imputacao aplicada.
- Nenhuma exclusao automatica por correlacao.
- Nenhuma exclusao automatica por IQR.

A auditoria validou contratos, hashes e reconciliacoes,
sem recalcular integralmente todas as estatisticas.

A aprovacao tecnica da EDA nao representa aprovacao
de atributos para treinamento ou avaliacao de desempenho
preditivo.

Os relatorios, manifestos e visualizacoes locais permanecem
fora do versionamento Git.

A regressao acumulada e a integridade historica da Fase 2
devem ser confirmadas antes da integracao da branch.

## Regressao final e integridade historica

Data: 19/12/2026.

- Modulos executados: 13.
- Testes acumulados aprovados: 135.
- Testes especificos da EDA: 62.
- Tempo acumulado dos testes: 42,514 segundos.
- Arquivos operacionais anteriores: 29.
- Arquivos operacionais atuais: 29.
- Divergencias SHA256: 0.
- Regressao local: aprovada.
- Integridade historica da Fase 2: aprovada.
- Aprovacao remota: pendente de confirmacao no Pull Request.

A EDA encontra-se tecnicamente concluida, mantendo
o treinamento bloqueado e a particao de teste protegida.
