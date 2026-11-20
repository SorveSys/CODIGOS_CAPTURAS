# Script de captura de dados de componentes de hardware
import json
import os
import socket
import sys
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

import psutil as ps
import mysql.connector
from dotenv import load_dotenv


# Lê as variáveis do arquivo .env
load_dotenv()

# Fuso horário dos registros (precisa do pacote tzdata instalado no container)
FUSO = ZoneInfo(os.getenv("TZ", "America/Sao_Paulo"))

# Configurações do Slack Webhook
SLACK_WEBHOOK_URL = os.getenv(
    "SLACK_WEBHOOK_URL",
    "https://hooks.slack.com/services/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",
)
LEITURAS_SEGUIDAS_LIMITE = int(os.getenv("SLACK_LEITURAS_LIMITE", "3"))

# Dicionário em memória para contar falhas consecutivas por métrica
contadores_alerta = {
    "Porcentagem de Uso (%)": 0,
    "Uso da Memoria (%)": 0,
    "Espaco em uso (%)": 0,
    "Temperatura (Celsius)": 0,
}

# Conexão e cursor ficam em variáveis globais para poderem ser recriados
conexao = None
cursor = None


def agora():
    # Horário de Brasília (sem tzinfo, para gravar direto em DATETIME)
    return datetime.now(FUSO).replace(tzinfo=None)


def conectar(espera=10):
    # Abre a conexão com o banco; tenta de novo até conseguir
    global conexao, cursor

    tentativa = 0

    while True:
        tentativa += 1

        try:
            conexao = mysql.connector.connect(
                host=os.getenv("DB_HOST"),
                port=int(os.getenv("DB_PORT", "3306")),
                user=os.getenv("DB_USER"),
                password=os.getenv("DB_PASSWORD"),
                database=os.getenv("DB_NAME"),
                connection_timeout=10,
            )
            cursor = conexao.cursor()
            print("\nConexão com o banco de dados bem-sucedida!")
            return

        except mysql.connector.Error as erro:
            print(
                f"Falha ao conectar no banco (tentativa {tentativa}): {erro}. "
                f"Nova tentativa em {espera}s..."
            )
            time.sleep(espera)


def fechar_conexao():
    # Fecha cursor e conexão sem estourar erro se já estiverem mortos
    global conexao, cursor

    try:
        if cursor is not None:
            cursor.close()
    except Exception:
        pass

    try:
        if conexao is not None:
            conexao.close()
    except Exception:
        pass

    cursor = None
    conexao = None


def garantir_conexao():
    # Chamada antes de cada ciclo: se a conexão caiu, reconecta
    global conexao, cursor

    try:
        conexao.ping(reconnect=True, attempts=3, delay=2)

        # Cursor novo a cada ciclo, para não reaproveitar um cursor de sessão antiga
        try:
            cursor.close()
        except Exception:
            pass
        cursor = conexao.cursor()

    except Exception as erro:
        print(f"Conexão com o banco perdida ({erro}). Reconectando...")
        fechar_conexao()
        conectar()


def buscar_ip():
    # 1. Tenta pegar o IP real da máquina repassado pelo Docker
    ip_env = os.environ.get('HOST_IP')
    if ip_env:
        return ip_env

    # 2. Fallback via Socket caso rode fora do Docker
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # UDP connect nao envia nada: so descobre qual IP local sai em direcao ao banco
        s.connect((os.getenv("DB_HOST"), 80))
        ip = s.getsockname()[0]
        return ip
    except OSError:
        return None
    finally:
        s.close()


def confirmar_servidor(ip):
    # Busca o servidor e os dados da concessionária vinculada
    sql = """
        SELECT 
            s.id,
            s.tipo,
            c.nome_praca,
            c.rodovia,
            c.km,
            c.cidade,
            c.uf
        FROM servidor s
        LEFT JOIN concessionaria c ON s.fk_concessionaria = c.id
        WHERE s.ip = %s
    """
    cursor.execute(sql, (ip,))

    resultados = cursor.fetchall()

    if len(resultados) == 0:
        return None
    
    if len(resultados) > 1:
        print("Mais de um servidor cadastrado com esse IP.")
        return None

    row = resultados[0]
    if row[2]:
        km_formatado = f"{row[4]:.1f}" if isinstance(row[4], (int, float)) else str(row[4])
        localizacao = f"{row[2]} — {row[3]}, km {km_formatado} ({row[5]}/{row[6]})"
    else:
        localizacao = "Concessionária não vinculada"

    return {
        "id": row[0],
        "tipo": row[1],
        "localizacao": localizacao,
    }


