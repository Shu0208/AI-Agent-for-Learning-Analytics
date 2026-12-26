FROM docker.io/library/python:3.12-slim AS common
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/srv
COPY rpc.py ./
FROM common AS runner
COPY app/worker.py ./
CMD ["python","worker.py"]
FROM common AS db
COPY storage.py ./
CMD ["python","storage.py"]
FROM common AS web
COPY *.py ./
COPY app/agent.py app/
COPY grading_lab/ grading_lab/
COPY evaluation/ evaluation/
COPY web/ web/
USER 10001:0
CMD ["python","server.py"]
