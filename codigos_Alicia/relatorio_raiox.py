"""
SorveSys - Raio-X de Conectividade
Gera o relatorio consolidado em PDF (Python) e permite:
  - modo=local : salva o PDF em relatorios/ e retorna o caminho para download
  - modo=email : salva o PDF e envia por e-mail usando as variaveis SMTP do .env/.env.dev
"""

import argparse
import json
import os
import smtplib
import sys
import tempfile
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import mysql.connector
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None


SLA_META_PCT = 99.5
LIMITE_CRITICO_LATENCIA_MS = 20.0

COR_NAVY = colors.HexColor("#0B1324")
COR_NAVY_2 = colors.HexColor("#131C31")
COR_LARANJA = colors.HexColor("#F97316")
COR_LARANJA_CLARO = colors.HexColor("#FF9A1A")
COR_PRIMARIA = colors.HexColor("#0F172A")
COR_VERDE = colors.HexColor("#059669")
COR_VERDE_CLARO = colors.HexColor("#ECFDF5")
COR_AMBAR = colors.HexColor("#D97706")
COR_AMBAR_CLARO = colors.HexColor("#FFFBEB")
COR_VERMELHO = colors.HexColor("#DC2626")
COR_VERMELHO_CLARO = colors.HexColor("#FEF2F2")
COR_FUNDO_CARD = colors.HexColor("#F8FAFC")
COR_BORDA = colors.HexColor("#E5E9F0")
COR_TEXTO_SUAVE = colors.HexColor("#64748B")


def carregar_env_projeto() -> None:
    raiz = Path(__file__).resolve().parent.parent
    for nome in (".env", ".env.dev"):
        caminho = raiz / nome
        if not caminho.exists():
            continue
        if load_dotenv is not None:
            load_dotenv(caminho, override=False)
        else:
            for linha in caminho.read_text(encoding="utf-8", errors="ignore").splitlines():
                linha = linha.strip()
                if not linha or linha.startswith("#") or "=" not in linha:
                    continue
                chave, valor = linha.split("=", 1)
                chave = chave.strip()
                valor = valor.strip().strip('"').strip("'")
                if chave and chave not in os.environ:
                    os.environ[chave] = valor


def formatar_cnpj(cnpj: str) -> str:
    digitos = "".join(c for c in (cnpj or "") if c.isdigit())
    if len(digitos) != 14:
        return cnpj or "-"
    return f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}/{digitos[8:12]}-{digitos[12:]}"


def status_texto(status_num) -> str:
    if status_num is None:
        return "Sem dados"
    val = float(status_num)
    if val >= 3.0:
        return "Critico"
    if val >= 2.0:
        return "Alerta"
    return "Operacional"


def conectar_banco():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_DATABASE") or os.getenv("DB_NAME", "sorvesys_db"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD") or os.getenv("DB_PASS", "39836616"),
    )


def resolver_empresa_id(cursor, empresa_id, fk_config, usuario_id=None) -> int:
    if usuario_id:
        cursor.execute(
            """
            SELECT COALESCE(u.fk_empresa, con.fk_empresa) AS fk_empresa
            FROM usuario u
            LEFT JOIN concessionaria con ON con.id = u.fk_concessionaria
            WHERE u.id = %s
            LIMIT 1
            """,
            (int(usuario_id),),
        )
        row = cursor.fetchone()
        if row and row["fk_empresa"]:
            return int(row["fk_empresa"])
    if empresa_id:
        return int(empresa_id)
    if fk_config:
        cursor.execute(
            """
            SELECT c.fk_empresa
            FROM config cfg
            JOIN servidor s ON s.id = cfg.fk_servidor
            JOIN concessionaria c ON c.id = s.fk_concessionaria
            WHERE cfg.id = %s
            LIMIT 1
            """,
            (int(fk_config),),
        )
        row = cursor.fetchone()
        if row and row["fk_empresa"]:
            return int(row["fk_empresa"])
    cursor.execute("SELECT id FROM empresa ORDER BY id ASC LIMIT 1")
    row = cursor.fetchone()
    if not row:
        raise ValueError("Nenhuma empresa cadastrada no banco.")
    return int(row["id"])


