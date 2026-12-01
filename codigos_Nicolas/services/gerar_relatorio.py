
from io import BytesIO
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.utils import ImageReader

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    PageBreak,
    KeepTogether
)

from services.gerar_grafico import gerar_grafico


# =========================================================
# CONFIGURAÇÕES VISUAIS
# =========================================================

LARANJA = colors.HexColor("#D97706")
LARANJA_CLARO = colors.HexColor("#FFF7ED")
ESCURO = colors.HexColor("#1E293B")
CINZA = colors.HexColor("#64748B")
CINZA_CLARO = colors.HexColor("#F1F5F9")
BORDA = colors.HexColor("#E2E8F0")
VERDE = colors.HexColor("#16A34A")
VERMELHO = colors.HexColor("#DC2626")
BRANCO = colors.white

BASE_DIR = Path(__file__).resolve().parents[1]
LOGO_PATH = BASE_DIR / "assets" / "LOGO_RELATORIO.png"
FUSO_HORARIO = ZoneInfo("America/Sao_Paulo")

LARGURA_PAGINA, ALTURA_PAGINA = A4
MARGEM = 42
LARGURA_CONTEUDO = LARGURA_PAGINA - (MARGEM * 2) - 12

STATUS_CORES = {
    "normal": VERDE,
    "moderado": LARANJA,
    "critico": VERMELHO,
    "indisponivel": CINZA
}

STATUS_LABELS = {
    "normal": "Normal",
    "moderado": "Moderado",
    "critico": "Crítico",
    "indisponivel": "Indisponível"
}


# =========================================================
# ESTILOS
# =========================================================

def criar_estilos():
    estilos = getSampleStyleSheet()

    estilos.add(ParagraphStyle(
        name="TituloSorveSys",
        fontName="Helvetica-Bold",
        fontSize=23,
        leading=28,
        textColor=ESCURO,
        spaceAfter=10
    ))

    estilos.add(ParagraphStyle(
        name="SubtituloSorveSys",
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        textColor=LARANJA,
        spaceBefore=10,
        spaceAfter=8
    ))

    estilos.add(ParagraphStyle(
        name="TextoSorveSys",
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=ESCURO,
        spaceAfter=5
    ))

    estilos.add(ParagraphStyle(
        name="PequenoSorveSys",
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        textColor=CINZA,
        spaceAfter=4
    ))

    estilos.add(ParagraphStyle(
        name="TabelaSorveSys",
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        textColor=ESCURO
    ))

    estilos.add(ParagraphStyle(
        name="CabecalhoTabelaSorveSys",
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=11,
        textColor=BRANCO
    ))

    estilos.add(ParagraphStyle(
        name="KpiValorSorveSys",
        fontName="Helvetica-Bold",
        fontSize=22,
        leading=26,
        textColor=ESCURO,
        alignment=TA_CENTER
    ))

    estilos.add(ParagraphStyle(
        name="KpiLabelSorveSys",
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        textColor=CINZA,
        alignment=TA_CENTER
    ))

    return estilos


# =========================================================
# FUNÇÕES AUXILIARES
# =========================================================

def texto_seguro(valor):
    if valor is None:
        return "Não disponível"

    return escape(str(valor))


def formatar_numero(valor, casas=2):
    if valor is None:
        return "N/D"

    try:
        return f"{float(valor):.{casas}f}".replace(".", ",")
    except (ValueError, TypeError):
        return "N/D"


def formatar_valor(valor, unidade=""):
    if valor is None:
        return "N/D"

    return f"{formatar_numero(valor)} {unidade}".strip()


def formatar_data(valor):
    if not valor:
        return "Não disponível"

    try:
        data = datetime.fromisoformat(
            str(valor).replace("Z", "+00:00")
        )

        if data.tzinfo is None:
            data = data.replace(tzinfo=FUSO_HORARIO)

        data = data.astimezone(FUSO_HORARIO)

        return data.strftime("%d/%m/%Y às %H:%M:%S")

    except (ValueError, TypeError):
        return str(valor)


def formatar_status(status):
    return STATUS_LABELS.get(
        status,
        str(status or "Indisponível").capitalize()
    )


