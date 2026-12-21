# Validação local — Etapa 09.4

Extraia o ZIP na raiz de fase_3, preservando as pastas.
O relatório da Etapa 09.3 deve permanecer no caminho original:
reports/analytics/modelagem/logistica_2023_592884fa4c584c96bed44aac60464865.json.
Não altere os arquivos das etapas anteriores.

Na branch fase3/09-modelagem-supervisionada, execute:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa09_4.ps1"
```

O script usa exclusivamente a .venv do projeto. Executa apenas os novos
testes e a Random Forest real em 2023 (285 florestas previstas). O progresso
aparece a cada fold externo. Pode demorar alguns minutos; nenhum novo
treinamento da logística ou baseline, nem reinstalação de dependências,
é realizado. Os recibos anteriores são conferidos, sem ajuste de modelos.

Aguarde FLORESTA: APROVADA e envie o arquivo random_forest_2023_<id>.json
gerado. Em caso de falha, envie a mensagem do terminal. Não regenere
hashes para forçar a aprovação, não acesse 2024 e não faça commit ainda.
