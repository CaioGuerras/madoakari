FROM python:3.13-slim
RUN pip install --no-cache-dir cryptography maxminddb
WORKDIR /madoakari
COPY . .
# A configuração, a chave do servidor, o banco e os logins ficam em /dados, fora da imagem.
ENV HOME=/dados PAINEL_CONFIG=/dados/config.json PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
VOLUME /dados
USER 1000:1000
CMD ["python3", "servidor.py"]
