#!/bin/bash
# ==============================================================================
# Deploy do Coletor SorveSys — Versão Bernardino (Python + Java) em UMA EC2.
#
# Utiliza exclusivamente os artefatos em codigos_Bernardino/:
#   sorvesys-captura-py    -> codigos_Bernardino/captura_berna.py
#   sorvesys-captura-java  -> codigos_Bernardino/coletor_berna.jar
#
# Mantém os scripts e coletores padrão da equipe intactos.
#
# Uso:
#   chmod +x script_bernardino.sh
#   sudo ./script_bernardino.sh
# ==============================================================================

REPO_CAPTURA="${REPO_CAPTURA:-https://github.com/SorveSys/CODIGOS_CAPTURAS.git}"
PASTA_CAPTURA="/opt/sorvesys-captura-bernardino"
PASTA_CONFIG="/etc/sorvesys"
PASTA_BUFFER="/var/lib/sorvesys"
ARQUIVO_ENV="$PASTA_CONFIG/captura_bernardino.env"
IMAGEM="sorvesys-captura-bernardino:2.0"
LOG="/var/log/sorvesys-coleta-bernardino.log"

DB_HOST="${DB_HOST:-35.171.71.79}"
DB_USER="${DB_USER:-agente_pedagio}"
DB_NAME="${DB_NAME:-sorvesys_db}"
DB_PORT=3306
TZ="${TZ:-America/Sao_Paulo}"
SLACK_WEBHOOK_URL="${SLACK_WEBHOOK_URL:-}"
SLACK_LEITURAS_LIMITE="${SLACK_LEITURAS_LIMITE:-3}"
NET_TEST_HOST="${NET_TEST_HOST:-}"
NET_TEST_PORT="${NET_TEST_PORT:-}"
INTERVALO_COLETA_MS="${INTERVALO_COLETA_MS:-5000}"
INTERVALO_COLETA_SEG="${INTERVALO_COLETA_SEG:-30}"

falhar() {
    echo "[ERRO] $1"
    exit 1
}

executar() {
    local msg="$1"
    shift
    echo "--- $(date '+%F %T') \$ $*" >> "$LOG"
    if ! "$@" >> "$LOG" 2>&1; then
        echo "[ERRO] $msg"
        echo "------ últimas linhas de $LOG ------"
        tail -n 20 "$LOG"
        echo "------------------------------------"
        exit 1
    fi
}

if [ "$EUID" -ne 0 ]; then
    falhar "Execute este script com sudo."
fi

touch "$LOG" && chmod 600 "$LOG" || falhar "Não consegui criar o log $LOG."

if [ -z "${DB_PASSWORD:-}" ]; then
    if [ -t 0 ]; then
        read -r -s -p "Senha do usuário '$DB_USER' no banco: " DB_PASSWORD
        echo ""
    fi
    [ -n "${DB_PASSWORD:-}" ] || falhar "Defina DB_PASSWORD (ex.: sudo DB_PASSWORD='...' ./script_bernardino.sh)."
fi

if [ -z "${SLACK_WEBHOOK_URL:-}" ] && [ -t 0 ]; then
    read -r -p "URL do Webhook do Slack (Enter para pular): " SLACK_WEBHOOK_URL
fi
if [ -z "${SLACK_WEBHOOK_URL:-}" ]; then
    echo "   ⚠️  SLACK_WEBHOOK_URL não informada: alertas no Slack ficarão desativados."
fi

echo "🚀 [1/5] Instalando dependências base (git, docker)... (log: $LOG)"
export DEBIAN_FRONTEND=noninteractive
if ! apt-get update -y >> "$LOG" 2>&1; then
    echo "   ⚠️  apt-get update falhou (veja $LOG). Tentando instalar mesmo assim..."
fi
executar "Falha ao instalar pacotes (apt)." apt-get install -y git docker.io curl iproute2
executar "Não consegui iniciar o Docker." systemctl enable --now docker

echo "📥 [2/5] Obtendo os códigos de captura (versão Bernardino)..."
if [ "${PULAR_GIT:-0}" = "1" ]; then
    [ -d "$PASTA_CAPTURA" ] || falhar "PULAR_GIT=1, mas $PASTA_CAPTURA não existe."
    echo "   PULAR_GIT=1: usando os arquivos já presentes em $PASTA_CAPTURA (sem git)."
elif [ -d "$PASTA_CAPTURA/.git" ]; then
    git -C "$PASTA_CAPTURA" pull || falhar "git pull falhou."
else
    rm -rf "$PASTA_CAPTURA"
    git clone "$REPO_CAPTURA" "$PASTA_CAPTURA" || falhar "git clone falhou ($REPO_CAPTURA)."
fi

cd "$PASTA_CAPTURA" || falhar "Pasta $PASTA_CAPTURA não existe."

for arquivo in codigos_Bernardino/captura_berna.py codigos_Bernardino/coletor_berna.jar; do
    [ -f "$arquivo" ] || falhar "'$arquivo' não encontrado em $PASTA_CAPTURA."
done

if [ ! -f "requirements.txt" ]; then
cat > requirements.txt << 'EOF'
psutil==7.2.2
mysql-connector-python==26.7.0
python-dotenv==1.0.1
EOF
fi

