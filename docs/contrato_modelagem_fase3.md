# Contrato de modelagem retrospectiva controlada — Etapa 07.4

Snapshot: 60d74b02185e45d792e958871d670158.
Aprovacao metodologica retrospectiva registrada anteriormente. O contrato
propoe configuracoes e controles, mas nao libera treinamento e nao executa
selecao supervisionada. Nenhuma mudanca na Gold, nenhum acesso ao Parquet,
nenhum acesso ao teste de 2024 e nenhuma consulta BigQuery.

## Evidencias de 2023

1.502.809 registros aluno/ano elegiveis, 4.871 municipios, 24 contextos
elegiveis, 2 candidatos excluidos, 1 bloqueado, 6 hipoteses derivadas.
Todas as derivadas completas e variaveis; zero denominadores iguais a zero
e zero participacoes fora de [0,1]. Hash da matriz reconciliado com a
engenharia. Os relatorios agregados reais enviados foram verificados na
criacao do pacote, sem abrir dados individuais.

| Derivada | Media municipal | Media aluno/ano |
|---|---:|---:|
| PIB por habitante (referencias mistas) | 26025,60 | 31762,99 |
| Participacao agropecuaria | 0,2075 | 0,1008 |
| Participacao industrial | 0,1187 | 0,1660 |
| Participacao servicos | 0,2884 | 0,3897 |
| Participacao escolas municipais | 0,7742 | 0,7601 |
| Matriculas por sala | 30,75 | 37,51 |

O primeiro indicador nao e PIB per capita oficial: PIB e populacao possuem
anos de referencia diferentes; a unidade monetaria ainda nao esta
reconciliada com o dicionario. Matriculas por sala e uma razao contextual
agregada, nao tamanho de turma. Contagens ponderadas por alunos elegiveis
nao equivalem a pesos amostrais.

## Configuracoes experimentais

- A: 24 contextos originais, sem derivadas.
- B: 24 contextos + 5 derivadas com referencias anuais compatíveis (29);
  hipotese principal.
- C: 29 + razao PIB/populacao com referencias mistas (30), sensibilidade.
- Nenhum identificador, controle, ano, meta, proficiencia ou dado posterior
  entra como preditor. Serie (constante), rede (disponibilidade nao
  comprovada) e matriculas no segundo ano (totalmente nula) ficam excluidos
  ou bloqueados. Todas as configuracoes sao candidatas; nao equivalem a
  selecao final de features.

A redundancia entre quantidades e razoes deve ser tratada dentro das
divisoes de desenvolvimento. Nenhuma selecao, imputacao, escalonamento,
ajuste de modelo ou calibracao pode ser aprendida no fold de validacao
ou teste temporal. Nao se autoriza automaticamente remover correlacoes
apenas por um limiar global da EDA.

## Protocolo proposto

- Desenvolvimento: exclusivamente 2023. Unidade: aluno/ano elegivel.
- Particao para avaliacao temporal final: 2024, apos congelamento.
- Agrupamento: id_municipio, apenas controle de separacao. Atributos
  contextuais se repetem dentro do municipio: divisao aleatoria por
  aluno poderia superestimar a generalizacao.
- Proposta: 5 folds externos e 3 internos agrupados, estratificacao
  aproximada das classes, semente 42. Confirmar viabilidade e presencia
  das duas classes nas divisoes; se falhar, revisar o contrato antes
  dos testes. Folds internos para escolha de configuracao e otimizacao,
  externos para estimar transferibilidade entre municipios em 2023.
- Holdout 2024 mede transferencia temporal, possivelmente com municipios
  presentes em 2023; nao confundir com transferencia para municipios novos.
  Nunca otimizar modelos, escolher limiar ou calibrar com 2024.
- Alvo: alfabetizado (1 = alfabetizado). Risco educacional experimental
  de nao alfabetizacao = 1 - P(alfabetizado=1).
- Baseline probabilistico: proporcao da classe no fold de treino.
- Metrica primaria proposta: log loss (qualidade probabilistica);
  secundarias: ROC-AUC, average precision, Brier, balanced accuracy,
  F1, recall e precision. Para risco da classe 0 explicitar a inversao
  de rotulos/probabilidades. Definir limiar de decisao apenas dentro do
  desenvolvimento; registrar calibracao e erros de taxas municipais.
  Nao confundir taxa observada entre elegiveis com indicador oficial.
- Evitar estimar incerteza assumindo independencia entre alunos do mesmo
  municipio. Resultado nao causal nem prospectivo validado.

Os numeros de folds, semente e metrica primaria sao propostas tecnicas
de contrato, ainda sem execucao. Etapa 08 devera validar a viabilidade
das divisoes, criar preprocessamento sem leakage e estabelecer o contrato
de liberacao separado antes de qualquer treino supervisionado.

## Integridade e reproducibilidade

O modulo reutiliza a auditoria da Etapa 07.2 antes e depois, verifica
os SHA256 fixados dos dois novos relatorios e gera um JSON unico em
reports/analytics/preparacao_ml. O JSON mantem treino_autorizado=false,
features_aprovadas=[], particao_teste_lida=false, alvo_lido=false.
Os 29 arquivos operacionais sao confrontados com a referencia historica
no computador do usuario. Nenhum novo dado individual e materializado.

13 testes sinteticos do contrato executados no ambiente de entrega.
Verificacao adicional dos dois agregados reais anexados: aprovada.
Auditoria integrada no repositorio Windows, regressao e CI pendentes.

## Evidencias finais da Etapa 07

Data: 19/12/2026.

- Snapshot: 60d74b02185e45d792e958871d670158.
- Registros de desenvolvimento: 1502809.
- Municipios representados: 4871.
- Candidatos originais: 27.
- Candidatos contextuais elegiveis: 24.
- Atributos excluidos: 2.
- Atributos bloqueados: 1.
- Hipoteses derivadas validadas: 6.
- Configuracao A: 24 atributos.
- Configuracao B: 29 atributos.
- Configuracao C: 30 atributos.
- Testes especificos da Etapa 07: 44.
- Testes acumulados aprovados: 179.
- Modulos testados: 16.
- Arquivos operacionais preservados: 29.
- Regressoes locais detectadas: 0.
- Integracao dos novos testes ao CI: concluida.
- Aprovacao remota do CI: pendente.
- Particao de teste de 2024 acessada nesta etapa: nao.
- Treinamento autorizado: false.
- Disponibilidade historica exata comprovada: false.

A preparacao metodologica foi aprovada localmente.
A autorizacao de treinamento permanece condicionada
a validacao das etapas seguintes.