def formatar_tendencia(tendencia):
    if tendencia is None:
        return "N/D"

    return str(tendencia).replace("_", " ").capitalize()


def formatar_tempo_limite(dados):
    if not isinstance(dados, dict):
        return "N/D"

    horas = dados.get("horas")
    situacao = dados.get("situacao")

    if horas is not None:
        return f"{formatar_numero(horas)} h"

    if situacao:
        return str(situacao).replace("_", " ").capitalize()

    return "Não estimado"


def paragrafo(texto, estilos, estilo="TextoSorveSys"):
    return Paragraph(texto, estilos[estilo])


def paragrafo_seguro(texto, estilos, estilo="TextoSorveSys"):
    return paragrafo(texto_seguro(texto), estilos, estilo)


def status_colorido(status, estilos):
    cor = STATUS_CORES.get(status, CINZA)

    return paragrafo(
        f'<font color="{cor.hexval()}">'
        f'<b>{texto_seguro(formatar_status(status))}</b>'
        f'</font>',
        estilos,
        "TabelaSorveSys"
    )


# =========================================================
# CABEÇALHO E RODAPÉ
# =========================================================

def desenhar_cabecalho_rodape(canvas, doc):
    canvas.saveState()

    canvas.setFillColor(LARANJA)
    canvas.rect(
        0,
        ALTURA_PAGINA - 7,
        LARGURA_PAGINA,
        7,
        fill=1,
        stroke=0
    )

    if LOGO_PATH.exists():
        logo = ImageReader(str(LOGO_PATH))
        largura_original, altura_original = logo.getSize()

        escala = min(
            145 / largura_original,
            40 / altura_original
        )

        largura = largura_original * escala
        altura = altura_original * escala

        canvas.drawImage(
            logo,
            MARGEM,
            ALTURA_PAGINA - 53,
            width=largura,
            height=altura,
            mask="auto"
        )

    else:
        canvas.setFont("Helvetica-Bold", 18)
        canvas.setFillColor(LARANJA)

        canvas.drawString(
            MARGEM,
            ALTURA_PAGINA - 43,
            "SorveSys"
        )

    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(CINZA)

    canvas.drawRightString(
        LARGURA_PAGINA - MARGEM,
        ALTURA_PAGINA - 33,
        "RELATÓRIO TÉCNICO"
    )

    canvas.drawRightString(
        LARGURA_PAGINA - MARGEM,
        ALTURA_PAGINA - 45,
        "Monitoramento e análise preditiva"
    )

    canvas.setStrokeColor(BORDA)

    canvas.line(
        MARGEM,
        ALTURA_PAGINA - 65,
        LARGURA_PAGINA - MARGEM,
        ALTURA_PAGINA - 65
    )

    canvas.line(
        MARGEM,
        39,
        LARGURA_PAGINA - MARGEM,
        39
    )

    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(CINZA)

    canvas.drawString(
        MARGEM,
        25,
        "SorveSys | Monitoramento de infraestrutura"
    )

    canvas.drawRightString(
        LARGURA_PAGINA - MARGEM,
        25,
        f"Página {doc.page}"
    )

    canvas.restoreState()


# =========================================================
# COMPONENTES DO DOCUMENTO
# =========================================================

def criar_tabela(cabecalhos, linhas, larguras, estilos):
    dados = [[
        paragrafo_seguro(
            cabecalho,
            estilos,
            "CabecalhoTabelaSorveSys"
        )
        for cabecalho in cabecalhos
    ]]

    for linha in linhas:
        dados.append([
            valor if isinstance(valor, Paragraph)
            else paragrafo_seguro(
                valor,
                estilos,
                "TabelaSorveSys"
            )
            for valor in linha
        ])

    tabela = Table(
        dados,
        colWidths=larguras,
        repeatRows=1,
        hAlign="LEFT"
    )

    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ESCURO),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [BRANCO, CINZA_CLARO]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("LINEBELOW", (0, 0), (-1, 0), 2, LARANJA),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, BORDA)
    ]))

    return tabela


