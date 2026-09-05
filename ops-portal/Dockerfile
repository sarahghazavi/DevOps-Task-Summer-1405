FROM python:3.12-slim
WORKDIR /app
COPY app.py /app/app.py
EXPOSE 8888
HEALTHCHECK --interval=20s --timeout=5s --retries=5 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8888/healthz')"
CMD ["python", "/app/app.py"]
