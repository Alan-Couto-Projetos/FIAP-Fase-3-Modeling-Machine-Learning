# Ingestion — Ingestão de Dados na Camada Bronze

## 1. Visão geral

O módulo de Ingestion é responsável por receber dados de diferentes fontes e disponibilizá-los na camada Bronze da arquitetura Medallion.

A implementação contempla três mecanismos de ingestão:

1. **BigQuery:** extração da tabela de alunos diretamente do Google BigQuery, com armazenamento local em CSV.
2. **Ingestão manual:** cópia de arquivos para a estrutura Bronze e publicação de eventos no Kafka.
3. **Monitoramento automático:** identificação de novos arquivos CSV na Bronze e publicação de eventos de ingestão.

A arquitetura permite trabalhar com fontes de dados heterogêneas, mantendo os arquivos originais organizados e disponibilizando eventos para os componentes responsáveis pelo processamento posterior.

## 2. Arquitetura da ingestão

```text
             FONTES DE DADOS
                    |
        +-----------+-----------+
        |           |           |
        v           v           v
     BigQuery    Arquivos    Arquivos
      Alunos      Manuais     na Bronze
        |           |           |
        v           v           v
   bigQuery_     ingest_file  watch_bronze
    alunos          .py         .py
        |           |           |
        v           v           v
      CSV       Cópia para    Monitoramento
        |        Bronze       de arquivos
        |           |           |
        +-----------+-----------+
                    |
                    v
             CAMADA BRONZE
                    |
                    v
             Evento de ingestão
                    |
                    v
                  KAFKA
                    |
                    v
          Consumidores de eventos
                    |
                    v
          Metadata / Qualidade /
             Processamento
```

## 3. Estrutura de diretórios

A camada de ingestão utiliza a seguinte organização:

```text
projeto/
│
├── data/
│   ├── bronze/
│   │   ├── dados_alunos/
│   │   │   └── AAAA-MM-DD/
│   │   │       └── alunos.csv
│   │   │
│   │   ├── municipio/
│   │   │   └── AAAA-MM-DD/
│   │   │       └── municipio.csv
│   │   │
│   │   ├── uf/
│   │   │   └── AAAA-MM-DD/
│   │   │       └── uf.csv
│   │   │
│   │   ├── meta_alfabetizacao_brasil/
│   │   ├── meta_alfabetizacao_uf/
│   │   └── meta_alfabetizacao_municipio/
│   │
│   └── .arquivos_publicados.json
│
└── src/
    └── ingestion/
        ├── bigQuery_alunos.py
        ├── ingest_file.py
        └── watch_bronze.py
```

Os arquivos são organizados por dataset e data de ingestão, permitindo identificar a origem e o período de entrada de cada arquivo.

## 4. Extração de dados do Google BigQuery

Arquivo: `src/ingestion/bigQuery_alunos.py`

O módulo realiza a extração dos dados de alunos diretamente de uma tabela do Google BigQuery.

### 4.1. Configuração

As configurações são obtidas por variáveis de ambiente, carregadas pelo `python-dotenv`.

| Variável | Finalidade |
|---|---|
| `PROJECT_ID` | Projeto Google Cloud utilizado pelo cliente |
| `BIGQUERY_LOCATION` | Localização da consulta no BigQuery |
| `TABLE_ID` | Identificador completo da tabela de origem |

O módulo utiliza:

```python
load_dotenv()
```

Para carregar as configurações de um arquivo `.env`.

### 4.2. Processo de extração

A função `main()` executa as seguintes operações:

1. Inicializa o cliente do BigQuery.
2. Define o projeto e a localização.
3. Executa uma consulta SQL para selecionar todos os registros da tabela configurada.
4. Converte o resultado da consulta para um DataFrame.
5. Cria um diretório de destino utilizando a data atual.
6. Exporta os dados para CSV.
7. Registra a quantidade de registros extraídos.

Consulta utilizada:

```sql
SELECT *
FROM `TABLE_ID`
```

A extração é completa, sem filtros ou limitações de período definidos na consulta.

### 4.3. Armazenamento

O arquivo é salvo em:

