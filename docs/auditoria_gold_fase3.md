# Etapa 02 — Auditoria analítica da Gold

## Escopo e estado

Base: tag `fase2-concluida` (6c7996a); planejamento integrado no merge 56972e0.
Esta etapa revisa os dez produtos Gold batch e o dicionário Silver, sem ingestão
complementar, alterações operacionais, construção de novas bases ou treinamento.

A execução real de 08/12/2026 foi aprovada (código de saída 0, nenhuma falha
automática). Os seis testes sintéticos passaram no ambiente local do projeto
(2,651 s). O relatório foi revisado e os resultados agregados estão registrados
abaixo. A integração definitiva à main depende da aprovação do Pull Request.

## Resultados da auditoria real e confronto com as referências

| Medida | 2023 | 2024 | Total |
|---|---:|---:|---:|
| Registros de alunos | 1.747.439 | 2.120.560 | 3.867.999 |
| Elegíveis confirmados | 1.502.809 | 1.851.852 | 3.354.661 |
| Classe 0 elegível | 625.382 | 744.733 | 1.370.115 |
| Classe 1 elegível | 877.427 | 1.107.119 | 1.984.546 |
| Excluídos | 244.630 | 268.708 | 513.338 |
| Sem presença | 244.381 | 267.772 | 512.153 |
| Sem caderno preenchido (após regra de presença) | 249 | 936 | 1.185 |
| Escolas elegíveis | 36.525 | 42.328 | — |
| Municípios elegíveis | 4.871 | 5.517 | — |
| Alvo nulo ou fora do domínio | 0 | 0 | 0 |

A elegibilidade corresponde a 86,73% dos registros. Entre os elegíveis, a classe
0 representa 40,84% e a classe 1, 59,16%. As contagens por ano coincidem com
as referências preliminares. A unidade é registro de aluno-ano, não aluno único
entre anos. Escolas e municípios não são somados entre períodos.

## População e alvo

A unidade é o registro de aluno avaliado no ano, não uma trajetória longitudinal
individual. A regra inicial exige ano e identificadores de aluno, escola e
município presentes, presença igual a 1, preenchimento de caderno igual a 1 e
`alfabetizado` em {0, 1}. Os motivos de exclusão são mutuamente exclusivos,
atribuídos na ordem dessa regra. Nulos e valores não binários do alvo também são
contados independentemente do motivo de exclusão.

O dicionário Silver oficial confirma os códigos observados:

| Campo | Código 0 | Código 1 |
|---|---|---|
| alfabetizado | Não | Sim |
| presenca | Ausente | Presente |
| preenchimento_caderno | Prova não preenchida | Prova preenchida |

Nos três campos houve zero nulos, códigos fora do domínio, códigos sem
correspondência no dicionário e divergências de descrição. A cobertura temporal
registrada pelo dicionário é o marcador '(1)', não uma data explícita; não
comprova disponibilidade anterior à avaliação. O alvo é válido para os registros
elegíveis; valores de alvo associados a ausentes ou caderno não preenchido não
devem entrar no treino. A população não representa automaticamente todos os
matriculados.

## Inventário e qualidade dos produtos Gold

| Produto | Linhas | Período observado |
|---|---:|---|
| dim_uf | 27 | Sem ano |
| dim_municipio | 5.551 | Sem ano |
| fact_alunos | 3.867.999 | 2023–2024 |
| gold_indicador_municipio | 10.392 | 2023–2024 |
| gold_indicador_uf | 49 | 2023–2024 |
| gold_indicador_brasil | 2 | 2023–2024 |
| gold_comparacao_metas_municipio | 10.704 | 2023–2024 |
| gold_comparacao_metas_uf | 54 | 2023–2024 |
| gold_comparacao_metas_brasil | 3 | 2023–2025 |
| gold_evolucao_alfabetizacao | 10.392 | 2023–2024 |
| **Total de linhas dos produtos** | **3.905.173** | — |

Todas as chaves configuradas dos dez produtos apresentaram zero ausências,
grupos duplicados e registros excedentes. A chave adicional (ano, id_aluno,
id_escola) também foi validada. Os joins de alunos elegíveis com município e UF
preservaram a cardinalidade: 1.502.809 em 2023 e 1.851.852 em 2024, sem
correspondências ausentes nas duas dimensões.

O fato tem 17 atributos, com zero vazios textuais. Apenas proficiencia e
peso_aluno apresentam nulos (513.338 em cada coluna); a igualdade das
contagens com as exclusões não prova, por si só, igualdade linha a linha.
O inventário completo consta do relatório local. A evolução contém 5.549
nulos em percentual_ano_anterior e 5.551 em variacao_pontos_percentuais.
As comparações de metas apresentam 5.472 nulos municipais, 30 estaduais
e 1 nacional em meta_percentual. Esses valores não são preenchidos nesta
etapa; devem ser interpretados conforme status, denominadores e cobertura
nas análises posteriores. A linha de 2025 da comparação nacional não
constitui uma terceira coorte de alunos avaliada no fato.

## Identificadores e sobreposição temporal

