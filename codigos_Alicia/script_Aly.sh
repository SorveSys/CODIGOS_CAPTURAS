#!/bin/bash

### Deploy Automático - SorveSys (Captura de Rede) ###
#
# Uso: sudo bash script_Aly.sh
# Log: /var/log/sorvesys-coleta-alicia.log

set -e
set -o pipefail

# ======================================================
# CONFIGURAÇÕES
# ======================================================

REPO="https://github.com/SorveSys/CODIGOS_CAPTURAS.git"
REPO_BRANCH="${REPO_BRANCH:-main}"

PASTA_REPO="/opt/sorvesys-captura-alicia"
PASTA_CONFIG="/etc/sorvesys"
PASTA_RELATORIOS="/var/lib/sorvesys/relatorios"
ARQUIVO_ENV="$PASTA_CONFIG/captura_alicia.env"

IMAGEM="captura-de-rede:2.0"
CONTAINER="captura-de-rede"
LOG="/var/log/sorvesys-coleta-alicia.log"

DB_HOST="${DB_HOST:-35.171.71.79}"
DB_USER="${DB_USER:-agente_pedagio}"
DB_NAME="${DB_NAME:-sorvesys_db}"
DB_PORT=3306
TZ="${TZ:-America/Sao_Paulo}"

# ======================================================
# FUNÇÕES AUXILIARES
# ======================================================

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
        echo "------ Últimas linhas do log ------"
        tail -n 20 "$LOG"
        echo "-----------------------------------"
        exit 1
    fi
}

buscar_configuracao() {
    local chave="$1"

    if [ -f "$ARQUIVO_ENV" ]; then
        sed -n "s/^${chave}=//p" "$ARQUIVO_ENV" | head -n 1
    fi
}

# ======================================================
# INICIALIZAÇÃO
# ======================================================

echo "======================================================="
echo "         INSTALAÇÃO - SORVESYS CAPTURA DE REDE         "
echo "======================================================="
echo ""

if [ "$EUID" -ne 0 ]; then
    falhar "Execute com sudo bash script_Aly.sh."
fi

touch "$LOG"
chmod 600 "$LOG"

# ======================================================
# ETAPA 1 - CREDENCIAIS
# ======================================================

echo "[1/6] Configurando credenciais..."

DB_PASSWORD="${DB_PASSWORD:-$(buscar_configuracao DB_PASSWORD)}"

if [ -z "$DB_PASSWORD" ] && [ -t 0 ]; then
    read -r -s -p "Senha do usuário '$DB_USER' no banco: " DB_PASSWORD
    echo ""
fi

[ -n "$DB_PASSWORD" ] || falhar "DB_PASSWORD não informada."

# ======================================================
# ETAPA 2 - DEPENDÊNCIAS
# ======================================================

echo "[2/6] Instalando dependências do sistema..."

export DEBIAN_FRONTEND=noninteractive

executar "Falha ao atualizar pacotes." apt-get update -y
executar "Falha ao instalar dependências." apt-get install -y git curl ca-certificates iproute2

if ! command -v docker &> /dev/null; then
    echo "   Instalando Docker..."
    executar "Falha ao instalar Docker." apt-get install -y docker.io
else
    echo "   Docker já instalado."
fi

executar "Falha ao iniciar Docker." systemctl enable --now docker

# ======================================================
# ETAPA 3 - REPOSITÓRIO
# ======================================================

echo "[3/6] Baixando código..."

if [ -d "$PASTA_REPO/.git" ]; then
    echo "   Atualizando repositório existente..."
    executar "Falha ao buscar atualizações do repositório." git -C "$PASTA_REPO" fetch origin "$REPO_BRANCH"
    executar "Falha ao atualizar repositório." git -C "$PASTA_REPO" reset --hard "origin/$REPO_BRANCH"
else
    rm -rf "$PASTA_REPO"
    executar "Falha ao clonar repositório." git clone --branch "$REPO_BRANCH" --single-branch "$REPO" "$PASTA_REPO"
fi

cd "$PASTA_REPO" || falhar "Diretório $PASTA_REPO não encontrado."