```text
data/bronze/dados_alunos/AAAA-MM-DD/alunos.csv
```

O nome da pasta é definido dinamicamente pela data de execução.

O CSV é gerado sem a coluna de índice do DataFrame.

### 4.4. Logging e tratamento de erros

O módulo registra:

- Início da extração.
- Conversão dos dados para CSV.
- Quantidade de registros extraídos.
- Caminho do arquivo gerado.
- Erros durante a execução.

As exceções são capturadas e registradas no log.

**Observação:** o código apresentado utiliza `query_job.to_dataframe()`. Apesar da mensagem de log mencionar Storage API, não existe uma chamada explícita à BigQuery Storage API nesse módulo. O uso efetivo dessa API depende da configuração e das bibliotecas disponíveis no ambiente.

O módulo também não publica diretamente um evento Kafka após salvar o CSV. A publicação pode ocorrer posteriormente pelo monitoramento da Bronze.

## 5. Ingestão manual de arquivos

Arquivo: `src/ingestion/ingest_file.py`

O módulo permite inserir arquivos externos na camada Bronze, copiando-os para a estrutura padronizada e publicando um evento de ingestão no Kafka.

### 5.1. Função principal

```python
ingerir_arquivo(arquivo_origem, dataset)
```

Parâmetros:

| Parâmetro | Descrição |
|---|---|
| `arquivo_origem` | Caminho do arquivo que será ingerido |
| `dataset` | Nome do conjunto de dados de destino |

### 5.2. Processo de ingestão

A função executa as seguintes etapas:

1. Recebe o caminho do arquivo e o dataset.
2. Resolve caminhos relativos com base na raiz de execução (`Path.cwd()`).
3. Verifica se o arquivo de origem existe.
4. Cria o diretório de destino na Bronze.
5. Verifica se já existe um arquivo com o mesmo nome no destino.
6. Copia o arquivo utilizando `shutil.copy2()`.
7. Cria um evento de ingestão.
8. Publica o evento no Kafka.
9. Registra a conclusão da operação.

### 5.3. Estrutura de destino

O arquivo é armazenado em:

```text
data/bronze/<dataset>/AAAA-MM-DD/<arquivo_original>
```

O diretório é criado automaticamente quando necessário.

A função `shutil.copy2()` preserva os metadados de arquivo que podem ser copiados pelo sistema operacional, além do conteúdo.

### 5.4. Eventos Kafka

Após a cópia, o módulo utiliza:

```python
criar_evento_ingestao(
    dataset=dataset,
    file_path=str(destino.resolve())
)
```

O evento é publicado por:

```python
publicar_evento(evento)
```

A criação do evento e sua publicação são delegadas aos módulos `src.messaging.schemas` e `src.messaging.producer`.

O conteúdo e o formato completo do evento dependem da implementação desses módulos.

### 5.5. Tratamento de erros

O módulo interrompe a ingestão quando:

- O arquivo de origem não existe.
- O arquivo de destino já existe.
- A cópia ou a publicação do evento gera uma exceção.

As condições de arquivo inexistente e arquivo duplicado são registradas no log e retornadas como exceções.

### 5.6. Execução

O módulo recebe dois argumentos pela linha de comando:

```bash
python -m src.ingestion.ingest_file <arquivo_origem> <dataset>
```

Exemplo:

```bash
python -m src.ingestion.ingest_file arquivos/municipio.csv municipio
```

O exemplo copia `municipio.csv` para o dataset `municipio` na Bronze e publica o evento correspondente.

## 6. Monitoramento automático da Bronze

Arquivo: `src/ingestion/watch_bronze.py`

O módulo monitora continuamente os arquivos CSV presentes na camada Bronze.

Seu objetivo é identificar arquivos novos ou modificados e publicar eventos Kafka para iniciar os processos posteriores.

### 6.1. Inicialização

A função `monitorar_bronze()`:

1. Garante que o diretório Bronze exista.
2. Verifica a presença dos datasets esperados.
3. Carrega o estado dos arquivos já publicados.
4. Inicializa o monitoramento contínuo.
5. Percorre recursivamente os diretórios procurando arquivos CSV.

O intervalo entre as verificações é de cinco segundos.

