# Validacao local agrupada — Etapa 12

Sincronizar main e verificar ancestralidade do commit da Etapa 11 antes de
criar a branch fase3/12-risco-educacional. Copiar os oito arquivos do ZIP
manualmente para os caminhos relativos indicados, sem duplicar arquivos
de scripts em src/modeling. Executar na raiz do repositorio:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
& ".\scripts\validar_etapa12.ps1"
```

O script confere inventario, dependencias, cadeia de evidencias, calcula
indicadores somente da base de 2023, executa a regressao e amplia o CI.
Nao e necessario repetir etapas 09, 10 ou 11 em dados reais. Espera-se
462 testes em 33 modulos, incluindo 20 novos. Em caso de falha, preservar
logs e comunicar a mensagem; nao reexecutar a avaliacao temporal.

Enviar os arquivos da mesma pasta de tentativa
reports/analytics/modelagem/risco_educacional_2023_<tentativa>/:

- manifest.json (obrigatorio)
- regressao.txt (obrigatorio)
- municipios.csv (obrigatorio, agregados municipais)
- index.html (opcional, visualizacao)

Relatorios locais continuam ignorados pelo Git. Nao incluir modelo binario,
dados individuais, credenciais ou a base de 2024. Nao realizar commit antes
da verificacao dos resultados. CI remoto e merge permanecem pendentes.
