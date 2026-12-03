FROM eclipse-temurin:26-jre

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib \
    TZ=America/Sao_Paulo

# O CapturaRede.jar foi compilado para Java 26 (class file version 70)
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    tzdata \
    ca-certificates \
    fonts-dejavu-core \
    && ln -snf /usr/share/zoneinfo/$TZ /etc/localtime \
    && echo $TZ > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY codigos_Alicia/requirements.txt /app/requirements.txt
RUN pip3 install --no-cache-dir --break-system-packages -r /app/requirements.txt

COPY codigos_Alicia/relatorio_raiox.py /app/codigos_Alicia/relatorio_raiox.py
COPY codigos_Alicia/CapturaRede.jar /app/CapturaRede.jar

RUN mkdir -p /app/relatorios /tmp/matplotlib
