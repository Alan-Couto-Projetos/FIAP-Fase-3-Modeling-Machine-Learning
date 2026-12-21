# Etapa 08.4 — Gate de prontidão para modelagem

Referência: 20/12/2026; snapshot 60d74b02185e45d792e958871d670158.
Estratégia retrospectiva controlada aprovada na etapa 07. Não é comprovação
de disponibilidade histórica exata, nem previsão prospectiva operacional.

## Evidências e decisões

- Desenvolvimento: 2023, 1.502.809 registros aluno-ano, 4.871 municípios,
  classe 0 = 625.382, classe 1 = 877.427.
- A: 24 atributos contextuais; B: 29, incluindo cinco derivados de referência
  compatível; C: 30, inclui razão PIB/população com referências mistas,
  apenas sensibilidade. B é hipótese principal, não vencedora antecipada.
- Alvo: alfabetizado (classe 1); risco = 1 - P(alfabetizado=1).
- Série e matrícula do segundo ano excluídas; rede bloqueada.
- Identificadores/controles, resultados da avaliação e metas futuras não
  são preditores. Município é chave de agrupamento, não atributo de modelo.
- Cinco folds externos, três internos por externo, seed 42; nenhum grupo
  compartilhado entre treino e validação do mesmo fold. Seleção e ajuste
  de transformações, modelos, hiperparâmetros e limiar devem ocorrer somente
  nos dados apropriados de desenvolvimento. Log loss é métrica primária;
  métricas complementares estão no contrato da etapa 07.
- Gold e manifestos permanecem imutáveis; política original fechada.
  features_aprovadas=[] permanece para uso geral/prospectivo, mesmo se houver
  autorização experimental em artefato separado.

## Gate em duas fases

1. Na branch 08, verificar arquivos, contratos, SHA256, ambiente isolado, CI
   configurado, regressão e histórico. Gerar auditoria_preprocessamento_2023_*.json
   com treino_autorizado=false. Nenhum classificador treinado.
2. Após PR, aprovação remota, merge e atualização de main, somente com confirmação
   explícita do responsável, executar o mesmo módulo com
   --autorizar-apos-ci URL_CI. Deve estar em main limpa, igual a origin/main
   local, com gate integrado. A regressão e a integridade serão conferidas
   novamente. Gera autorizacao_retrospectiva_2023_*.json separado, com
   treino_autorizado=true restrito às três configurações e ao ano de 2023.
   A URL da execução GitHub Actions é declaração do usuário, não consulta
   nem assinatura remota verificada pelo código. Não executar esta fase
   antes da confirmação. O script nunca faz commit, push, merge ou treinamento.

Na Etapa 09 o consumidor deve conferir gate, bandeiras, hashes de entradas
e código, versão do ambiente e escopo. O gate é documentação/contrato
executável, não sandbox de segurança contra código arbitrário. Cada fold deve
revalidar ausência de sobreposição, classes, pré-processamento ajustado
apenas no treino e saídas finitas antes de ajuste de classificador.
Os seis testes reais de fumaça anteriores (A/B/C, externo 0 e interno 0)
não equivalem à auditoria de todas as 60 combinações configuração/fold.
Não há métricas preditivas nem modelo congelado nesta etapa.

2024 permanece intocado inclusive para hashing e leitura de schema; só se
usa informação de governança já presente nos manifestos. Abertura do teste
temporal depende de congelamento e autorização posterior específica.
A aprovação retrospectiva não autoriza uso prospectivo ou decisão individual.
