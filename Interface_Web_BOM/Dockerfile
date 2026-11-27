FROM python:3.14-slim

WORKDIR /app

# Installe uv depuis l'image officielle
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Installe les dépendances en amont pour bénéficier du cache Docker
COPY requirements.txt .
RUN uv pip install --system --no-cache -r requirements.txt

# Copie le code du projet
COPY . .

EXPOSE 8501

CMD ["python", "-m", "streamlit", "run", "src/__init__.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]