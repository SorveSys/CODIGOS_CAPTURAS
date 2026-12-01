
FROM python:3.13-slim

# ========================================
# VARIÁVEIS DE AMBIENTE
# ========================================

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib \
    TZ=America/Sao_Paulo

# ========================================
# DIRETÓRIO DA APLICAÇÃO
# ========================================

WORKDIR /app

# ========================================
# DEPENDÊNCIAS DO SISTEMA
# ========================================

RUN apt-get update && apt-get install -y --no-install-recommends \
    tzdata \
    ca-certificates \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# ========================================
# DEPENDÊNCIAS PYTHON
# ========================================

COPY requirements.txt .

RUN python -m pip install --no-cache-dir -r requirements.txt

# ========================================
# ARQUIVOS DA APLICAÇÃO
# ========================================

COPY app.py .
COPY services/ ./services/
COPY assets/ ./assets/

# ========================================
# USUÁRIO SEM PRIVILÉGIOS ROOT
# ========================================

RUN groupadd --system sorvesys \
    && useradd --system \
        --gid sorvesys \
        --create-home sorvesys \
    && mkdir -p /tmp/matplotlib \
    && chown -R sorvesys:sorvesys /app /tmp/matplotlib

USER sorvesys

# ========================================
# PORTA DA API
# ========================================

EXPOSE 8000

# ========================================
# HEALTH CHECK
# ========================================

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).close()" || exit 1

# ========================================
# INICIALIZAÇÃO DO MICROSSERVIÇO
# ========================================

CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
