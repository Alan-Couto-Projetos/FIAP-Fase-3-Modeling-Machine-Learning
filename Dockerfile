FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

WORKDIR /app

COPY requirements.txt requirements-lock.txt ./

RUN python -m pip install --no-cache-dir pip==26.3

RUN python -m pip install --no-cache-dir \
    -r requirements-lock.txt \
    -r requirements.txt \
    && python -m pip check

COPY . .

CMD ["python", "-m", "src.messaging.consumer"]