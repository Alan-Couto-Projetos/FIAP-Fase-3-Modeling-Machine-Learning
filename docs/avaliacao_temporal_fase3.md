# Etapa 10.3 — avaliação temporal retrospectiva controlada

## Evidências disponíveis em 21/12/2026

Etapa 10.1 concluída localmente: cinco testes e otimização em 2023.
Etapa 10.2 concluída localmente: três testes e ajuste final congelado.
Manifesto recebido: congelamento_2023_076e4efac3c64ead9389b1acf70fa1db/manifest.json.
SHA256 do manifesto recebido: 26adc7f2832fbd4399aa3ea9992fb8b23f20b648b632fb94ed1467f49db488b9.
SHA256 declarado do modelo: 07540067a257533d708e590dedfe1a91be0933980fde2ef030674ecc4d211fa5.
O arquivo joblib não foi recebido nem verificado neste ambiente de construção.

- 1.502.809 registros e 4.871 municípios em 2023.
- Configuração B enriquecida: 24 originais e cinco derivados.
- Random Forest final: 64 árvores, bootstrap desabilitado, max_depth=12,
  min_weight_fraction_leaf=0,0025; calibrador logístico congelado;
  coeficiente 1,15889629840041 e intercepto -0,04191622877084164.
- Limiar fixo 0,60, sem alteração pela avaliação; 0,50 apenas referência secundária.
- A autorização retrospectiva anterior cobre somente os experimentos de 2023.
- A abertura de 2024 exige consentimento explícito novo.

## Protocolo

A pré-validação verifica o manifesto congelado, modelo (hash), código, rastreabilidade
e metadados SHA256 da partição no manifesto Gold fixado. Não abre o Parquet
analítico de 2024. A checagem histórica usa hashes dos 29 arquivos operacionais
(incluindo arquivos operacionais de 2024); isso não é uma consulta analítica de holdout.
O hash não prova disponibilidade temporal histórica nem ausência de revisão na fonte.

Após autorização explícita, apenas o arquivo analítico de 2024 indicado pelo
manifesto é lido. O inventário esperado é 1.851.852 registros, 744.733 classe 0
e 1.107.119 classe 1. O número de municípios é observado e reconciliado,
não presumido igual ao desenvolvimento. A consulta agrupa por ano e município,
sem retornar identificadores de aluno. Os 24 contextos são obrigatoriamente
constantes dentro de cada município, inclusive quanto à ausência; inconsistências
parciais bloqueiam. Nulos integrais e denominadores zero são tratados como
ausentes, utilizando somente o imputador já congelado em 2023. Não há
novo fit, escolha de hiperparâmetros, seleção de atributos, calibração ou
mudança de limiar. Cinco razões são calculadas conforme o contrato B.
O contexto é municipal, portanto alunos de um mesmo município recebem
mesma probabilidade. O teste temporal não constitui validação espacial
independente, e municípios podem estar presentes em ambos os anos.

Métrica primária: log loss ponderada por aluno-ano, comparada ao prior
fixo de 2023 (877427/1502809). Métricas secundárias: ROC-AUC, AP, Brier,
confusão, acurácia, precisão, recall, F1, balanced accuracy, gap de calibração,
MAE e RMSE das taxas municipais ponderadas e não ponderadas. As métricas
de classificação em 0,50 são rotuladas separadamente das de 0,60.
Ganho positivo significa menor log loss. Ausência de ganho não é falha
de execução; deve ser relatada, sem retreinar no holdout.

O diretório exclusivo de tentativa impede repetição automática. Se ocorrer
falha após criação de inicio.json, preserve o registro e investigue antes
de qualquer nova abertura. Nenhum acesso ao BigQuery, alteração da Gold,
autorização prospectiva ou commit. Joblib é desserializado somente do
artefato local confiável fixado por SHA256 e após consentimento explícito.
A avaliação verifica novamente os hashes do modelo, holdout, manifesto e
entradas e arquivos operacionais após a inferência.

## Validação

16 testes sintéticos executados aqui (Python/scikit-learn local 1.8.0;
ambiente de testes reconstruído com os pacotes anteriores; sem Parquet real).
A pré-validação real e a avaliação real são pendentes no ambiente Windows
do projeto. A regressão acumulada e a integração ao CI são reservadas
para o fechamento da etapa, sem repetir ajustes reais. Não se conclui
desempenho, não se declara CI aprovado e não se faz commit neste pacote.

Execute da raiz do projeto, depois de extrair os arquivos nas respectivas
pastas:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa10_3.ps1"
```

Envie o relatório recém-produzido reports/analytics/modelagem/preflight_temporal_2024_*.json.
A avaliação efetiva usa o modo de autorização explícita do script, somente
após concordância com o protocolo. Após execução autorizada, envie o manifest.json
da pasta avaliacao_temporal_2024_076e4efac3c64ead9389b1acf70fa1db e,
se houver falha, o inicio.json e a mensagem de erro. Nunca envie o Parquet,
joblib ou dados identificáveis.