| Verificação | Resultado |
|---|---:|
| IDs de aluno em mais de um ano | 1.515.671 |
| Desses IDs, presentes em mais de uma escola | 1.513.829 (99,88%) |
| Desses IDs, presentes em mais de um município | 1.274.442 (84,08%) |
| Escolas elegíveis em ambos os anos | 36.051 |

A elevada mudança de escola e município indica que não se pode interpretar
id_aluno como identificador longitudinal confiável sem documentação adicional.
Não ligar pessoas entre anos, criar atributos longitudinais individuais ou
usar esse código como preditor. Não afirmar independência entre estudantes
apenas pela separação temporal. A sobreposição de escolas exige validação
por grupos e avaliação explícita do desempenho em escolas não observadas,
se esse for um cenário de aplicação.

## Uso dos atributos e prevenção de vazamento

Momento de previsão proposto: anterior à avaliação do ano-alvo; a data de corte
exata será definida e documentada na engenharia de atributos. Nenhuma variável
é aprovada apenas por estar na Gold ou ter ano anterior.

| Campo ou grupo | Política inicial |
|---|---|
| alfabetizado | Alvo exclusivo; não é feature |
| descricao_alfabetizado, proficiencia | Excluir; revelam o resultado |
| presenca, preenchimento_caderno e descrições | Apenas seleção da população; não são features |
| caderno | Excluir; disponibilidade anterior à avaliação não comprovada |
| peso_aluno | Não usar como feature; eventual uso como peso de análise exige justificativa |
| id_aluno | Excluir da matriz de atributos; somente auditoria |
| id_escola, id_municipio | Chaves de contexto e agrupamento; não usar códigos brutos como atributos |
| serie, rede | Candidatos condicionais à disponibilidade no corte temporal |
| descricao_serie, descricao_rede | Redundantes em relação aos códigos |
| ano | Controle da separação temporal, não feature automática |
| Indicadores Gold, evolução e comparações de metas | Uso descritivo; excluir resultados contemporâneos ao alvo |
| Indicadores defasados | Somente se disponíveis no corte e construídos sem informação do teste |
| Metas futuras | Cenários analíticos; eventual feature exige versão e data de publicação comprovadas |
| Novas colunas | Bloquear até revisão de proveniência e disponibilidade |

A separação temporal inicial será treino em 2023 e teste em 2024. A auditoria
quantifica sobreposição de IDs e escolas; o teste temporal não garante
independência por escola. A validação interna deverá considerar grupos de escolas,
e a semântica dos identificadores deverá ser verificada antes de afirmar
independência por aluno. Pré-processamento, seleção de atributos e ajuste do
modelo serão realizados somente com dados de treino. Indicadores de 2022 não
constam da Gold auditada; a ausência de histórico anterior ao treino deve ser
tratada sem usar o resultado do próprio ano para preencher essa lacuna.
Não usar probabilidades de
risco como ICA oficial ou para punição de alunos.

## Enriquecimento a investigar nas próximas etapas

- IBGE população municipal: contexto demográfico; ano e disponibilidade.
- IBGE PIB municipal: contexto econômico, derivação de PIB per capita com
  denominador compatível e tratamento de anos ausentes; o diagnóstico preliminar
  não encontrou PIB de 2024.
- INEP Censo Escolar: rede, infraestrutura, matrículas, docentes e turmas;
  validar universo elegível, chaves, unidades, nulos e data de publicação.

As fontes complementares não são ingeridas nesta etapa.

## Execução e critérios de aceite

A partir da raiz do projeto, com DuckDB instalado conforme requirements-lock.txt:

```powershell
python -m unittest discover -s tests -p "test_audit_gold.py" -v
python -m src.preprocessing.audit_gold
```

O script opera em memória com dois threads e limite DuckDB de 2 GB (não é limite
total da RAM do processo). Lê somente Parquets dos dez produtos Gold e o
dicionário Silver; não usa rede, credenciais ou banco operacional. Verifica
SHA-256 antes e depois, cobertura temporal, tipos, nulos, chaves, elegibilidade,
classes, joins geográficos, sobreposição de IDs e domínio do dicionário.

O relatório local `reports/analytics/auditoria_gold_fase3.json` contém contagens
agregadas, nomes de campos, códigos do dicionário e hashes; não contém IDs
individuais. Não versionar o JSON bruto. Códigos de saída: 0 para verificações
automáticas aprovadas, 1 para falhas (ou erro de execução). Aprovação automática
não substitui revisão do dicionário, das referências e dos riscos temporais.
Em 08/12/2026, foram auditados 20 arquivos de entrada (19 Parquets Gold e
1 CSV do dicionário Silver), com SHA-256 preservado antes e depois da execução.
Essa evidência é restrita aos arquivos lidos; não substitui uma nova auditoria
completa dos 29 arquivos operacionais da Fase 2. Os dez totais de produtos
coincidiram com a referência, a lista de falhas ficou vazia e a execução
retornou 0. O JSON de 24.663 bytes permanece local.

Os testes executados no GitHub Actions devem utilizar exclusivamente dados
sintéticos. A aprovação da etapa não comprova desempenho preditivo,
ausência de todo vazamento futuro ou adequação para uso individual.