def carregar_dados_banco(empresa_id, fk_config, horas: int, usuario_id=None) -> dict:
    conn = conectar_banco()
    fim = datetime.now()
    inicio = fim - timedelta(hours=horas)

    try:
        cursor = conn.cursor(dictionary=True)
        emp_id = resolver_empresa_id(cursor, empresa_id, fk_config, usuario_id)

        cursor.execute(
            "SELECT id, nome_fantasia, cnpj, razao_social FROM empresa WHERE id = %s",
            (emp_id,),
        )
        empresa = cursor.fetchone()
        if not empresa:
            raise ValueError(f"Empresa id={emp_id} nao encontrada.")

        cursor.execute(
            """
            SELECT
                s.id AS servidor_id,
                c.nome_praca,
                c.rodovia,
                c.km,
                s.tipo AS tipo_servidor,
                s.ip,
                ROUND(AVG(CASE WHEN rm.fk_metrica = 7 THEN rm.valor END) * 100, 2) AS disponibilidade_pct,
                ROUND(AVG(CASE WHEN rm.fk_metrica = 6 THEN rm.valor END), 2) AS latencia_media,
                ROUND(MAX(CASE WHEN rm.fk_metrica = 6 THEN rm.valor END), 2) AS latencia_max,
                ROUND(AVG(CASE WHEN rm.fk_metrica = 9 THEN rm.valor END), 2) AS perda_media,
                ROUND(MAX(CASE WHEN rm.fk_metrica = 9 THEN rm.valor END), 2) AS perda_max,
                (
                    SELECT rm2.valor
                    FROM registro_monitoramento rm2
                    JOIN config cfg2 ON cfg2.id = rm2.fk_config
                    WHERE cfg2.fk_servidor = s.id AND rm2.fk_metrica = 8
                    ORDER BY rm2.dt_hora DESC, rm2.id DESC
                    LIMIT 1
                ) AS status_atual
            FROM servidor s
            JOIN concessionaria c ON c.id = s.fk_concessionaria
            LEFT JOIN config cfg ON cfg.fk_servidor = s.id AND cfg.fk_componente = 4
            LEFT JOIN registro_monitoramento rm
                ON rm.fk_config = cfg.id AND rm.dt_hora BETWEEN %s AND %s
            WHERE c.fk_empresa = %s
            GROUP BY s.id, c.nome_praca, c.rodovia, c.km, s.tipo, s.ip
            ORDER BY c.nome_praca, s.tipo
            """,
            (inicio, fim, emp_id),
        )
        servidores = cursor.fetchall()

        cursor.execute(
            """
            SELECT
                rm.dt_hora,
                CONCAT(c.nome_praca, ' (', s.tipo, ')') AS serie,
                rm.valor AS latencia_ms
            FROM registro_monitoramento rm
            JOIN config cfg ON cfg.id = rm.fk_config
            JOIN servidor s ON s.id = cfg.fk_servidor
            JOIN concessionaria c ON c.id = s.fk_concessionaria
            WHERE c.fk_empresa = %s
              AND rm.fk_metrica = 6
              AND rm.valor IS NOT NULL
              AND rm.dt_hora BETWEEN %s AND %s
            ORDER BY rm.dt_hora ASC
            """,
            (emp_id, inicio, fim),
        )
        serie_latencia = cursor.fetchall()

        cursor.execute(
            """
            SELECT
                rm.dt_hora,
                c.nome_praca,
                s.tipo AS tipo_servidor,
                s.ip,
                a.categoria,
                a.descricao,
                (
                    SELECT ch.chave_jira
                    FROM chamado ch
                    WHERE ch.fk_servidor = s.id
                    ORDER BY ch.dt_abertura DESC
                    LIMIT 1
                ) AS chave_jira
            FROM alerta a
            JOIN registro_monitoramento rm ON rm.id = a.fk_registro
            JOIN config cfg ON cfg.id = rm.fk_config
            JOIN servidor s ON s.id = cfg.fk_servidor
            JOIN concessionaria c ON c.id = s.fk_concessionaria
            WHERE c.fk_empresa = %s
              AND rm.dt_hora BETWEEN %s AND %s
            ORDER BY rm.dt_hora DESC
            LIMIT 25
            """,
            (emp_id, inicio, fim),
        )
        alertas = cursor.fetchall()

        return {
            "empresa": empresa,
            "inicio": inicio,
            "fim": fim,
            "servidores": servidores,
            "serie_latencia": serie_latencia,
            "alertas": alertas,
        }
    finally:
        conn.close()


