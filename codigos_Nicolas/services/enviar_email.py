
import os
import ssl
import smtplib
import logging

from io import BytesIO
from pathlib import Path
from email.message import EmailMessage
from email.utils import formataddr
from dotenv import load_dotenv
from datetime import datetime
from zoneinfo import ZoneInfo
from html import escape


# =========================================================
# CONFIGURAÇÕES
# =========================================================

BASE_DIR = Path(__file__).resolve().parents[1]

load_dotenv(BASE_DIR / ".env")

FUSO_HORARIO = ZoneInfo("America/Sao_Paulo")

logger = logging.getLogger(__name__)


# =========================================================
# CONFIGURAÇÕES SMTP
# =========================================================

def carregar_configuracoes():

    configuracoes = {
        "host": os.getenv("SMTP_HOST", "smtp.gmail.com"),
        "porta": int(os.getenv("SMTP_PORT", "587")),
        "usuario": os.getenv("SMTP_USER"),
        "senha": os.getenv("SMTP_PASSWORD"),
        "nome_remetente": os.getenv(
            "SMTP_FROM_NAME",
            "SorveSys"
        ),
        "timeout": int(os.getenv("SMTP_TIMEOUT", "30"))
    }

    if not configuracoes["usuario"]:
        raise ValueError(
            "Variável SMTP_USER não configurada."
        )

    if not configuracoes["senha"]:
        raise ValueError(
            "Variável SMTP_PASSWORD não configurada."
        )

    return configuracoes


# =========================================================
# FORMATAÇÃO
# =========================================================

def formatar_data(valor):

    if not valor:
        return "Não disponível"

    try:
        data = datetime.fromisoformat(
            str(valor).replace("Z", "+00:00")
        )

        if data.tzinfo is None:
            data = data.replace(tzinfo=FUSO_HORARIO)

        return data.astimezone(
            FUSO_HORARIO
        ).strftime("%d/%m/%Y às %H:%M")

    except (ValueError, TypeError):
        return str(valor)


def formatar_status(status):

    status_labels = {
        "normal": "Normal",
        "moderado": "Moderado",
        "critico": "Crítico",
        "indisponivel": "Indisponível"
    }

    return status_labels.get(
        status,
        "Não disponível"
    )


def obter_cor_status(status):

    cores = {
        "normal": "#16A34A",
        "moderado": "#D97706",
        "critico": "#DC2626",
        "indisponivel": "#64748B"
    }

    return cores.get(status, "#64748B")


# =========================================================
# CORPO DO E-MAIL EM TEXTO
# =========================================================

def criar_corpo_texto(nome_usuario, dados):

    servidor = dados["servidor"]
    resumo = dados.get("resumo", {})

    modo = (
        "Simulação histórica"
        if dados.get("modo") == "simulacao"
        else "Monitoramento operacional"
    )

    return f"""
Olá, {nome_usuario}.

O relatório consolidado de análise preditiva solicitado
na plataforma SorveSys está disponível em anexo.

IDENTIFICAÇÃO DO SERVIDOR

Servidor: {servidor.get("id")}
Tipo: {servidor.get("tipo")}
Endereço IP: {servidor.get("ip")}
Praça de pedágio: {servidor.get("nome_praca")}

RESUMO DA ANÁLISE

Modo: {modo}
Data de referência: {formatar_data(dados.get("dataReferencia"))}
Janela histórica: {dados.get("janelaHistoricaHoras", 24)} horas
Horizonte de previsão: {dados.get("horizonteHoras")} horas

Métricas disponíveis: {resumo.get("metricasDisponiveis", 0)}
Métricas com baixo ajuste: {resumo.get("metricasComBaixoAjuste", 0)}
Diagnóstico geral: {formatar_status(resumo.get("nivelGeral"))}

Consulte o PDF para visualizar os gráficos, indicadores,
diagnósticos e recomendações técnicas.

As previsões representam estimativas matemáticas e não
garantem a ocorrência de eventos futuros.

Atenciosamente,
Equipe SorveSys

Este é um e-mail automático gerado pela plataforma.
""".strip()


# =========================================================
# CORPO DO E-MAIL EM HTML
# =========================================================

