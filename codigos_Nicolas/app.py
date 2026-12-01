
import os
import secrets
import logging

from pathlib import Path
from typing import Any
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from fastapi import (
    FastAPI,
    HTTPException,
    Depends,
    Header
)

from fastapi.responses import Response

from pydantic import (
    BaseModel,
    Field
)

from services.gerar_relatorio import gerar_relatorio
from services.enviar_email import enviar_email


# =========================================================
# CONFIGURAÇÕES
# =========================================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

FUSO_HORARIO = ZoneInfo("America/Sao_Paulo")

API_KEY = os.getenv("API_KEY")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


# =========================================================
# INICIALIZAÇÃO DA API
# =========================================================

app = FastAPI(
    title="SorveSys - API de Relatórios",
    description=(
        "Microsserviço responsável pela geração e envio "
        "de relatórios consolidados de análise preditiva."
    ),
    version="1.0.0"
)


# =========================================================
# MODELOS DE REQUISIÇÃO
# =========================================================

class SolicitacaoRelatorio(BaseModel):

    dados: dict[str, Any]


class SolicitacaoEmail(BaseModel):

    destinatario: str = Field(
        min_length=5,
        max_length=254
    )

    nome_usuario: str = Field(
        min_length=1,
        max_length=150
    )

    dados: dict[str, Any]


# =========================================================
# AUTENTICAÇÃO ENTRE MICROSSERVIÇOS
# =========================================================

def verificar_api_key(
    x_api_key: str | None = Header(default=None)
):

    if not API_KEY:

        logger.error(
            "Chave de API não configurada."
        )

        raise HTTPException(
            status_code=503,
            detail="Serviço temporariamente indisponível."
        )

    if not x_api_key:

        raise HTTPException(
            status_code=401,
            detail="Chave de API não informada."
        )

    if not secrets.compare_digest(
        x_api_key.encode("utf-8"),
        API_KEY.encode("utf-8")
    ):

        raise HTTPException(
            status_code=403,
            detail="Chave de API inválida."
        )

    return True


# =========================================================
# VALIDAÇÃO DA ANÁLISE CONSOLIDADA
# =========================================================

def validar_dados(dados):

    if not dados.get("disponivel"):

        raise HTTPException(
            status_code=422,
            detail="Análise consolidada indisponível."
        )

    servidor = dados.get("servidor")

    if not isinstance(servidor, dict):

        raise HTTPException(
            status_code=422,
            detail="Servidor não identificado."
        )

    id_servidor = servidor.get("id")

    if (
        type(id_servidor) is not int
        or id_servidor <= 0
    ):

        raise HTTPException(
            status_code=422,
            detail="Identificador de servidor inválido."
        )

    if dados.get("modo") not in (
        "simulacao",
        "operacional"
    ):

        raise HTTPException(
            status_code=422,
            detail="Modo de análise inválido."
        )

    if dados.get("janelaHistoricaHoras") != 24:

        raise HTTPException(
            status_code=422,
            detail="A janela histórica deve ser de 24 horas."
        )

    horizonte = dados.get("horizonteHoras")

    if horizonte not in (1, 2, 3, 6, 12):

        raise HTTPException(
            status_code=422,
            detail="Horizonte de previsão inválido."
        )

    if not dados.get("dataReferencia"):

        raise HTTPException(
            status_code=422,
            detail="Data de referência não informada."
        )

    resumo = dados.get("resumo")

    if not isinstance(resumo, dict):

        raise HTTPException(
            status_code=422,
            detail="Resumo consolidado não informado."
        )

    analises = dados.get("analises")

    if not isinstance(analises, dict):

        raise HTTPException(
            status_code=422,
            detail="Análises das métricas não informadas."
        )

    metricas_esperadas = (
        "cpu",
        "temperatura",
        "ram",
        "discoUso",
        "discoDisponivel",
        "latencia"
    )

    for chave in metricas_esperadas:

        analise = analises.get(chave)

        if not isinstance(analise, dict):

            raise HTTPException(
                status_code=422,
                detail=f"Análise ausente: {chave}."
            )

        if analise.get("disponivel"):

            campos_obrigatorios = (
                "metrica",
                "periodo",
                "indicadores",
                "modelo",
                "qualidadeHistorico",
                "diagnostico",
                "historico",
                "previsao"
            )

            for campo in campos_obrigatorios:

                if campo not in analise:

                    raise HTTPException(
                        status_code=422,
                        detail=(
                            f"Campo {campo} ausente "
                            f"na métrica {chave}."
                        )
                    )

    possui_analise = any(
        analises[chave].get("disponivel")
        for chave in metricas_esperadas
    )

    if not possui_analise:

        raise HTTPException(
            status_code=422,
            detail="Nenhuma métrica disponível para análise."
        )

    return dados


