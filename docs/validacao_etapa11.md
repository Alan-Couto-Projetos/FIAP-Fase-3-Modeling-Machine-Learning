# Validacao agrupada da Etapa 11 (11.1 a 11.4)

Primeiro sincronizar a main apos merge 10 e verificar ancestralidade
da branch 10. Criar fase3/11-interpretabilidade. Extrair este ZIP na
raiz de fase_3, preservando os diretorios. Nao alterar o workflow antes
do script. Nao instalar novas dependencias.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa11.ps1"
```

A rotina executa todo o calculo real uma vez, usando somente 2023,
e uma regressao acumulada de 442 testes, sem novo treino real. CI e
configurado somente apos a regressao. Nao execute novamente Etapa 10.
Se falhar, preserve pasta de tentativa, log e estado do workflow.

Enviar os arquivos do mesmo diretorio indicado na saida:
- reports/analytics/modelagem/interpretabilidade_2023_<tentativa>/manifest.json
- reports/analytics/modelagem/interpretabilidade_2023_<tentativa>/regressao.txt

O relatorio index.html e opcional para inspecao visual e tem SHA256
registrado no manifesto. Nao enviar modelo, dados brutos ou outras
particoes. Nao fazer commit ate a verificacao dos resultados.
