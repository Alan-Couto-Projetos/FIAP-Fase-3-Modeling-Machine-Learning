# Imagem exclusiva de testes ML; a imagem operacional nao e alterada.
FROM pipeline-testes:ci

WORKDIR /app

COPY requirements-ml.txt ./
RUN python -m pip install --no-cache-dir -r requirements-ml.txt -c requirements-lock.txt \
    && python -m pip check
