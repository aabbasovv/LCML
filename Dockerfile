FROM python:3.13-slim
WORKDIR /service
ENV LLM_BASE_URL=http://host.docker.internal:8080/v1 SHOP_DB=/state/shop.db PYTHONDONTWRITEBYTECODE=1
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt && mkdir /state && chown 65534:65534 /state
COPY agent/ agent/
COPY data/ data/
COPY app/ app/
COPY release.json serving.json ./
USER 65534:65534
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s CMD ["python","-c","import urllib.request as u;u.urlopen('http://127.0.0.1:8000/health',timeout=2)"]
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