### 6.2. Verificação dos datasets

A função `verificar_bronze_na_inicializacao()` utiliza:

```python
find_dataset_files()
```

E compara os resultados com a lista de datasets definida em:

```python
src.silver.common
```

Quando algum dataset está ausente, o módulo registra um erro informando quais fontes precisam ser ingeridas novamente.

Quando todos estão presentes, registra a conclusão da verificação.

Essa verificação inicial não interrompe automaticamente o monitoramento quando encontra datasets ausentes.

### 6.3. Identificação de arquivos novos ou modificados

O monitor percorre os arquivos CSV e coleta duas informações:

- Tamanho do arquivo em bytes.
- Data de modificação (`mtime`).

Essas informações formam uma assinatura:

```python
assinatura = {
    "size": estatisticas.st_size,
    "mtime": estatisticas.st_mtime,
}
```

O arquivo somente é considerado estável quando sua assinatura permanece igual em duas verificações consecutivas.

Esse mecanismo reduz a possibilidade de publicar eventos enquanto um arquivo ainda está sendo gravado.

### 6.4. Controle de arquivos publicados

O estado dos arquivos é armazenado em:

```text
data/.arquivos_publicados.json
```

As funções responsáveis são:

| Função | Responsabilidade |
|---|---|
| `carregar_estado()` | Recupera o histórico de arquivos publicados |
| `salvar_estado()` | Persiste o estado atualizado em JSON |

Cada arquivo é identificado pelo caminho absoluto.

Quando o tamanho e a data de modificação são iguais aos valores já registrados, o arquivo não gera um novo evento.

Quando a assinatura muda, o monitor considera que o arquivo foi modificado e publica um novo evento.

### 6.5. Publicação de eventos

Para cada arquivo novo ou modificado, o monitor:

1. Identifica o dataset pelo nome da pasta correspondente.
2. Cria o evento de ingestão.
3. Informa o caminho absoluto do arquivo.
4. Publica o evento no Kafka.
5. Atualiza o estado persistido.
6. Registra a publicação no log.

A identificação do dataset utiliza:

```python
dataset = caminho.parent.parent.name
```

Essa lógica pressupõe a seguinte estrutura:

```text
bronze/dataset/data/arquivo.csv
```

### 6.6. Execução contínua

O monitor funciona em loop infinito:

```python
while True:
    # Verificação dos arquivos
    time.sleep(5)
```

O processo deve permanecer ativo para detectar novos arquivos ou modificações.

### 6.7. Tratamento de erros

Erros durante o monitoramento são registrados com `logging.exception()`.

O tratamento ocorre dentro do processamento de cada arquivo, permitindo que o loop continue verificando os demais arquivos.

## 7. Integração com Kafka

Os módulos `ingest_file.py` e `watch_bronze.py` publicam eventos utilizando os componentes:

```python
from src.messaging.producer import publicar_evento
from src.messaging.schemas import criar_evento_ingestao
```

O mecanismo de eventos permite desacoplar a entrada dos arquivos do processamento posterior.

O fluxo conceitual é:

```text
Arquivo disponível na Bronze
            |
            v
Criação do evento
            |
            v
Publicação no Kafka
            |
            v
Tópico de eventos
            |
            v
Consumidores
            |
            +--------------------+
            |                    |
            v                    v
     Geração de metadata    Transformação Silver
```

O tópico, o formato do evento, as políticas de entrega e as configurações de conexão são definidos nos módulos de mensageria, não nos três arquivos de ingestão apresentados.

## 8. Logs e monitoramento

Os três módulos utilizam o sistema interno de logging:

```python
configurar_logger(...)
```

Os logs de ingestão são organizados na pasta:

```text
src_logger/ingestion_logger
```

Os principais eventos registrados incluem:

- Início da extração BigQuery.
- Conclusão da extração.
- Quantidade de registros extraídos.
- Caminho dos arquivos gerados.
- Arquivos copiados para a Bronze.
- Publicação de eventos Kafka.
- Datasets ausentes.
- Arquivos novos ou modificados.
- Erros durante a execução.

## 9. Dependências

As principais bibliotecas utilizadas são:

