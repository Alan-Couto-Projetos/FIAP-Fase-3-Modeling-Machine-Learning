# Etapas 08.4 e 08.5 — instruções

O ZIP é incremental: extraia os arquivos na raiz do repositório, mantendo
a estrutura de src, tests, docs e scripts. Não substitui código das etapas
08.1, 08.2 e 08.3. Não inclui dados, relatórios reais ou ambiente virtual.
Os três relatórios reais precisam permanecer nos caminhos originais.

No PowerShell, já na raiz fase_3 e na branch fase3/08-preprocessamento-ml:

    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
    & ".\scripts\validar_etapa08_4_5.ps1"

O script atualiza somente o workflow com inclusão de dependências e testes,
executa auditoria/regressão isolada, e apresenta status e caminho do JSON.
Pode levar dezenas de segundos ou mais. Em caso de falha, não efetuar commit.
Resultado local esperado: 20 módulos e 238 testes, 29 históricos intactos,
6 auditorias reais anteriores reconciliadas, treino bloqueado. Envie apenas
as linhas finais ou o JSON de auditoria; não é necessário colar o log inteiro.

Se houver mudança na versão de dependências da .venv, não baixe
automaticamente: diagnostique antes. Para inspecionar o patch CI:

    git diff -- .github/workflows/tests.yml

Não execute autorização pós-CI, treino, commit ou merge neste momento.
A autorização experimental separada será emitida só após aprovação pelo
responsável e integração da etapa 08.