def criar_corpo_html(nome_usuario, dados):

    servidor = dados["servidor"]
    resumo = dados.get("resumo", {})

    def seguro(valor):
        return escape(str(
            valor if valor is not None else "N/D"
        ))

    nome = seguro(nome_usuario)

    nivel = resumo.get(
        "nivelGeral",
        "indisponivel"
    )

    status = formatar_status(nivel)
    cor_status = obter_cor_status(nivel)

    simulacao = dados.get("modo") == "simulacao"

    modo = (
        "Simulação histórica"
        if simulacao
        else "Monitoramento operacional"
    )

    aviso_simulacao = ""

    if simulacao:
        aviso_simulacao = """
        <div style="
            background:#FFF7ED;
            border-left:4px solid #D97706;
            padding:14px;
            margin:20px 0;
            color:#92400E;
            font-size:13px;
        ">
            <strong>Simulação histórica</strong><br>
            Esta análise utiliza uma referência temporal
            histórica e não representa necessariamente
            a condição atual do servidor.
        </div>
        """

    return f"""
<!DOCTYPE html>
<html lang="pt-BR">

<body style="
    margin:0;
    padding:24px;
    background:#F1F5F9;
    font-family:Arial,Helvetica,sans-serif;
    color:#1E293B;
">

<table role="presentation" width="100%"
       cellspacing="0" cellpadding="0">

<tr>
<td align="center">

<table role="presentation"
       width="100%"
       cellspacing="0"
       cellpadding="0"
       style="
           max-width:620px;
           background:#FFFFFF;
           border:1px solid #E2E8F0;
       ">

<tr>
<td style="
    padding:24px;
    background:#1E293B;
    border-top:5px solid #D97706;
">

    <div style="
        font-size:28px;
        font-weight:bold;
        color:#FFFFFF;
    ">
        Sorve<span style="color:#FF9A1A;">Sys</span>
    </div>

    <div style="
        font-size:12px;
        color:#CBD5E1;
        margin-top:6px;
    ">
        Monitoramento de infraestrutura
    </div>

</td>
</tr>

<tr>
<td style="padding:28px;">

    <h2 style="margin-top:0;font-size:22px;">
        Relatório de análise preditiva
    </h2>

    <p>Olá, <strong>{nome}</strong>.</p>

    <p style="line-height:1.6;">
        O relatório consolidado solicitado na plataforma
        SorveSys foi gerado com sucesso e está disponível
        em anexo.
    </p>

    {aviso_simulacao}

    <h3 style="color:#D97706;font-size:16px;">
        Identificação do servidor
    </h3>

    <table width="100%" cellspacing="0" cellpadding="10"
           style="font-size:13px;background:#F8FAFC;">

        <tr>
            <td><strong>Servidor</strong></td>
            <td>{seguro(servidor.get("id"))}</td>
        </tr>

        <tr>
            <td><strong>Tipo</strong></td>
            <td>{seguro(servidor.get("tipo"))}</td>
        </tr>

        <tr>
            <td><strong>Endereço IP</strong></td>
            <td>{seguro(servidor.get("ip"))}</td>
        </tr>

        <tr>
            <td><strong>Praça de pedágio</strong></td>
            <td>{seguro(servidor.get("nome_praca"))}</td>
        </tr>

        <tr>
            <td><strong>Modo</strong></td>
            <td>{seguro(modo)}</td>
        </tr>

        <tr>
            <td><strong>Data de referência</strong></td>
            <td>
                {seguro(formatar_data(dados.get("dataReferencia")))}
            </td>
        </tr>

        <tr>
            <td><strong>Horizonte de previsão</strong></td>
            <td>{seguro(dados.get("horizonteHoras"))} horas</td>
        </tr>

    </table>

    <h3 style="color:#D97706;font-size:16px;">
        Resumo da análise
    </h3>

    <table width="100%" cellspacing="0" cellpadding="12"
           style="background:#F1F5F9;text-align:center;">

        <tr>

            <td width="33%">
                <strong style="font-size:25px;">
                    {seguro(resumo.get("metricasDisponiveis", 0))}
                </strong>

                <div style="font-size:11px;color:#64748B;">
                    Métricas analisadas
                </div>
            </td>

            <td width="33%">
                <strong style="font-size:25px;">
                    {seguro(resumo.get("metricasComBaixoAjuste", 0))}
                </strong>

                <div style="font-size:11px;color:#64748B;">
                    Baixo ajuste
                </div>
            </td>

            <td width="34%">
                <strong style="
                    font-size:17px;
                    color:{cor_status};
                ">
                    {seguro(status)}
                </strong>

                <div style="font-size:11px;color:#64748B;">
                    Diagnóstico geral
                </div>
            </td>

        </tr>

    </table>

    <div style="
        background:#FFF7ED;
        padding:18px;
        margin-top:24px;
        border:1px solid #FED7AA;
    ">

        <strong style="color:#D97706;">
            Relatório PDF em anexo
        </strong>

        <p style="
            font-size:13px;
            line-height:1.6;
            margin-bottom:0;
        ">
            Consulte o documento para visualizar os gráficos
            de CPU, temperatura, memória RAM, armazenamento
            e latência, além dos diagnósticos e recomendações.
        </p>

    </div>

    <p style="
        font-size:12px;
        line-height:1.6;
        color:#64748B;
        margin-top:24px;
    ">
        As previsões representam estimativas matemáticas
        e não garantem a ocorrência de eventos futuros.
    </p>

    <p>
        Atenciosamente,<br>
        <strong>Equipe SorveSys</strong>
    </p>

</td>
</tr>

<tr>
<td style="
    padding:20px;
    background:#1E293B;
    color:#CBD5E1;
    font-size:11px;
    text-align:center;
">
    SorveSys | Monitoramento de infraestrutura
    <br><br>
    Este é um e-mail automático gerado pela plataforma.
</td>
</tr>

</table>

</td>
</tr>

</table>

</body>
</html>
"""