```text
google-cloud-bigquery
pandas
python-dotenv
```

Também são utilizados módulos internos:

```text
src.messaging.schemas
src.messaging.producer
src.monitoring.logging_config
src.silver.common
```

Para a extração do BigQuery, é necessário configurar a autenticação do Google Cloud e conceder à identidade utilizada as permissões de consulta necessárias.

## 10. Configuração das variáveis de ambiente

Exemplo de arquivo `.env` para a extração dos alunos:

```env
PROJECT_ID=seu-projeto
BIGQUERY_LOCATION=US
TABLE_ID=projeto.dataset.tabela
```

O arquivo `.env` deve permanecer fora do controle de versão quando contiver informações sensíveis ou configurações privadas.

O módulo `ingest_file.py` e o `watch_bronze.py` não dependem diretamente dessas três variáveis.

## 11. Execução dos módulos

### 11.1. Extração de alunos via BigQuery

```bash
python -m src.ingestion.bigQuery_alunos
```

Resultado: criação do CSV de alunos na Bronze.

### 11.2. Ingestão manual de arquivos

```bash
python -m src.ingestion.ingest_file <arquivo_origem> <dataset>
```

Resultado: cópia do arquivo para a Bronze e publicação de evento Kafka.

### 11.3. Monitoramento automático

```bash
python -m src.ingestion.watch_bronze
```

Resultado: monitoramento contínuo dos CSVs e publicação de eventos para arquivos novos ou modificados.

## 12. Características e limitações da implementação

1. **Extração completa:** a consulta BigQuery utiliza `SELECT *`, sem filtros ou processamento incremental por período.
2. **Conversão em memória:** `to_dataframe()` carrega o resultado da consulta em um DataFrame antes da exportação. O módulo não implementa extração em lotes.
3. **Data de ingestão:** a organização dos arquivos utiliza a data de execução, e não uma data de referência existente nos dados.
4. **Evento após cópia:** a ingestão manual publica o evento depois de copiar o arquivo para a Bronze.
5. **Monitoramento por polling:** a identificação de novos arquivos depende de verificações periódicas a cada cinco segundos.
6. **Detecção de estabilidade:** o monitor utiliza tamanho e data de modificação para identificar arquivos estáveis; não calcula hash para detectar alterações.
7. **Persistência do estado:** o histórico do monitor fica em um arquivo JSON local. Não existe, nesse módulo, sincronização desse estado com Kafka ou outro banco.
8. **Publicação e estado:** o estado é salvo depois da publicação do evento. Uma falha entre essas operações pode fazer com que o arquivo seja publicado novamente na próxima verificação.
9. **Caminho do dataset:** o monitor pressupõe a estrutura `bronze/dataset/data/arquivo.csv` para identificar corretamente o dataset.
10. **Falha na extração:** o módulo BigQuery registra a exceção, mas não a propaga nem retorna explicitamente um código de erro diferente de zero.
11. **Ausência de validação de conteúdo:** os módulos de ingestão não executam, por si só, validações completas de esquema, qualidade ou regras de negócio dos CSVs.
12. **Idempotência:** a ingestão manual impede a cópia quando o arquivo de mesmo nome já existe no destino. O monitor utiliza a assinatura de tamanho e modificação para controlar republicações, mas não garante idempotência ponta a ponta.

## 13. Resultado esperado

Ao final do processo, os dados das diferentes fontes estão armazenados na camada Bronze, organizados por dataset e data.

Os arquivos inseridos manualmente ou identificados pelo monitoramento geram eventos Kafka que permitem acionar os consumidores responsáveis pelas etapas seguintes da arquitetura.

A camada de ingestão fornece, portanto:

- Extração de dados do Google BigQuery.
- Armazenamento local em CSV.
- Ingestão de arquivos externos.
- Organização por dataset e data.
- Monitoramento contínuo da Bronze.
- Identificação de arquivos novos ou modificados.
- Publicação de eventos Kafka.
- Registro operacional por logs.

Essa implementação constitui a porta de entrada dos dados na arquitetura Medallion, conectando as fontes de origem à camada Bronze e ao processamento orientado a eventos.