def gerar_grafico_latencia(serie_latencia: list, caminho_png: Path) -> bool:
    if not serie_latencia:
        return False

    por_serie = {}
    for row in serie_latencia:
        nome = row["serie"]
        por_serie.setdefault(nome, {"x": [], "y": []})
        por_serie[nome]["x"].append(row["dt_hora"])
        por_serie[nome]["y"].append(float(row["latencia_ms"]))

    paleta = ["#F97316", "#059669", "#0B1324", "#D97706", "#3B82F6"]

    fig, ax = plt.subplots(figsize=(8.2, 3.0), dpi=150)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#F8FAFC")

    for idx, (nome, pontos) in enumerate(por_serie.items()):
        cor = paleta[idx % len(paleta)]
        ax.plot(pontos["x"], pontos["y"], marker="o", markersize=3.2, linewidth=2.0, color=cor, label=nome)
        if idx == 0:
            ax.fill_between(pontos["x"], pontos["y"], color=cor, alpha=0.10)

    ax.axhline(
        LIMITE_CRITICO_LATENCIA_MS,
        color="#DC2626",
        linestyle="--",
        linewidth=1.5,
        label=f"Limite Critico ({LIMITE_CRITICO_LATENCIA_MS:.0f} ms)",
    )
    ax.set_title("Historico de Latencia (ms)", fontsize=11, fontweight="bold", color="#0F172A", pad=10)
    ax.set_ylabel("Latencia (ms)", fontsize=9, color="#475569")
    ax.tick_params(colors="#475569", labelsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#E5E9F0")
    ax.spines["bottom"].set_color("#E5E9F0")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax.grid(True, linestyle=":", alpha=0.6, color="#CBD5E1")
    ax.legend(loc="upper left", fontsize=7.5, frameon=True, facecolor="#FFFFFF", edgecolor="#E5E9F0")
    fig.tight_layout()
    fig.savefig(caminho_png)
    plt.close(fig)
    return True


def desenhar_rodape(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(COR_BORDA)
    canvas.setLineWidth(0.6)
    canvas.line(15 * mm, 12 * mm, A4[0] - 15 * mm, 12 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(COR_TEXTO_SUAVE)
    canvas.drawString(15 * mm, 8 * mm, "SorveSys NOC — Monitoramento de Sistemas Rodoviarios")
    canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, f"Pagina {doc.page}")
    canvas.restoreState()


def montar_pdf(dados: dict, destino_pdf: Path) -> dict:
    destino_pdf.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()

    estilo_header_titulo = ParagraphStyle(
        "SorveHeaderTitulo", parent=styles["Title"], fontSize=16, leading=19, textColor=colors.white, alignment=0
    )
    estilo_header_sub = ParagraphStyle(
        "SorveHeaderSub", parent=styles["Normal"], fontSize=9, leading=12, textColor=colors.HexColor("#CBD5E1")
    )
    estilo_meta = ParagraphStyle(
        "SorveMeta", parent=styles["Normal"], fontSize=9, leading=13, textColor=COR_PRIMARIA, spaceBefore=6, spaceAfter=10
    )
    estilo_secao = ParagraphStyle(
        "SorveSecao", parent=styles["Heading2"], fontSize=11.5, textColor=COR_NAVY, spaceBefore=10, spaceAfter=6
    )
    estilo_corpo = ParagraphStyle(
        "SorveCorpo", parent=styles["Normal"], fontSize=9.5, leading=13, textColor=COR_PRIMARIA
    )

    empresa = dados["empresa"]
    servidores = dados["servidores"]
    alertas = dados["alertas"]

    disps = [float(s["disponibilidade_pct"]) for s in servidores if s["disponibilidade_pct"] is not None]
    lats = [float(s["latencia_media"]) for s in servidores if s["latencia_media"] is not None]
    perdas = [float(s["perda_max"]) for s in servidores if s["perda_max"] is not None]

    disp_geral = sum(disps) / len(disps) if disps else 0.0
    lat_geral = sum(lats) / len(lats) if lats else 0.0
    perda_pico = max(perdas) if perdas else 0.0
    qtd_criticos = sum(1 for a in alertas if a["categoria"] == "Critico")
    sla_ok = disp_geral >= SLA_META_PCT

    doc = SimpleDocTemplate(
        str(destino_pdf),
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=18 * mm,
        title="Relatório de Rede — SorveSys",
        author="SorveSys NOC",
    )

    elementos = []

    # Cabecalho institucional SorveSys (Navy + Logo + Faixa Laranja)
    raiz = Path(__file__).resolve().parent.parent
    caminho_logo = raiz / "public" / "assets" / "LOGO_SORVESYS.png"
    celula_logo = (
        Image(str(caminho_logo), width=16 * mm, height=16 * mm, kind="proportional")
        if caminho_logo.exists()
        else Paragraph("<b>SorveSys</b>", estilo_header_titulo)
    )
    celula_texto_topo = [
        Paragraph("SorveSys <font color='#F97316'>NOC</font> — Raio-X de Conectividade", estilo_header_titulo),
        Paragraph("Relatorio Consolidado de Rede e Disponibilidade Rodoviaria", estilo_header_sub),
    ]
    banner = Table([[celula_logo, celula_texto_topo]], colWidths=[22 * mm, 158 * mm])
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), COR_NAVY),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("LINEBELOW", (0, 0), (-1, -1), 3, COR_LARANJA),
            ]
        )
    )
    elementos.append(banner)

    elementos.append(
        Paragraph(
            f"<b>Concessionaria / Empresa:</b> {empresa['nome_fantasia']} (CNPJ {formatar_cnpj(empresa['cnpj'])})<br/>"
            f"<b>Periodo Analisado:</b> {dados['inicio'].strftime('%d/%m/%Y %H:%M')} ate {dados['fim'].strftime('%d/%m/%Y %H:%M')} &nbsp;|&nbsp; "
            f"<b>Emitido em:</b> {datetime.now().strftime('%d/%m/%Y %H:%M')}",
            estilo_meta,
        )
    )

    # Cards de KPIs com a semantica de cores SorveSys
    sla_label = "DENTRO DA META" if sla_ok else "ABAIXO DA META"
    tabela_kpi = Table(
        [
            ["DISPONIBILIDADE (SLA)", "LATENCIA MEDIA", "PERDA MAXIMA", "ALERTAS CRITICOS"],
            [
                f"{disp_geral:.2f}%\n({sla_label})" if disps else "Sem leituras",
                f"{lat_geral:.2f} ms" if lats else "--",
                f"{perda_pico:.1f}%" if perdas else "--",
                str(qtd_criticos),
            ],
        ],
        colWidths=[48 * mm, 44 * mm, 44 * mm, 44 * mm],
    )
    tabela_kpi.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 1), COR_VERDE_CLARO if sla_ok else COR_VERMELHO_CLARO),
                ("BACKGROUND", (1, 0), (1, 1), COR_AMBAR_CLARO),
                ("BACKGROUND", (2, 0), (2, 1), COR_VERMELHO_CLARO if perda_pico >= 50 else COR_FUNDO_CARD),
                ("BACKGROUND", (3, 0), (3, 1), COR_VERMELHO_CLARO if qtd_criticos > 0 else COR_FUNDO_CARD),
                ("LINEABOVE", (0, 0), (0, 0), 2.5, COR_VERDE if sla_ok else COR_VERMELHO),
                ("LINEABOVE", (1, 0), (1, 0), 2.5, COR_AMBAR),
                ("LINEABOVE", (2, 0), (2, 0), 2.5, COR_VERMELHO if perda_pico >= 50 else COR_LARANJA),
                ("LINEABOVE", (3, 0), (3, 0), 2.5, COR_VERMELHO if qtd_criticos > 0 else COR_NAVY),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7.5),
                ("TEXTCOLOR", (0, 0), (-1, 0), COR_TEXTO_SUAVE),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 1), (-1, 1), 11),
                ("TEXTCOLOR", (0, 1), (0, 1), COR_VERDE if sla_ok else COR_VERMELHO),
                ("TEXTCOLOR", (1, 1), (1, 1), COR_AMBAR),
                ("TEXTCOLOR", (2, 1), (2, 1), COR_VERMELHO if perda_pico >= 50 else COR_PRIMARIA),
                ("TEXTCOLOR", (3, 1), (3, 1), COR_VERMELHO if qtd_criticos > 0 else COR_PRIMARIA),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOX", (0, 0), (-1, -1), 0.75, COR_BORDA),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, COR_BORDA),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elementos.append(tabela_kpi)
    elementos.append(Spacer(1, 8))

    elementos.append(Paragraph("<font color='#F97316'>|</font> Saude de Rede por Praca e Servidor", estilo_secao))
    linhas_srv = [["Praca / Rodovia", "Servidor", "IP", "Disp. (%)", "Lat. Med/Max", "Perda Max", "Status"]]
    estilos_status_srv = []
    for idx_row, s in enumerate(servidores, start=1):
        disp_str = f"{s['disponibilidade_pct']:.2f}%" if s["disponibilidade_pct"] is not None else "-"
        lat_str = (
            f"{s['latencia_media']:.1f} / {s['latencia_max']:.1f} ms"
            if s["latencia_media"] is not None
            else "-"
        )
        perda_str = f"{s['perda_max']:.1f}%" if s["perda_max"] is not None else "-"
        st_txt = status_texto(s["status_atual"])
        if st_txt == "Critico":
            estilos_status_srv.append(("TEXTCOLOR", (6, idx_row), (6, idx_row), COR_VERMELHO))
            estilos_status_srv.append(("BACKGROUND", (6, idx_row), (6, idx_row), COR_VERMELHO_CLARO))
        elif st_txt == "Alerta":
            estilos_status_srv.append(("TEXTCOLOR", (6, idx_row), (6, idx_row), COR_AMBAR))
            estilos_status_srv.append(("BACKGROUND", (6, idx_row), (6, idx_row), COR_AMBAR_CLARO))
        elif st_txt == "Operacional":
            estilos_status_srv.append(("TEXTCOLOR", (6, idx_row), (6, idx_row), COR_VERDE))
            estilos_status_srv.append(("BACKGROUND", (6, idx_row), (6, idx_row), COR_VERDE_CLARO))

        linhas_srv.append(
            [
                f"{s['nome_praca']} ({s['rodovia']})",
                str(s["tipo_servidor"]).capitalize(),
                s["ip"] or "-",
                disp_str,
                lat_str,
                perda_str,
                st_txt,
            ]
        )

    tabela_srv = Table(linhas_srv, colWidths=[44 * mm, 22 * mm, 26 * mm, 18 * mm, 30 * mm, 18 * mm, 22 * mm])
    tabela_srv.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), COR_NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, COR_FUNDO_CARD]),
                ("ALIGN", (3, 1), (-1, -1), "CENTER"),
                ("FONTNAME", (6, 1), (6, -1), "Helvetica-Bold"),
                ("BOX", (0, 0), (-1, -1), 0.75, COR_BORDA),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, COR_BORDA),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                *estilos_status_srv,
            ]
        )
    )
    elementos.append(tabela_srv)
    elementos.append(Spacer(1, 8))

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        caminho_png = Path(tmp.name)

    try:
        if gerar_grafico_latencia(dados["serie_latencia"], caminho_png):
            elementos.append(Paragraph("<font color='#F97316'>|</font> Historico de Latencia vs Limite Critico", estilo_secao))
            elementos.append(Image(str(caminho_png), width=180 * mm, height=66 * mm))
            elementos.append(Spacer(1, 6))

        elementos.append(Paragraph("<font color='#F97316'>|</font> Registro de Instabilidades e Chamados Jira", estilo_secao))
        if not alertas:
            elementos.append(Paragraph("Nenhuma instabilidade registrada no periodo.", estilo_corpo))
        else:
            linhas_alertas = [["Data/Hora", "Praca / Servidor", "Categoria", "Descricao", "Jira"]]
            estilos_cat_alertas = []
            for idx_a, a in enumerate(alertas, start=1):
                cat = str(a["categoria"] or "")
                if cat.lower() == "critico":
                    estilos_cat_alertas.append(("TEXTCOLOR", (2, idx_a), (2, idx_a), COR_VERMELHO))
                    estilos_cat_alertas.append(("BACKGROUND", (2, idx_a), (2, idx_a), COR_VERMELHO_CLARO))
                else:
                    estilos_cat_alertas.append(("TEXTCOLOR", (2, idx_a), (2, idx_a), COR_AMBAR))
                    estilos_cat_alertas.append(("BACKGROUND", (2, idx_a), (2, idx_a), COR_AMBAR_CLARO))

                linhas_alertas.append(
                    [
                        a["dt_hora"].strftime("%d/%m %H:%M"),
                        f"{a['nome_praca']}\n{a['tipo_servidor']} ({a['ip']})",
                        cat,
                        Paragraph(a["descricao"], ParagraphStyle("Desc", fontSize=7.5, leading=9.5, textColor=COR_PRIMARIA)),
                        a["chave_jira"] or "-",
                    ]
                )

            tabela_alertas = Table(
                linhas_alertas, colWidths=[24 * mm, 38 * mm, 20 * mm, 78 * mm, 20 * mm]
            )
            tabela_alertas.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), COR_NAVY),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 7.8),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("ALIGN", (2, 1), (2, -1), "CENTER"),
                        ("FONTNAME", (2, 1), (2, -1), "Helvetica-Bold"),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, COR_FUNDO_CARD]),
                        ("BOX", (0, 0), (-1, -1), 0.75, COR_BORDA),
                        ("INNERGRID", (0, 0), (-1, -1), 0.4, COR_BORDA),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        *estilos_cat_alertas,
                    ]
                )
            )
            elementos.append(tabela_alertas)

        doc.build(elementos, onFirstPage=desenhar_rodape, onLaterPages=desenhar_rodape)
    finally:
        if caminho_png.exists():
            caminho_png.unlink()

    return {
        "disp_geral": disp_geral,
        "lat_geral": lat_geral,
        "perda_pico": perda_pico,
        "qtd_criticos": qtd_criticos,
        "sla_ok": sla_ok,
    }