def criar_caixa(titulo, mensagem, estilos, nivel="moderado"):
    cor = STATUS_CORES.get(nivel, CINZA)

    conteudo = [
        paragrafo(
            f"<b>{texto_seguro(titulo)}</b>",
            estilos
        ),
        paragrafo_seguro(mensagem, estilos)
    ]

    tabela = Table(
        [[conteudo]],
        colWidths=[LARGURA_CONTEUDO],
        hAlign="LEFT"
    )

    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CINZA_CLARO),
        ("LINEBEFORE", (0, 0), (0, 0), 3, cor),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10)
    ]))

    return tabela


def criar_kpis(indicadores, estilos):
    celulas = []

    for valor, rotulo in indicadores:
        celulas.append([
            paragrafo_seguro(
                valor,
                estilos,
                "KpiValorSorveSys"
            ),
            paragrafo_seguro(
                rotulo,
                estilos,
                "KpiLabelSorveSys"
            )
        ])

    tabela = Table(
        [celulas],
        colWidths=[
            LARGURA_CONTEUDO / len(celulas)
        ] * len(celulas)
    )

    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CINZA_CLARO),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDA),
        ("INNERGRID", (0, 0), (-1, -1), 1, BRANCO),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10)
    ]))

    return tabela


def criar_imagem_grafico(analise, buffers, altura_maxima):
    buffer = gerar_grafico(analise)
    buffers.append(buffer)

    imagem_original = ImageReader(buffer)
    largura, altura = imagem_original.getSize()

    escala = min(
        LARGURA_CONTEUDO / largura,
        altura_maxima / altura
    )

    buffer.seek(0)

    return Image(
        buffer,
        width=largura * escala,
        height=altura * escala
    )


# =========================================================
# PÁGINA 1 — RESUMO EXECUTIVO
# =========================================================

def adicionar_resumo(story, dados, estilos):
    servidor = dados["servidor"]
    resumo = dados.get("resumo", {})
    analises = dados.get("analises", {})

    story.append(paragrafo(
        "Relatório de análise preditiva",
        estilos,
        "TituloSorveSys"
    ))

    story.append(paragrafo(
        "Resumo executivo da infraestrutura monitorada",
        estilos
    ))

    simulacao = dados.get("modo") == "simulacao"

    if simulacao:
        story.append(criar_caixa(
            "SIMULAÇÃO HISTÓRICA",
            "Relatório de demonstração baseado em registros "
            "históricos. Nesta massa de teste, os dados foram "
            "gerados artificialmente por um script SQL e não "
            "representam medições reais de hardware.",
            estilos
        ))
    else:
        story.append(criar_caixa(
            "MONITORAMENTO OPERACIONAL",
            "Análise baseada nos registros disponíveis na "
            "janela histórica consultada.",
            estilos,
            "normal"
        ))

    story.append(Spacer(1, 10))

    story.append(paragrafo(
        "Identificação do servidor",
        estilos,
        "SubtituloSorveSys"
    ))

    linhas_servidor = [
        ["Servidor", servidor.get("id")],
        ["Tipo", servidor.get("tipo")],
        ["Endereço IP", servidor.get("ip")],
        ["Praça de pedágio", servidor.get("nome_praca")],
        [
            "Data de referência",
            formatar_data(dados.get("dataReferencia"))
        ],
        [
            "Data de emissão",
            datetime.now(FUSO_HORARIO).strftime(
                "%d/%m/%Y às %H:%M:%S"
            )
        ],
        [
            "Janela histórica consultada",
            f'{dados.get("janelaHistoricaHoras", 24)} horas'
        ],
        [
            "Horizonte de previsão",
            f'{dados.get("horizonteHoras")} horas'
        ]
    ]

    story.append(criar_tabela(
        ["Informação", "Descrição"],
        linhas_servidor,
        [LARGURA_CONTEUDO * 0.40,
         LARGURA_CONTEUDO * 0.60],
        estilos
    ))

    story.append(Spacer(1, 10))

    total_coletas = sum(
        len(a.get("historico", []))
        for a in analises.values()
    )

    total_criticas = sum(
        a.get("indicadores", {}).get("coletasCriticas", 0)
        for a in analises.values()
        if a.get("disponivel")
    )

    story.append(criar_kpis([
        (total_coletas, "Registros históricos"),
        (
            resumo.get("metricasDisponiveis", 0),
            "Métricas disponíveis"
        ),
        (total_criticas, "Leituras críticas")
    ], estilos))

    story.append(paragrafo(
        "Visão consolidada das métricas",
        estilos,
        "SubtituloSorveSys"
    ))

    linhas_metricas = []

    for chave, analise in analises.items():
        metrica = analise.get("metrica", {})
        nome = metrica.get("nome", chave)
        unidade = metrica.get("unidade", "")

        if not analise.get("disponivel"):
            linhas_metricas.append([
                nome, "N/D", "N/D",
                status_colorido("indisponivel", estilos)
            ])
            continue

        indicadores = analise["indicadores"]
        diagnostico = analise.get("diagnostico", {})

        linhas_metricas.append([
            nome,
            formatar_valor(
                indicadores.get("valorAtual"), unidade
            ),
            formatar_valor(
                indicadores.get("valorPrevisto"), unidade
            ),
            status_colorido(
                diagnostico.get("nivel"), estilos
            )
        ])

    story.append(criar_tabela(
        ["Métrica", "Atual", "Previsto", "Diagnóstico"],
        linhas_metricas,
        [
            LARGURA_CONTEUDO * 0.40,
            LARGURA_CONTEUDO * 0.20,
            LARGURA_CONTEUDO * 0.20,
            LARGURA_CONTEUDO * 0.20
        ],
        estilos
    ))

    story.append(Spacer(1, 8))

    story.append(paragrafo(
        "<b>Nível geral:</b> " + texto_seguro(
            formatar_status(resumo.get("nivelGeral"))
        ),
        estilos
    ))

    story.append(paragrafo(
        "As leituras críticas representam ocorrências por "
        "métrica, não necessariamente incidentes distintos.",
        estilos,
        "PequenoSorveSys"
    ))