for arquivo in \
    ./codigos_Alicia/Aly.Dockerfile \
    ./codigos_Alicia/requirements.txt \
    ./codigos_Alicia/rede.jar \
    ./codigos_Alicia/relatorio_raiox.py
do
    [ -f "$arquivo" ] || falhar "Arquivo obrigatório ausente: $arquivo"
done

# ======================================================
# ETAPA 4 - ARQUIVO DE CONFIGURAÇÃO
# ======================================================

echo "[4/6] Configurando ambiente..."

HOST_IP=$(ip -4 route get 1.1.1.1 2>/dev/null \
    | awk '{for (i=1;i<=NF;i++) if ($i=="src") {print $(i+1); exit}}' \
    || true)

if [ -z "$HOST_IP" ]; then
    HOST_IP=$(hostname -I | awk '{print $1}')
fi

[ -n "$HOST_IP" ] || falhar "Não consegui descobrir o IP da máquina."

mkdir -p "$PASTA_CONFIG" "$PASTA_RELATORIOS"

umask 077
ARQUIVO_TEMP=$(mktemp "$PASTA_CONFIG/captura_alicia.env.XXXXXX")

cat > "$ARQUIVO_TEMP" << EOF
DB_HOST=$DB_HOST
DB_PORT=$DB_PORT
DB_USER=$DB_USER
DB_PASS=$DB_PASSWORD
DB_PASSWORD=$DB_PASSWORD
DB_NAME=$DB_NAME
DB_DATABASE=$DB_NAME
HOST_IP=$HOST_IP
TZ=$TZ
PYTHONUNBUFFERED=1
MPLBACKEND=Agg
EOF

chmod 600 "$ARQUIVO_TEMP"
mv -f "$ARQUIVO_TEMP" "$ARQUIVO_ENV"
umask 022

echo "   Configuração salva em: $ARQUIVO_ENV"

# ======================================================
# ETAPA 5 - BUILD DOCKER
# ======================================================

echo "[5/6] Construindo imagem Docker..."

executar "Falha na construção da imagem Docker." \
    docker build -t "$IMAGEM" -f codigos_Alicia/Aly.Dockerfile .

# ======================================================
# ETAPA 6 - CONTAINER
# ======================================================

echo "[6/6] Inicializando container..."

if docker container inspect "$CONTAINER" > /dev/null 2>&1; then
    echo "   Removendo container anterior..."
    executar "Falha ao remover container anterior." docker rm -f "$CONTAINER"
fi

executar "Falha ao iniciar o container." \
    docker run -d \
    --name "$CONTAINER" \
    --net=host \
    --restart unless-stopped \
    --env-file "$ARQUIVO_ENV" \
    --log-driver json-file \
    --log-opt max-size=10m \
    --log-opt max-file=3 \
    "$IMAGEM" \
    java --enable-native-access=ALL-UNNAMED -Djdbc.drivers=com.mysql.cj.jdbc.Driver -jar /app/rede.jar

# ======================================================
# INFORMAÇÕES DA INSTALAÇÃO
# ======================================================

echo ""
echo "======================================================="
echo "              INSTALAÇÃO CONCLUÍDA!                    "
echo "======================================================="
echo ""
echo "Container:     $CONTAINER"
echo "Imagem:        $IMAGEM"
echo "IP detectado:  $HOST_IP"
echo "Relatórios:    $PASTA_RELATORIOS"
echo ""
echo "Monitoramento:"
echo "  sudo docker logs -f $CONTAINER"
echo "  sudo docker restart $CONTAINER"
echo ""
echo "Gerar relatório Raio-X:"
echo "  sudo docker run --rm --net=host --env-file $ARQUIVO_ENV -v $PASTA_RELATORIOS:/app/relatorios $IMAGEM python3 /app/codigos_Alicia/relatorio_raiox.py"
echo ""
echo "Log da instalação: $LOG"
echo "======================================================="
echo ""

docker ps --filter "name=$CONTAINER" --format "table {{.Names}}\t{{.Status}}"
echo ""
docker logs --tail 5 "$CONTAINER" 2>&1