# =========================================================
# NOME DO ARQUIVO
# =========================================================

def gerar_nome_arquivo(dados):

    id_servidor = dados["servidor"]["id"]

    data_emissao = datetime.now(
        FUSO_HORARIO
    ).strftime("%Y%m%d_%H%M%S")

    return (
        f"SorveSys_Relatorio_Preditivo_"
        f"Servidor_{id_servidor}_"
        f"{data_emissao}.pdf"
    )


# =========================================================
# ENDPOINT INICIAL
# =========================================================

@app.get("/")
def inicio():

    return {
        "mensagem": "API de relatórios SorveSys",
        "servico": "Analise Preditiva",
        "versao": "1.0.0"
    }


# =========================================================
# HEALTH CHECK
# =========================================================

@app.get("/health")
def verificar_saude():

    return {
        "status": "online",
        "servico": "sorvesys-relatorios",
        "versao": "1.0.0"
    }


# =========================================================
# GERAR RELATÓRIO PDF
# =========================================================

@app.post(
    "/relatorios/gerar",
    dependencies=[Depends(verificar_api_key)]
)
def gerar_relatorio_endpoint(
    solicitacao: SolicitacaoRelatorio
):

    dados = validar_dados(solicitacao.dados)

    id_servidor = dados["servidor"]["id"]

    logger.info(
        "Solicitação de PDF para o servidor %s.",
        id_servidor
    )

    pdf = None

    try:

        pdf = gerar_relatorio(dados)

        pdf_bytes = pdf.getvalue()

        nome_arquivo = gerar_nome_arquivo(dados)

        logger.info(
            "PDF gerado com sucesso para o servidor %s.",
            id_servidor
        )

        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="{nome_arquivo}"'
                ),
                "Cache-Control": "no-store"
            }
        )

    except Exception as erro:

        logger.error(
            "Falha na geração do PDF: %s",
            type(erro).__name__
        )

        raise HTTPException(
            status_code=500,
            detail="Não foi possível gerar o relatório."
        ) from erro

    finally:

        if pdf is not None:
            pdf.close()


# =========================================================
# GERAR E ENVIAR RELATÓRIO POR E-MAIL
# =========================================================

@app.post(
    "/relatorios/enviar",
    dependencies=[Depends(verificar_api_key)]
)
def enviar_relatorio_endpoint(
    solicitacao: SolicitacaoEmail
):

    dados = validar_dados(solicitacao.dados)

    destinatario = solicitacao.destinatario.strip()

    nome_usuario = solicitacao.nome_usuario.strip()

    if (
        destinatario.count("@") != 1
        or any(c.isspace() for c in destinatario)
        or not all(destinatario.split("@"))
        or not nome_usuario
    ):

        raise HTTPException(
            status_code=422,
            detail="Dados do destinatário inválidos."
        )

    id_servidor = dados["servidor"]["id"]

    logger.info(
        "Solicitação de envio para o servidor %s.",
        id_servidor
    )

    pdf = None

    try:

        pdf = gerar_relatorio(dados)

    except Exception as erro:

        logger.error(
            "Falha na geração do PDF: %s",
            type(erro).__name__
        )

        raise HTTPException(
            status_code=500,
            detail="Não foi possível gerar o relatório."
        ) from erro

    try:

        resultado = enviar_email(
            destinatario=destinatario,
            nome_usuario=nome_usuario,
            dados=dados,
            pdf=pdf
        )

        logger.info(
            "Envio aceito pelo SMTP para o servidor %s.",
            id_servidor
        )

        return resultado

    except Exception as erro:

        logger.error(
            "Falha no envio do relatório: %s",
            type(erro).__name__
        )

        raise HTTPException(
            status_code=502,
            detail="Não foi possível enviar o relatório."
        ) from erro

    finally:

        if pdf is not None:
            pdf.close()
