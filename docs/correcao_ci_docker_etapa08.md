# Correção da Etapa 08.5 — CI Docker (21/12/2026)

O patch anterior pressupunha instalação de dependências Python no host
do runner. O workflow fornecido pelo usuário mostrou que o projeto utiliza
a imagem pipeline-testes:ci e executa os testes em Docker sem rede.
A interrupção anterior foi fail-closed e o git status não mostrou
modificação do workflow.

## Aplicação

Extrair o ZIP incremental na raiz fase_3 com -Force, substituindo somente
os arquivos incluídos. O script PowerShell anterior permanece válido:

    & ".\scripts\validar_etapa08_4_5.ps1"

Não executar Docker localmente: a validação local usa a .venv.
GitHub Actions construirá a imagem histórica como antes e uma derivada
independente, pipeline-testes-ml:ci, via Dockerfile.ml.
A instalação usa o lock histórico como constraints; ambos os grupos de
testes e pip check são executados com --network none.

O CI histórico de 29 módulos foi preservado; quatro módulos de ML foram
anexados. A regressão local da Etapa 08 continua sendo 20 módulos, 238 testes.
O script aceita o workflow exatamente confirmado ou sua configuração completa;
alterações externas/parciais continuam bloqueadas.

## Evidência

- 22 testes unitários de prontidão e segurança da política (já incluídos no total).
- Parse YAML, validação Bash e chamadas Docker simuladas contra o workflow real.
- A construção da imagem e a aprovação remota do CI não foram executadas aqui.

Não remover arquivos arbitrariamente. O git status mostrou duas cópias
adicionais em src/preprocessing (configurar_ci_etapa08.py e
validar_etapa08_4_5.ps1); os caminhos oficiais são scripts/. Comparar
conteúdo antes de remover cópias; não as incluir no próximo staging.
Nenhum treinamento, acesso a 2024, BigQuery, commit ou mudança dos dados históricos.
