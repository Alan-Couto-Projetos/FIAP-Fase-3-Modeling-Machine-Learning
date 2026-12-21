# Validação local 09.1 e 09.2

O manifesto de autorização já foi produzido e não deve ser gerado novamente.
Mantenha-o e seu log de regressão nos caminhos originais em
reports/analytics/preparacao_ml/. O pacote não contém dados ou manifestos.

A partir de main limpa e sincronizada:

    git switch -c fase3/09-modelagem-supervisionada

Extraia o pacote na raiz fase_3 mantendo a estrutura de pastas. Execute:

    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
    & ".\scripts\validar_etapa09_1_2.ps1"

O script utiliza a venv, verifica a integração anterior, executa 21 testes
sintéticos e o baseline de cinco folds externos e 15 internos.
A checagem de SHA256 pode levar alguns minutos; não interrompa a execução
nem altere entradas durante auditoria.

O resultado esperado é BASELINE: APROVADO, 2024 bloqueado, log loss e
caminho de relatório JSON. Não há nova regressão integral neste momento:
o log de 238 testes do gate é revalidado por SHA256. Envie as linhas
finais e anexe o JSON produzido. Não faça commit até a próxima orientação.