# =========================================================
# ENVIO DO RELATÓRIO
# =========================================================

def enviar_email(
    destinatario,
    nome_usuario,
    dados,
    pdf
):

    if (
        not isinstance(destinatario, str)
        or "@" not in destinatario
        or "\n" in destinatario
        or "\r" in destinatario
    ):
        raise ValueError(
            "Endereço de e-mail inválido."
        )

    if not isinstance(dados, dict):
        raise ValueError(
            "Dados do relatório inválidos."
        )

    if not dados.get("disponivel"):
        raise ValueError(
            "Análise consolidada indisponível."
        )

    if not dados.get("servidor"):
        raise ValueError(
            "Servidor não identificado."
        )

    if isinstance(pdf, BytesIO):
        pdf_bytes = pdf.getvalue()

    elif isinstance(pdf, bytes):
        pdf_bytes = pdf

    else:
        raise TypeError(
            "O PDF deve ser fornecido em BytesIO ou bytes."
        )

    if not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError(
            "O conteúdo fornecido não é um PDF válido."
        )

    configuracoes = carregar_configuracoes()

    servidor = dados["servidor"]

    id_servidor = int(servidor["id"])

    data_emissao = datetime.now(
        FUSO_HORARIO
    ).strftime("%Y%m%d_%H%M%S")

    nome_arquivo = (
        f"SorveSys_Relatorio_Preditivo_"
        f"Servidor_{id_servidor}_"
        f"{data_emissao}.pdf"
    )

    mensagem = EmailMessage()

    mensagem["Subject"] = (
        f"SorveSys | Relatório de Análise Preditiva "
        f"- Servidor {id_servidor}"
    )

    mensagem["From"] = formataddr((
        configuracoes["nome_remetente"],
        configuracoes["usuario"]
    ))

    mensagem["To"] = destinatario

    mensagem.set_content(
        criar_corpo_texto(nome_usuario, dados)
    )

    mensagem.add_alternative(
        criar_corpo_html(nome_usuario, dados),
        subtype="html"
    )

    mensagem.add_attachment(
        pdf_bytes,
        maintype="application",
        subtype="pdf",
        filename=nome_arquivo
    )

    contexto_ssl = ssl.create_default_context()

    try:

        with smtplib.SMTP(
            configuracoes["host"],
            configuracoes["porta"],
            timeout=configuracoes["timeout"]
        ) as smtp:

            smtp.ehlo()

            smtp.starttls(
                context=contexto_ssl
            )

            smtp.ehlo()

            smtp.login(
                configuracoes["usuario"],
                configuracoes["senha"]
            )

            recusados = smtp.send_message(
                mensagem,
                from_addr=configuracoes["usuario"],
                to_addrs=[destinatario]
            )

            if recusados:
                raise smtplib.SMTPRecipientsRefused(
                    recusados
                )

        logger.info(
            "Relatório do servidor %s aceito pelo SMTP.",
            id_servidor
        )

        return {
            "sucesso": True,
            "mensagem": "Relatório aceito pelo servidor SMTP.",
            "destinatario": destinatario,
            "servidor": id_servidor,
            "arquivo": nome_arquivo,
            "tamanhoBytes": len(pdf_bytes)
        }

    except smtplib.SMTPAuthenticationError as erro:

        logger.error(
            "Falha na autenticação SMTP."
        )

        raise RuntimeError(
            "Falha na autenticação SMTP. "
            "Verifique as credenciais configuradas."
        ) from erro

    except smtplib.SMTPException as erro:

        logger.error(
            "Falha no envio SMTP: %s",
            type(erro).__name__
        )

        raise RuntimeError(
            "Não foi possível enviar o relatório."
        ) from erro

    except OSError as erro:

        logger.error(
            "Falha na conexão com o servidor SMTP."
        )

        raise RuntimeError(
            "Não foi possível conectar ao servidor SMTP."
        ) from erro