def enviar_para_email(caminho_pdf: Path, empresa_nome: str, resumo: dict, destinatario: str | None) -> str:
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_secure = os.getenv("SMTP_SECURE", "false").strip().lower() == "true" or smtp_port == 465
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    smtp_from = os.getenv("SMTP_FROM", "").strip() or smtp_user

    destino = (destinatario or os.getenv("EMAIL_DESTINATARIO", "") or smtp_user).strip()

    if not smtp_host or not smtp_user or not smtp_pass:
        raise RuntimeError(
            "SMTP nao configurado. Defina SMTP_HOST, SMTP_USER e SMTP_PASS no arquivo .env/.env.dev."
        )
    if not destino:
        raise RuntimeError("Informe o e-mail de destino para enviar o relatorio.")

    msg = EmailMessage()
    msg["Subject"] = f"[SorveSys] Raio-X de Conectividade - {empresa_nome}"
    msg["From"] = smtp_from
    msg["To"] = destino
    msg.set_content(
        f"Ola,\n\n"
        f"Segue em anexo o relatorio consolidado de conectividade (Raio-X de Rede) de {empresa_nome}.\n\n"
        f"Resumo do periodo:\n"
        f"- Disponibilidade (SLA): {resumo['disp_geral']:.2f}%\n"
        f"- Latencia Media: {resumo['lat_geral']:.2f} ms\n"
        f"- Perda Maxima: {resumo['perda_pico']:.1f}%\n"
        f"- Alertas Criticos: {resumo['qtd_criticos']}\n\n"
        f"Atenciosamente,\nSorveSys NOC"
    )

    with open(caminho_pdf, "rb") as f:
        msg.add_attachment(
            f.read(),
            maintype="application",
            subtype="pdf",
            filename=caminho_pdf.name,
        )

    if smtp_secure:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)

    return f"Relatório PDF enviado por e-mail para {destino}."


