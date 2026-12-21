# Validação local — Etapa 09.5

Extraia o ZIP na raiz de fase_3, preservando as pastas.
Mantenha os relatórios reais anteriores nos caminhos originais.
Não altere código, dependências ou hashes das etapas anteriores.

Na branch fase3/09-modelagem-supervisionada, execute:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa09_5.ps1"
```

O script usa a .venv do projeto. Executa apenas os 22 novos testes e
o Gradient Boosting real (195 ajustes previstos). O progresso aparece
a cada fold externo; o cálculo pode demorar vários minutos. Não
repete baseline, regressão logística ou Random Forest, embora
audite os respectivos relatórios já publicados.

Aguarde BOOSTING: APROVADO e a linha RELATORIO. Envie o arquivo
reports/analytics/modelagem/gradient_boosting_2023_<id>.json.
Se houver bloqueio, envie a mensagem do terminal. Não modifique
hashes para forçar aprovação, não abra 2024 e não faça commit.
