
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from io import BytesIO
from threading import Lock


# Evita geração simultânea de gráficos pelo Matplotlib.
LOCK_GRAFICOS = Lock()


def gerar_grafico(dados):
    with LOCK_GRAFICOS:
        return construir_grafico(dados)


def construir_grafico(dados):

    if not dados.get("disponivel"):
        raise ValueError("Análise preditiva indisponível.")

    metrica = dados["metrica"]
    historico = dados["historico"]
    previsao = dados["previsao"]
    modelo = dados["modelo"]
    periodo = dados["periodo"]
    qualidade = dados["qualidadeHistorico"]

    if not historico or not previsao:
        raise ValueError(
            "Dados insuficientes para gerar o gráfico."
        )

    nome_metrica = metrica["nome"]
    unidade = metrica["unidade"]

    limite_normal = metrica["limiteNormal"]
    limite_critico = metrica["limiteCritico"]

    horizonte = periodo["horizonteHoras"]
    janela_historica = periodo["janelaHistoricaHoras"]

    coeficiente_angular = modelo["coeficienteAngular"]
    coeficiente_linear = modelo["coeficienteLinear"]

    simulacao = dados.get("modo") == "simulacao"

    x_historico = [
        ponto["tempoHoras"] for ponto in historico
    ]

    y_historico = [
        ponto["valor"] for ponto in historico
    ]

    x_previsao = [
        ponto["tempoHoras"] for ponto in previsao
    ]

    y_previsao = [
        ponto["valor"] for ponto in previsao
    ]

    x_regressao = np.linspace(
        min(x_historico),
        0,
        100
    )

    y_regressao = (
        coeficiente_angular * x_regressao
        + coeficiente_linear
    )

    fig, ax = plt.subplots(figsize=(12, 6.5))

    try:

        # =================================================
        # IDENTIDADE VISUAL
        # =================================================

        fig.patch.set_facecolor("#FFFFFF")
        ax.set_facecolor("#F8FAFC")

        # Área correspondente ao período de previsão.
        ax.axvspan(
            0,
            horizonte,
            color="#DBEAFE",
            alpha=0.65,
            zorder=0
        )

        # =================================================
        # HISTÓRICO
        # =================================================

        ax.scatter(
            x_historico,
            y_historico,
            color="#D97706",
            s=22,
            alpha=0.85,
            label=(
                "Histórico de simulação"
                if simulacao
                else "Histórico observado"
            ),
            zorder=4
        )

        # =================================================
        # REGRESSÃO LINEAR
        # =================================================

        ax.plot(
            x_regressao,
            y_regressao,
            color="#64748B",
            linestyle="--",
            linewidth=2,
            label="Regressão linear",
            zorder=3
        )

        # =================================================
        # PREVISÃO
        # =================================================

        ax.plot(
            x_previsao,
            y_previsao,
            color="#2563EB",
            linestyle="--",
            linewidth=2.5,
            marker="o",
            markersize=3,
            label="Previsão",
            zorder=5
        )

        # =================================================
        # LIMITES OPERACIONAIS
        # =================================================

        ax.axhline(
            y=limite_normal,
            color="#16A34A",
            linestyle=":",
            linewidth=1.8,
            label=(
                f"Limite normal "
                f"({limite_normal} {unidade})"
            )
        )

        ax.axhline(
            y=limite_critico,
            color="#DC2626",
            linestyle="--",
            linewidth=1.8,
            label=(
                f"Limite crítico "
                f"({limite_critico} {unidade})"
            )
        )

        # Separação entre histórico e previsão.
        ax.axvline(
            x=0,
            color="#334155",
            linestyle="--",
            linewidth=1.4
        )

        # =================================================
        # DIMENSIONAMENTO DOS EIXOS
        # =================================================

        inicio_historico = min(x_historico)

        margem = max(
            abs(inicio_historico) * 0.05,
            0.1
        )

        ax.set_xlim(
            max(
                -janela_historica,
                inicio_historico - margem
            ),
            horizonte + 0.1
        )

        ax.set_xlabel(
            "Horas em relação à data de referência",
            fontsize=12,
            color="#475569",
            labelpad=10
        )

        ax.set_ylabel(
            f"{nome_metrica} ({unidade})",
            fontsize=11,
            color="#475569",
            labelpad=10
        )

        # =================================================
        # IDENTIFICAÇÃO DOS PERÍODOS
        # =================================================

        ax.text(
            inicio_historico / 2,
            1.025,
            "HISTÓRICO",
            transform=ax.get_xaxis_transform(),
            ha="center",
            fontsize=10,
            fontweight="bold",
            color="#D97706"
        )

        ax.text(
            horizonte / 2,
            1.025,
            "PREVISÃO",
            transform=ax.get_xaxis_transform(),
            ha="center",
            fontsize=10,
            fontweight="bold",
            color="#2563EB"
        )

        # =================================================
        # TÍTULO
        # =================================================

        fig.suptitle(
            f"Análise preditiva — {nome_metrica}",
            fontsize=19,
            fontweight="bold",
            color="#1E293B",
            y=0.97
        )

        modo = (
            "SIMULAÇÃO HISTÓRICA"
            if simulacao
            else "MONITORAMENTO OPERACIONAL"
        )

        fig.text(
            0.5,
            0.91,
            modo,
            ha="center",
            fontsize=10,
            color="#64748B"
        )

        # =================================================
        # ESTILIZAÇÃO
        # =================================================

        ax.grid(
            True,
            color="#E2E8F0",
            linewidth=0.8,
            alpha=0.85
        )

        ax.set_axisbelow(True)

        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        ax.spines["left"].set_color("#CBD5E1")
        ax.spines["bottom"].set_color("#CBD5E1")

        ax.tick_params(
            axis="both",
            colors="#475569",
            labelsize=11
        )

        ax.legend(
            loc="upper center",
            bbox_to_anchor=(0.5, -0.20),
            ncol=3,
            frameon=False,
            fontsize=10
        )

        # =================================================
        # QUALIDADE DO HISTÓRICO
        # =================================================

        duracao = qualidade["duracaoMinutos"]
        cobertura = qualidade["coberturaPercentual"]

        fig.text(
            0.5,
            0.065,
            (
                f"Janela consultada: {janela_historica}h"
                f" | Histórico disponível: {duracao:.0f} min"
                f" | Cobertura temporal: {cobertura:.2f}%"
            ),
            ha="center",
            fontsize=10,
            color="#64748B"
        )

        r2 = modelo.get("r2")

        if r2 is None or r2 < 0.3:

            fig.text(
                0.5,
                0.025,
                (
                    "Atenção: baixo ajuste do modelo. "
                    "Interprete a previsão com cautela."
                ),
                ha="center",
                fontsize=10,
                color="#B45309"
            )

        fig.subplots_adjust(
            top=0.82,
            bottom=0.32,
            left=0.11,
            right=0.97
        )

        # =================================================
        # EXPORTAÇÃO EM MEMÓRIA
        # =================================================

        buffer = BytesIO()

        fig.savefig(
            buffer,
            format="png",
            dpi=220,
            bbox_inches="tight",
            facecolor=fig.get_facecolor()
        )

        buffer.seek(0)

        return buffer

    finally:
        plt.close(fig)
