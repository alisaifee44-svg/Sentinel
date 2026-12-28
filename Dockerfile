FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 SENTINEL_CONTAINER=1
RUN mkdir /app/data && chown 10001:10001 /app/data
COPY local.py monitor.py analyst.py knowledge.py engine.py index.html ./
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=2)"
CMD ["python", "-E", "-S", "local.py"]
