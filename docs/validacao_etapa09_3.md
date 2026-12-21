# Validação local — Etapa 09.3

Extraia este ZIP na raiz do projeto, mantendo as pastas src, tests, scripts e docs.
Não substitua os arquivos das etapas anteriores. Mantenha o relatório real do
baseline em reports/analytics/modelagem com o nome original.

Na branch fase3/09-modelagem-supervisionada, execute:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa09_3.ps1"
```

O script usa .venv, testa somente esta subetapa e roda os experimentos reais
de 2023. Não reexecuta a Etapa 08 nem o treinamento do baseline. Não realiza
commit. Aguarde a mensagem LOGISTICA: APROVADA e o caminho do relatório.

Envie o novo arquivo logistica_2023_<id>.json informado pela execução. Não
envie a base de alunos nem o holdout. Em caso de bloqueio, envie a mensagem
de erro; não altere hashes ou autorizações para contornar o bloqueio.