# =========================================================
# ANÁLISE INDIVIDUAL DE UMA MÉTRICA
# =========================================================

def adicionar_metrica(
    story,
    chave,
    analise,
    estilos,
    buffers,
    compacto=False
):
    metrica = analise.get("metrica", {})
    nome = metrica.get("nome", chave)
    unidade = metrica.get("unidade", "")
    unidade_variacao = (
        "p.p./h"
        if unidade == "%"
        else f"{unidade}/h"
    )

    story.append(paragrafo_seguro(
        nome,
        estilos,
        "SubtituloSorveSys"
    ))

    if not analise.get("disponivel"):
        story.append(criar_caixa(
            "Análise indisponível",
            analise.get(
                "mensagem",
                "Não existem dados suficientes para análise."
            ),
            estilos,
            "indisponivel"
        ))
        return

    indicadores = analise["indicadores"]
    modelo = analise["modelo"]
    qualidade = analise["qualidadeHistorico"]
    diagnostico = analise.get("diagnostico", {})

    story.append(criar_imagem_grafico(
        analise,
        buffers,
        altura_maxima=155 if compacto else 255
    ))

    story.append(Spacer(1, 5))

    angular = modelo.get("coeficienteAngular")
    linear = modelo.get("coeficienteLinear")
    derivada = modelo.get("derivada")
    r2 = modelo.get("r2")

    if angular is not None and linear is not None:
        sinal = "+" if linear >= 0 else "-"

        equacao = (
            f"f(t) = {formatar_numero(angular, 4)}t "
            f"{sinal} {formatar_numero(abs(linear), 4)}"
        )
    else:
        equacao = "N/D"

    story.append(paragrafo(
        f"<b>Regressão:</b> {texto_seguro(equacao)}"
        f" | <b>f'(t):</b> "
        f"{formatar_numero(derivada, 4)} {texto_seguro(unidade_variacao)}"
        f" | <b>R²:</b> {formatar_numero(r2, 4)}",
        estilos
    ))

    linhas = [
        [
            "Valor atual",
            formatar_valor(
                indicadores.get("valorAtual"), unidade
            ),
            "Valor previsto",
            formatar_valor(
                indicadores.get("valorPrevisto"), unidade
            )
        ],
        [
            "Média histórica",
            formatar_valor(
                indicadores.get("valorMedio"), unidade
            ),
            "Desvio padrão",
            formatar_valor(
                indicadores.get("desvioPadrao"), unidade
            )
        ],
        [
            "Valor mínimo",
            formatar_valor(
                indicadores.get("valorMinimo"), unidade
            ),
            "Valor máximo",
            formatar_valor(
                indicadores.get("valorMaximo"), unidade
            )
        ],
        [
            "Tendência",
            formatar_tendencia(
                indicadores.get("tendencia")
            ),
            "Leituras críticas",
            indicadores.get("coletasCriticas", 0)
        ],
        [
            "Estado atual",
            status_colorido(
                indicadores.get("statusAtual"), estilos
            ),
            "Estado previsto",
            status_colorido(
                indicadores.get("statusPrevisto"), estilos
            )
        ]
    ]

    if not compacto:
        linhas.extend([
            [
                "Limite normal",
                formatar_valor(
                    metrica.get("limiteNormal"), unidade
                ),
                "Limite crítico",
                formatar_valor(
                    metrica.get("limiteCritico"), unidade
                )
            ],
            [
                "Variação por hora",
                formatar_valor(
                    indicadores.get("variacaoPorHora"),
                    unidade_variacao
                ),
                "Tempo até limite",
                formatar_tempo_limite(
                    indicadores.get("tempoAteLimite")
                )
            ],
            [
                "Registros",
                qualidade.get("quantidade"),
                "Horários únicos",
                qualidade.get("timestampsUnicos")
            ],
            [
                "Histórico disponível",
                f'{formatar_numero(qualidade.get("duracaoMinutos"), 0)} min',
                "Cobertura temporal",
                f'{formatar_numero(qualidade.get("coberturaPercentual"))}%'
            ]
        ])

    story.append(criar_tabela(
        ["Indicador", "Resultado", "Indicador", "Resultado"],
        linhas,
        [
            LARGURA_CONTEUDO * 0.29,
            LARGURA_CONTEUDO * 0.21,
            LARGURA_CONTEUDO * 0.29,
            LARGURA_CONTEUDO * 0.21
        ],
        estilos
    ))

    story.append(Spacer(1, 5))

    if not compacto:
        story.append(paragrafo(
            "<b>Diagnóstico:</b> "
            + texto_seguro(diagnostico.get("mensagem")),
            estilos
        ))

        story.append(paragrafo(
            "<b>Recomendação:</b> "
            + texto_seguro(diagnostico.get("recomendacao")),
            estilos
        ))
    else:
        story.append(paragrafo(
            "<b>Diagnóstico:</b> "
            + texto_seguro(diagnostico.get("titulo")),
            estilos,
            "PequenoSorveSys"
        ))

    if r2 is None or r2 < 0.3:
        story.append(paragrafo(
            "Atenção: baixo ajuste da regressão linear. "
            "A previsão deve ser interpretada com cautela.",
            estilos,
            "PequenoSorveSys"
        ))

    if indicadores.get("extrapolacao"):
        story.append(paragrafo(
            "A previsão ultrapassou os limites físicos "
            "da métrica e foi ajustada pela API.",
            estilos,
            "PequenoSorveSys"
        ))