def enviar_slack(mensagem):
    # Envia a notificação formatada para o webhook do Slack
    if not SLACK_WEBHOOK_URL:
        print("[AVISO] SLACK_WEBHOOK_URL não configurada.")
        return

    payload = {"text": mensagem}
    req = urllib.request.Request(
        SLACK_WEBHOOK_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            print(f"[SLACK] Alerta enviado com sucesso! (Status {response.status})")
    except Exception as e:
        print(f"[SLACK] Erro ao enviar alerta: {e}")


def verificar_alerta_recorrente(ip_servidor, info_servidor, tipo_metrica, valor, limite_critico):
    # Monitora a recorrência e envia para o Slack apenas se persistir por LEITURAS_SEGUIDAS_LIMITE vezes
    if tipo_metrica not in contadores_alerta:
        return

    if valor > limite_critico:
        contadores_alerta[tipo_metrica] += 1
        print(
            f"[ALERTA] {tipo_metrica} acima do limite "
            f"({contadores_alerta[tipo_metrica]}/{LEITURAS_SEGUIDAS_LIMITE})"
        )

        # Dispara exclusivamente quando atinge a quantidade estipulada de leituras consecutivas
        if contadores_alerta[tipo_metrica] == LEITURAS_SEGUIDAS_LIMITE:
            unidade = "°C" if "Celsius" in tipo_metrica or "Temperatura" in tipo_metrica else "%"
            local_info = info_servidor.get("localizacao", "Não identificada") if info_servidor else "Não identificada"
            tipo_srv = info_servidor.get("tipo", "Não especificado") if info_servidor else "Não especificado"

            texto = (
                f"🚨 *ALERTA CRÍTICO - SORVESYS*\n"
                f"📍 *Localização:* {local_info}\n"
                f"🖥️ *Servidor (IP):* {ip_servidor} (Tipo: {tipo_srv})\n"
                f"📊 *Métrica:* {tipo_metrica}\n"
                f"⚠️ *Valor Atual:* {valor}{unidade} (Limite Crítico: {limite_critico}{unidade})\n"
                f"⏱️ *Status:* Persistente por {LEITURAS_SEGUIDAS_LIMITE} leituras seguidas."
            )
            enviar_slack(texto)
    else:
        # Se normalizou antes ou após bater a cota, reseta o contador
        if contadores_alerta[tipo_metrica] > 0:
            print(f"[OK] {tipo_metrica} normalizada. Contador zerado.")
        contadores_alerta[tipo_metrica] = 0


def capturar_temperatura():
    # Verifica se o psutil disponibiliza a função
    if not hasattr(ps, "sensors_temperatures"):
        return None

    try:
        temperaturas = ps.sensors_temperatures()

        for sensores in temperaturas.values():
            for sensor in sensores:
                if sensor.current is not None:
                    return sensor.current

    except (AttributeError, OSError):
        return None

    return None


def capturardados():
    print("\nCapturas sendo realizadas...\n")

    percentual_cpu = ps.cpu_percent(interval=1)
    percentual_ram = ps.virtual_memory().percent

    # Usa o caminho adequado para o sistema operacional
    caminho_disco = "C:\\" if os.name == "nt" else "/"

    disco_uso_percentual = ps.disk_usage(caminho_disco).percent
    disco_disponivel_percentual = 100 - disco_uso_percentual

    cpu_temperatura = capturar_temperatura()

    print("Uso da CPU (%):", percentual_cpu)
    print("Uso da RAM (%):", percentual_ram)
    print("Uso do Disco (%):", disco_uso_percentual)
    print("Disponibilidade do Disco (%):", disco_disponivel_percentual)
    print("Temperatura da CPU (°C):", cpu_temperatura)

    return (
        percentual_cpu,
        percentual_ram,
        disco_uso_percentual,
        disco_disponivel_percentual,
        cpu_temperatura,
    )


def buscar_configuracao(id_servidor, nome_componente):
    # Busca a configuração do componente para o servidor
    sql = """
        SELECT cfg.id
        FROM config AS cfg
        JOIN servidor AS s
            ON s.id = cfg.fk_servidor
        JOIN componente AS c
            ON c.id = cfg.fk_componente
        WHERE s.id = %s
          AND c.nome = %s
    """

    cursor.execute(sql, (id_servidor, nome_componente))
    resultado = cursor.fetchone()

    if resultado is None:
        return None

    return resultado[0]


def buscar_metrica(tipo_metrica, nome_componente):
    # Busca o ID da métrica
    sql = """
        SELECT m.id
        FROM metrica AS m
        JOIN componente AS c
            ON c.id = m.fk_componente
        WHERE m.tipo = %s
          AND c.nome = %s
    """

    cursor.execute(sql, (tipo_metrica, nome_componente))
    resultado = cursor.fetchone()

    if resultado is None:
        return None

    return resultado[0]


def definir_limite(id_registro, tipo_metrica, valor, ip_servidor=None, info_servidor=None):
    categoria = None
    descricao = None

    # Alertas de uso da CPU
    if tipo_metrica == "Porcentagem de Uso (%)":
        if valor > 85:
            categoria = "Critico"
            descricao = "Alerta: Uso da CPU Critico"
        elif valor > 70:
            categoria = "Moderado"
            descricao = "Alerta: Uso da CPU Moderado"
        verificar_alerta_recorrente(ip_servidor, info_servidor, tipo_metrica, valor, 85)

    # Alertas de uso da RAM
    elif tipo_metrica == "Uso da Memoria (%)":
        if valor > 90:
            categoria = "Critico"
            descricao = "Alerta: Uso da Memoria RAM Critico"
        elif valor > 75:
            categoria = "Moderado"
            descricao = "Alerta: Uso da Memoria RAM Moderado"
        verificar_alerta_recorrente(ip_servidor, info_servidor, tipo_metrica, valor, 90)

    # Alertas de espaço em uso no disco
    elif tipo_metrica == "Espaco em uso (%)":
        if valor > 90:
            categoria = "Critico"
            descricao = "Alerta: Uso do Disco Critico"
        elif valor > 75:
            categoria = "Moderado"
            descricao = "Alerta: Uso do Disco Moderado"
        verificar_alerta_recorrente(ip_servidor, info_servidor, tipo_metrica, valor, 90)

    # Alertas de espaço disponível no disco
    elif tipo_metrica == "Espaco disponivel (%)":
        if valor < 10:
            categoria = "Critico"
            descricao = "Alerta: Espaco livre do Disco Critico"
        elif valor < 25:
            categoria = "Moderado"
            descricao = "Alerta: Espaco livre do Disco Moderado"

    # Alertas de temperatura da CPU
    elif tipo_metrica == "Temperatura (Celsius)":
        if valor > 80:
            categoria = "Critico"
            descricao = "Alerta: Temperatura da CPU Critico"
        elif valor > 70:
            categoria = "Moderado"
            descricao = "Alerta: Temperatura da CPU Moderado"
        verificar_alerta_recorrente(ip_servidor, info_servidor, tipo_metrica, valor, 80)

    # Insere e exibe somente alertas moderados ou críticos
    if categoria is not None:
        sql = """
            INSERT INTO alerta (categoria, descricao, fk_registro)
            VALUES (%s, %s, %s)
        """

        cursor.execute(sql, (categoria, descricao, id_registro))

        print(f"[{categoria}] {descricao} | Valor: {valor}")

def garantir_configuracoes(id_servidor):
    # Cria em config o vínculo servidor <-> componente, se ainda não existir
    for nome_componente in ["CPU", "Memoria RAM", "Disco Rigido"]:

        if buscar_configuracao(id_servidor, nome_componente) is None: # busca config para cada componente
            sql = """
                INSERT INTO config (fk_componente, fk_servidor)
                SELECT id, %s
                FROM componente
                WHERE nome = %s
            """ # descobre o id do componente pelo nome

            cursor.execute(sql, (id_servidor, nome_componente)) # executa a querry

            if cursor.rowcount == 0:
                print(f"Componente '{nome_componente}' não existe na tabela componente.")
            else:
                print(f"Configuração criada: {nome_componente} (servidor {id_servidor})")

    conexao.commit()

def inserir_dados(info_servidor, ip_servidor, dados):
    (
        percentual_cpu,
        percentual_ram,
        disco_uso_percentual,
        disco_disponivel_percentual,
        cpu_temperatura,
    ) = dados

    id_servidor = info_servidor["id"]

    # Um único horário (Brasília) para todos os registros deste ciclo
    dt_hora = agora()

    sql = """
        INSERT INTO registro_monitoramento
            (fk_config, fk_metrica, valor, dt_hora)
        VALUES (%s, %s, %s, %s)
    """

    # Dados da CPU - uso percentual
    id_config = buscar_configuracao(id_servidor, "CPU")
    tipo_metrica = "Porcentagem de Uso (%)"
    id_metrica = buscar_metrica(tipo_metrica, "CPU")

    if id_config is not None and id_metrica is not None:
        cursor.execute(
            sql, (id_config, id_metrica, percentual_cpu, dt_hora)
        )
        id_registro = cursor.lastrowid
        definir_limite(id_registro, tipo_metrica, percentual_cpu, ip_servidor, info_servidor)

    # Dados da RAM - uso percentual
    id_config = buscar_configuracao(id_servidor, "Memoria RAM")
    tipo_metrica = "Uso da Memoria (%)"
    id_metrica = buscar_metrica(tipo_metrica, "Memoria RAM")

    if id_config is not None and id_metrica is not None:
        cursor.execute(
            sql, (id_config, id_metrica, percentual_ram, dt_hora)
        )
        id_registro = cursor.lastrowid
        definir_limite(id_registro, tipo_metrica, percentual_ram, ip_servidor, info_servidor)

    # Dados do disco - espaço em uso
    id_config = buscar_configuracao(id_servidor, "Disco Rigido")
    tipo_metrica = "Espaco em uso (%)"
    id_metrica = buscar_metrica(tipo_metrica, "Disco Rigido")

    if id_config is not None and id_metrica is not None:
        cursor.execute(
            sql, (id_config, id_metrica, disco_uso_percentual, dt_hora)
        )
        id_registro = cursor.lastrowid
        definir_limite(id_registro, tipo_metrica, disco_uso_percentual, ip_servidor, info_servidor)

    # Dados do disco - espaço disponível
    id_config = buscar_configuracao(id_servidor, "Disco Rigido")
    tipo_metrica = "Espaco disponivel (%)"
    id_metrica = buscar_metrica(tipo_metrica, "Disco Rigido")

    if id_config is not None and id_metrica is not None:
        cursor.execute(
            sql,
            (id_config, id_metrica, disco_disponivel_percentual, dt_hora),
        )
        id_registro = cursor.lastrowid
        definir_limite(id_registro, tipo_metrica, disco_disponivel_percentual, ip_servidor, info_servidor)

    # Temperatura: insere somente se houver leitura disponível
    if cpu_temperatura is not None:
        id_config = buscar_configuracao(id_servidor, "CPU")
        tipo_metrica = "Temperatura (Celsius)"
        id_metrica = buscar_metrica(tipo_metrica, "CPU")

        if id_config is not None and id_metrica is not None:
            cursor.execute(
                sql, (id_config, id_metrica, cpu_temperatura, dt_hora)
            )
            id_registro = cursor.lastrowid
            definir_limite(id_registro, tipo_metrica, cpu_temperatura, ip_servidor, info_servidor)

    # Confirma registros e alertas juntos
    conexao.commit()
    print("Dados inseridos com sucesso!")


# Confere uma única vez se o servidor existe no banco
try:

    conectar()

    ip = buscar_ip()

    if ip is None:

        print("Servidor não encontrado pelo I.P")
        sys.exit(1)

    info_servidor = confirmar_servidor(ip)

    if info_servidor is None:
        print(f"Nenhum servidor encontrado no banco com o IP {ip}.")
        sys.exit(1)

    id_servidor = info_servidor["id"]
    garantir_configuracoes(id_servidor)
    
    print(
        f"IP da máquina: {ip} | ID do servidor: {id_servidor} | "
        f"Tipo: {info_servidor['tipo']} | Localização: {info_servidor['localizacao']}"
    )

    while True:
        try:
            # Se o banco reiniciou ou a rede oscilou, reconecta antes de capturar
            garantir_conexao()

            dados = capturardados()
            inserir_dados(info_servidor, ip, dados)
            print("Dados gravados!")

        except Exception as erro:
            print("Erro durante o monitoramento:", erro)
            try:
                conexao.rollback()
            except Exception:
                # Conexão já morreu: o garantir_conexao() do próximo ciclo recria
                pass

        time.sleep(30)

except KeyboardInterrupt:
    print("\nMonitoramento encerrado.")

finally:
    fechar_conexao()
