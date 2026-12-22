# Relatório técnico — Fase 3

## 1. Arquitetura e origem

A engenharia histórica combina ingestão batch de fontes públicas e fluxo
streaming Kafka, camadas operacionais Bronze/Silver/Gold e DuckDB. Esta fase
reutiliza a Gold histórica e cria camadas complementares separadas, sem alterar
os 29 arquivos protegidos da Fase 2. Os manifestos da execução identificam
fontes, consultas, versões, chaves, contagens e SHA256. A fonte de metas agregadas
é a Silver histórica, não a partição de teste ML.

Fluxo lógico:

```mermaid
flowchart LR
    A[Gold histórica] --> C[Gold analítica]
    B[Bronze e Silver complementares] --> C
    C --> D[EDA 2023]
    D --> E[Contrato de atributos]
    E --> F[CV aninhada municipal 2023]
    F --> G[Modelo congelado]
    G --> H[Avaliação temporal 2024]
    G --> I[Interpretação e risco 2023]
    I --> J[KMeans territorial]
    K[Metas agregadas 2024] --> L[Cenários 2025–2030]
    J --> L
    H --> M[Dashboard e auditoria]
    L --> M
```

## 2. EDA e hipóteses

Foram examinados 1.502.809 registros de desenvolvimento e geradas 27
visualizações, estatísticas de distribuição, associações e correlações.
Hipóteses: relações entre infraestrutura/contexto econômico e alfabetização;
possível benefício de razões contextuais sobre valores absolutos;
heterogeneidade entre municípios. Associações não demonstram causalidade.
O alvo não foi usado para produzir atributos. Ver
[consolidação EDA](consolidacao_eda_fase3.md).

## 3. Engenharia e leakage

Corte proposto em 01/01 do ano da avaliação; população/censo escolar
defasados em dois anos, PIB/VA em três. A divulgação inicial antecede o
corte, mas a versão exata acessível naquele momento não foi comprovada.
Excluídos série (constante) e matrículas do segundo ano (100% nulos);
rede bloqueada por disponibilidade não comprovada. Identificadores,
proficiciência, presença e demais controles/resultados não são preditores.
A = 24 contextos; B = A + cinco razões de referência compatível;
C = B + PIB/população (referências mistas, sensibilidade). Nenhuma categoria
foi admitida como preditor. A transformação numérica usa imputação
quando necessária, remoção de constantes e padronização para logística;
floresta/boosting sem escalonamento. Pré-processamento ajustado dentro
de cada treino, sem aprendizado sobre validação/holdout.
[Política temporal](politica_temporal_features.md) e
[contrato](contrato_modelagem_fase3.md).

## 4. Experimentos e avaliação

Agrupamento por município, 5 folds externos e 3 internos por externo,
semente 42, evitando sobreposição municipal dentro de cada divisão.
A representação agregada por município/classes usa contagem como peso,
pois contextos coincidem; a prevalência do baseline é aprendida no treino.
Log Loss é a métrica primária; métricas complementares avaliam discriminação,
calibração e classificação. As alternativas foram comparadas na configuração
B principal. B Random Forest foi selecionada antes de abrir 2024.
Otimização interna, calibração sigmoidal e limiar 0,60 foram definidos em 2023;
modelo final congelado com 64 árvores. O ganho OOF depois da otimização
é pequeno. Não usar a diferença temporal para procurar novos hiperparâmetros.

A abertura de 2024 foi autorizada separadamente. Duas tentativas de preparação
falharam por contexto econômico/razões fora do domínio original. Diagnósticos
sem alvo nem métricas identificaram um município (97 registros), valores
assinados na origem econômica e razões superiores a 1; preservou-se a semântica
original para essa exceção comprovada, sem imputar, truncar, remover registros
ou reajustar o modelo. A inferência definitiva ocorreu somente após validação
da recuperação consolidada. A decisão informada pelo contexto do holdout
deve ser declarada como limitação do protocolo, não ocultada.
[Auditoria temporal](auditoria_temporal_fase3.md) e
[recuperação consolidada](recuperacao_consolidada_2024.md).
[Métricas completas](resultados_fase3.md).

## 5. Explicações e risco

Importância MDI, permutação municipal individual e em blocos (cinco repetições)
e decomposição aditiva por caminho em probabilidade bruta. Calibração não
linear não é decomposta. As explicações não são SHAP e não identificam causas.
Permutações podem produzir contextos pouco plausíveis; MDI é sensível
à cardinalidade e correlação. A hierarquia de importâncias depende do método.
Risco = 1 − probabilidade calibrada de alfabetização, compartilhado no
município. Ponderação pelo número de avaliações é diferente de média municipal.
A base de 2023 é in-sample; 407 municípios têm base pequena. Não substituir
indicador oficial, nem classificar alunos para intervenções individuais.
[Interpretabilidade](interpretabilidade_fase3.md) e
[risco educacional](risco_educacional_fase3.md).

## 6. Perfis e metas

KMeans em risco contextual municipal e log1p da quantidade de avaliações,
com variáveis padronizadas. k de 2 a 6; k=2, Silhouette 0,383398 e
ARI entre sementes 1,0. Separação moderada, estabilidade entre sementes
não assegura estabilidade temporal. Cluster 2 concentra 84,3478% do volume
estimado de não alfabetizados em 2023. Grupos não são regiões geográficas
contíguas. [Agrupamento](agrupamento_territorial_fase3.md).

Cenários da rede Municipal agregada: base 2024, metas publicadas na versão
2024, horizontes 2025–2030. Para horizonte h, b taxa base e t meta: estagnação
b; +2 pp/ano min(100,b+2h); +4 pp/ano min(100,b+4h); esforço mínimo
max(0,t-b)/h. Tendência de dois anos é sensibilidade, não predição.
Dos 5.352 municípios, 657 não têm cluster 2023 e são preservados.
Os universos de risco e meta são diferentes.
[Cenários](cenarios_metas_fase3.md).

## 7. Governança e recomendações

Indicadores podem informar diálogos sobre infraestrutura escolar, assistência
técnica territorial, acompanhamento de indicadores e prioridades de investigação.
Antes de alocar recursos, combinar evidências locais e indicadores oficiais,
analisar equidade e incerteza, dialogar com gestores e validar a necessidade.
Não converter risco em diagnóstico ou atribuir efeito de política à importância
de uma variável. O uso prospectivo exige reconstrução temporal, nova validação
independente, monitoramento, calibração e avaliação de impactos/viés.

O histórico Git registra branches, commits e PRs; CI isola dependências em
Docker e não consulta rede durante testes. A Etapa 16 reconciliou 37 recibos,
19 artefatos, 85 arquivos de código anterior e 29 hashes operacionais.
A aprovação de CI e merge da Etapa 16 foi informada pelo responsável;
não corresponde a uma segunda consulta remota independente. A Etapa 17
apenas documenta evidências; não reprocessa nem abre dados analíticos ML.