# =========================================================
# PÁGINAS DOS COMPONENTES
# =========================================================


def adicionar_componente(
    story,
    titulo,
    descricao,
    chaves,
    analises,
    estilos,
    buffers
):

    for chave in chaves:

        story.append(PageBreak())

        story.append(paragrafo_seguro(
            titulo,
            estilos,
            "TituloSorveSys"
        ))

        story.append(paragrafo_seguro(
            descricao,
            estilos,
            "PequenoSorveSys"
        ))

        analise = analises.get(chave)

        if analise is None:

            story.append(criar_caixa(
                chave,
                "Métrica não retornada pela API.",
                estilos,
                "indisponivel"
            ))

            continue

        adicionar_metrica(
            story,
            chave,
            analise,
            estilos,
            buffers,
            compacto=False
        )



# =========================================================
# DIAGNÓSTICO CONSOLIDADO
# =========================================================

def adicionar_diagnostico(story, dados, estilos):
    story.append(PageBreak())

    story.append(paragrafo(
        "Diagnóstico consolidado",
        estilos,
        "TituloSorveSys"
    ))

    resumo = dados.get("resumo", {})
    analises = dados.get("analises", {})

    nivel = resumo.get("nivelGeral", "indisponivel")

    story.append(criar_caixa(
        f"Nível geral: {formatar_status(nivel)}",
        "Classificação consolidada dos diagnósticos "
        "retornados pela API preditiva.",
        estilos,
        nivel
    ))

    story.append(paragrafo(
        "Qualidade das informações",
        estilos,
        "SubtituloSorveSys"
    ))

    linhas = [
        [
            "Métricas disponíveis",
            resumo.get("metricasDisponiveis", 0)
        ],
        [
            "Métricas indisponíveis",
            resumo.get("metricasIndisponiveis", 0)
        ],
        [
            "Métricas com baixo ajuste",
            resumo.get("metricasComBaixoAjuste", 0)
        ],
        [
            "Métricas com histórico incompleto",
            resumo.get("metricasComHistoricoIncompleto", 0)
        ],
        [
            "Métricas com ocorrências críticas",
            resumo.get("metricasComOcorrenciasCriticas", 0)
        ],
        [
            "Métricas com extrapolação física",
            resumo.get("metricasComExtrapolacao", 0)
        ]
    ]

    story.append(criar_tabela(
        ["Indicador de qualidade", "Quantidade"],
        linhas,
        [
            LARGURA_CONTEUDO * 0.75,
            LARGURA_CONTEUDO * 0.25
        ],
        estilos
    ))

    story.append(paragrafo(
        "Diagnósticos e recomendações técnicas",
        estilos,
        "SubtituloSorveSys"
    ))

    ordem_nivel = {
        "critico": 0,
        "moderado": 1,
        "normal": 2,
        "indisponivel": 3
    }

    analises_ordenadas = sorted(
        analises.items(),
        key=lambda item: ordem_nivel.get(
            item[1].get("diagnostico", {}).get(
                "nivel", "indisponivel"
            ),
            3
        )
    )

    for chave, analise in analises_ordenadas:
        nome = analise.get("metrica", {}).get(
            "nome", chave
        )

        if not analise.get("disponivel"):
            story.append(paragrafo(
                f"<b>{texto_seguro(nome)}:</b> "
                + texto_seguro(analise.get(
                    "mensagem", "Análise indisponível."
                )),
                estilos
            ))
            continue

        diagnostico = analise.get("diagnostico", {})
        indicadores = analise.get("indicadores", {})

        bloco = [
            paragrafo(
                f"<b>{texto_seguro(nome)} — "
                f"{texto_seguro(formatar_status(diagnostico.get('nivel')))}</b>",
                estilos
            ),
            paragrafo_seguro(
                diagnostico.get("mensagem"),
                estilos
            ),
            paragrafo(
                "<b>Ação recomendada:</b> "
                + texto_seguro(diagnostico.get("recomendacao")),
                estilos
            ),
            paragrafo(
                "<b>Tempo até limite:</b> "
                + texto_seguro(formatar_tempo_limite(
                    indicadores.get("tempoAteLimite")
                )),
                estilos,
                "PequenoSorveSys"
            )
        ]

        for aviso in diagnostico.get("avisos") or []:
            bloco.append(paragrafo(
                "<b>Aviso:</b> " + texto_seguro(aviso),
                estilos,
                "PequenoSorveSys"
            ))

        bloco.append(Spacer(1, 5))

        story.append(KeepTogether(bloco))

    story.append(paragrafo(
        "Limitações e interpretação do modelo",
        estilos,
        "SubtituloSorveSys"
    ))

    limitacoes = [
        "A regressão linear representa uma tendência "
        "matemática e não garante a ocorrência de eventos futuros.",

        "O coeficiente R² mede o ajuste aos dados históricos. "
        "Não representa uma probabilidade de acerto da previsão.",

        "O valor de R² inferior a 0,3 é utilizado pelo SorveSys "
        "como critério interno de baixo ajuste.",

        "A cobertura temporal corresponde à duração observada "
        "em relação à janela de 24 horas. Não mede a ausência "
        "de lacunas entre as coletas.",

        "As métricas de disco utilizado e disponível são "
        "complementares e não constituem evidências independentes.",

        "Os resultados devem apoiar a tomada de decisão do "
        "analista, sem substituir a investigação técnica.",

        "A tendência é determinada pelo coeficiente angular "
        "da regressão linear, e não pela diferença entre "
        "a última leitura observada e o valor previsto.",

        "Nas métricas percentuais, a derivada é expressa "
        "em pontos percentuais por hora (p.p./h).",

        "O instante t = 0 representa a data de referência "
        "da análise. Valores negativos representam o "
        "histórico e valores positivos representam a previsão.",
    ]

    horizonte = dados.get("horizonteHoras", 0)

    for analise in analises.values():
        if not analise.get("disponivel"):
            continue

        duracao = analise.get(
            "qualidadeHistorico", {}
        ).get("duracaoMinutos")

        if duracao is not None and horizonte * 60 > duracao:
            limitacoes.append(
                "O horizonte de previsão é superior à duração "
                "do histórico disponível em pelo menos uma "
                "métrica, aumentando a incerteza da extrapolação."
            )
            break

    if dados.get("modo") == "simulacao":
        limitacoes.append(
            "Os resultados desta demonstração utilizam dados "
            "sintéticos e não devem fundamentar decisões "
            "operacionais sobre servidores reais."
        )

    for limitacao in limitacoes:
        story.append(paragrafo(
            "• " + texto_seguro(limitacao),
            estilos,
            "PequenoSorveSys"
        ))