echo "🔎 [3/5] Descobrindo o IP desta máquina e testando o banco..."
if [ -z "${HOST_IP:-}" ]; then
    DB_IP=$(getent ahostsv4 "$DB_HOST" 2>/dev/null | awk '{print $1; exit}')
    DB_IP="${DB_IP:-$DB_HOST}"
    HOST_IP=$(ip -4 route get "$DB_IP" 2>/dev/null | awk '{for (i=1;i<=NF;i++) if ($i=="src") {print $(i+1); exit}}')
    [ -n "$HOST_IP" ] || HOST_IP=$(hostname -I | awk '{print $1}')
fi
[ -n "$HOST_IP" ] || falhar "Não consegui descobrir o IP da máquina. Rode com HOST_IP=<ip>."

echo "   IP desta máquina (HOST_IP): $HOST_IP"
echo "   Banco: $DB_HOST:$DB_PORT (usuário $DB_USER, base $DB_NAME)"

if timeout 5 bash -c "exec 3<>/dev/tcp/$DB_HOST/$DB_PORT" 2>/dev/null; then
    echo "   ✅ Porta $DB_PORT do banco acessível."
else
    echo "   ⚠️  Não consegui abrir $DB_HOST:$DB_PORT. Os coletores usarão o buffer local até reconectar."
fi

mkdir -p "$PASTA_CONFIG" "$PASTA_BUFFER"
umask 077
cat > "$ARQUIVO_ENV" << EOF
DB_HOST=$DB_HOST
DB_PORT=$DB_PORT
DB_USER=$DB_USER
DB_PASS=$DB_PASSWORD
DB_PASSWORD=$DB_PASSWORD
DB_NAME=$DB_NAME
HOST_IP=$HOST_IP
TZ=$TZ
SLACK_WEBHOOK_URL=$SLACK_WEBHOOK_URL
SLACK_LEITURAS_LIMITE=$SLACK_LEITURAS_LIMITE
NET_TEST_HOST=$NET_TEST_HOST
NET_TEST_PORT=$NET_TEST_PORT
INTERVALO_COLETA_MS=$INTERVALO_COLETA_MS
INTERVALO_COLETA_SEG=$INTERVALO_COLETA_SEG
BUFFER_LOCAL_PATH=/var/lib/sorvesys/buffer_py.jsonl
BUFFER_JAVA_PATH=/var/lib/sorvesys/buffer_java.jsonl
PYTHONUNBUFFERED=1
EOF
chmod 600 "$ARQUIVO_ENV"
umask 022

echo "🐳 [4/5] Construindo a imagem $IMAGEM..."
if [ -f "codigos_Bernardino/Dockerfile.bernardino" ]; then
    DOCKERFILE_USO="codigos_Bernardino/Dockerfile.bernardino"
else
    DOCKERFILE_USO="Dockerfile.bernardino"
    cat > "$DOCKERFILE_USO" << 'EOF'
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV TZ=America/Sao_Paulo

RUN apt-get update && apt-get install -y --no-install-recommends \
    openjdk-17-jre-headless \
    python3 \
    python3-pip \
    tzdata \
    && ln -snf /usr/share/zoneinfo/$TZ /etc/localtime \
    && echo $TZ > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip3 install --no-cache-dir -r requirements.txt

COPY codigos_Bernardino/captura_berna.py /app/captura_berna.py
COPY codigos_Bernardino/coletor_berna.jar /app/coletor_berna.jar
EOF
fi

executar "docker build falhou." docker build -t "$IMAGEM" -f "$DOCKERFILE_USO" .

echo "▶️  [5/5] Iniciando os containers (versão Bernardino)..."
docker rm -f sorvesys-captura sorvesys-captura-py sorvesys-captura-java >> "$LOG" 2>&1

docker run -d --name sorvesys-captura-py \
    --net=host --restart unless-stopped \
    -v "$PASTA_BUFFER":/var/lib/sorvesys \
    --env-file "$ARQUIVO_ENV" \
    "$IMAGEM" python3 -u captura_berna.py >> "$LOG" 2>&1 || falhar "Não consegui iniciar o container Python (veja $LOG)."

docker run -d --name sorvesys-captura-java \
    --net=host --restart unless-stopped \
    -v "$PASTA_BUFFER":/var/lib/sorvesys \
    --env-file "$ARQUIVO_ENV" \
    "$IMAGEM" java -jar coletor_berna.jar >> "$LOG" 2>&1 || falhar "Não consegui iniciar o container Java (veja $LOG)."

sleep 8

echo ""
echo "======================================================================"
echo " Coletores SorveSys (Versão Bernardino) implantados."
echo " IP desta máquina: $HOST_IP"
echo " Buffer offline persistido em: $PASTA_BUFFER"
echo ""
echo " Acompanhar:"
echo "   sudo docker logs -f sorvesys-captura-py"
echo "   sudo docker logs -f sorvesys-captura-java"
echo "======================================================================"
docker ps --filter "name=sorvesys-captura" --format "table {{.Names}}\t{{.Status}}"
