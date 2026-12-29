FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && mkdir /app/data && chown 10001:10001 /app/data
COPY diagnostics.py groq_input.py server.py services.py probes.py console.py monitor.py analyst.py knowledge.py engine.py index.html console.html ./
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=2)"
CMD ["uvicorn","server:app","--host","0.0.0.0","--port","8080","--workers","1","--no-proxy-headers","--limit-concurrency","64"]