# =========================================================
# FUNÇÃO PRINCIPAL
# =========================================================

def gerar_relatorio(dados):
    if not isinstance(dados, dict):
        raise ValueError("Formato de dados inválido.")

    if not dados.get("disponivel"):
        raise ValueError(
            "Análise consolidada indisponível."
        )

    if not dados.get("servidor"):
        raise ValueError(
            "Identificação do servidor não encontrada."
        )

    if not dados.get("analises"):
        raise ValueError(
            "Nenhuma análise encontrada no relatório."
        )

    buffer_pdf = BytesIO()
    buffers_graficos = []

    estilos = criar_estilos()

    documento = SimpleDocTemplate(
        buffer_pdf,
        pagesize=A4,
        rightMargin=MARGEM,
        leftMargin=MARGEM,
        topMargin=80,
        bottomMargin=55,
        title="SorveSys - Relatório de Análise Preditiva",
        author="SorveSys",
        subject="Monitoramento preditivo de infraestrutura",
        creator="SorveSys - Microsserviço de Relatórios"
    )

    story = []
    analises = dados["analises"]

    try:
        adicionar_resumo(story, dados, estilos)

        adicionar_componente(
            story,
            "Processador",
            "Análise do consumo e da temperatura da CPU.",
            ["cpu", "temperatura"],
            analises,
            estilos,
            buffers_graficos
        )

        adicionar_componente(
            story,
            "Memória RAM",
            "Análise da utilização e tendência de consumo.",
            ["ram"],
            analises,
            estilos,
            buffers_graficos
        )

        adicionar_componente(
            story,
            "Armazenamento",
            "Análise da ocupação e capacidade disponível.",
            ["discoUso", "discoDisponivel"],
            analises,
            estilos,
            buffers_graficos
        )

        adicionar_componente(
            story,
            "Rede",
            "Análise da latência e tendência de comunicação.",
            ["latencia"],
            analises,
            estilos,
            buffers_graficos
        )

        adicionar_diagnostico(story, dados, estilos)

        documento.build(
            story,
            onFirstPage=desenhar_cabecalho_rodape,
            onLaterPages=desenhar_cabecalho_rodape
        )

        buffer_pdf.seek(0)

        return buffer_pdf

    except Exception:
        buffer_pdf.close()
        raise

    finally:
        for buffer in buffers_graficos:
            buffer.close()