def main() -> None:
    carregar_env_projeto()

    parser = argparse.ArgumentParser(description="Gera relatorio PDF Raio-X de Conectividade.")
    parser.add_argument("--empresa-id", type=int, default=None)
    parser.add_argument("--usuario-id", type=int, default=None)
    parser.add_argument("--fk-config", type=int, default=None)
    parser.add_argument("--horas", type=int, default=24)
    parser.add_argument("--modo", choices=["local", "email"], default="local")
    parser.add_argument("--destinatario", type=str, default=None)
    args = parser.parse_args()

    dados = carregar_dados_banco(args.empresa_id, args.fk_config, args.horas, args.usuario_id)
    nome_limpo = "".join(c if c.isalnum() else "_" for c in dados["empresa"]["nome_fantasia"]).strip("_")
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    raiz = Path(__file__).resolve().parent.parent
    caminho_pdf = raiz / "relatorios" / f"raiox_conectividade_{nome_limpo}_{timestamp}.pdf"

    resumo = montar_pdf(dados, caminho_pdf)
    detalhe_envio = None

    if args.modo == "email":
        detalhe_envio = enviar_para_email(
            caminho_pdf,
            dados["empresa"]["nome_fantasia"],
            resumo,
            args.destinatario,
        )

    print(
        json.dumps(
            {
                "ok": True,
                "modo": args.modo,
                "arquivo": str(caminho_pdf),
                "nomeArquivo": caminho_pdf.name,
                "detalhe": detalhe_envio or "PDF gerado localmente.",
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"ok": False, "erro": str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
