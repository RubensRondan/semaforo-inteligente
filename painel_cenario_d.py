
# -*- coding: utf-8 -*-

"""
PAINEL MINIMO - CENARIO D
TCC: Semaforo Inteligente com Random Forest e SUMO

Apresenta as decisoes registradas pelo controlador Random Forest.
Os dados sao carregados do CSV gerado pelo experimento.

Esta versao e um painel de consulta dos registros,
nao um monitoramento em tempo real do SUMO.
"""

from pathlib import Path

import pandas as pd
import streamlit as st


# ============================================================
# 1. CONFIGURACOES
# ============================================================

PASTA_PROJETO = Path(__file__).resolve().parent

ARQUIVO_DECISOES = (
    PASTA_PROJETO / "decisoes_cenario_d_random_forest.csv"
)

COLUNAS_OBRIGATORIAS = [
    "semente",
    "tempo_sumo_s",
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
    "verde_norte_leste_s",
    "verde_sul_oeste_s",
    "espera_media_prevista_s",
    "combinacoes_avaliadas",
]

COLUNAS_NUMERICAS = [
    "semente",
    "tempo_sumo_s",
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
    "verde_norte_leste_s",
    "verde_sul_oeste_s",
    "espera_media_prevista_s",
    "combinacoes_avaliadas",
]


# ============================================================
# 2. CONFIGURACAO DA PAGINA
# ============================================================

st.set_page_config(
    page_title="Painel - Cenario D",
    page_icon="🚦",
    layout="wide"
)


# ============================================================
# 3. FUNCOES AUXILIARES
# ============================================================

def identificar_periodo(segundos):
    """
    Relaciona os intervalos simulados aos periodos
    hipoteticos definidos no Cenario D.

    Cada bloco de 1800 segundos representa um periodo
    de 3 horas no perfil diario hipotetico.
    """

    if segundos < 1800:
        return "06h–09h"

    elif segundos < 3600:
        return "11h–14h"

    return "17h–20h"


@st.cache_data
def carregar_dados(caminho, modificacao):

    dados = pd.read_csv(caminho)

    faltantes = [
        coluna
        for coluna in COLUNAS_OBRIGATORIAS
        if coluna not in dados.columns
    ]

    if faltantes:
        raise ValueError(
            "Colunas ausentes no CSV: "
            + ", ".join(faltantes)
        )

    # Conversao das colunas numericas.
    for coluna in COLUNAS_NUMERICAS:
        dados[coluna] = pd.to_numeric(
            dados[coluna],
            errors="coerce"
        )

    dados = dados.dropna(
        subset=["semente", "tempo_sumo_s"]
    )

    dados["tempo_min"] = (
        dados["tempo_sumo_s"] / 60
    )

    dados["periodo"] = dados[
        "tempo_sumo_s"
    ].apply(identificar_periodo)

    return dados.sort_values(
        ["semente", "tempo_sumo_s"]
    )


# ============================================================
# 4. CABECALHO
# ============================================================

st.title("🚦 Painel de Monitoramento — Cenário D")

st.markdown(
    """
    **Sistema de semáforo inteligente com Random Forest e SUMO**

    Visualização da demanda veicular e das configurações
    semafóricas selecionadas durante as simulações.
    """
)

st.warning(
    "O perfil horário é hipotético, definido pelos autores "
    "para demonstrar a adaptação; não corresponde a "
    "contagens reais."
)

st.caption(
    "Os dados apresentados são registros experimentais "
    "carregados do arquivo CSV do controlador."
)


# ============================================================
# 5. VERIFICACAO E CARREGAMENTO DO CSV
# ============================================================

if not ARQUIVO_DECISOES.exists():

    st.error(
        f"Arquivo não encontrado: {ARQUIVO_DECISOES.name}"
    )

    st.info(
        "Execute primeiro o experimento "
        "experimento_d_random_forest.py."
    )

    st.stop()


try:

    dados = carregar_dados(
        str(ARQUIVO_DECISOES),
        ARQUIVO_DECISOES.stat().st_mtime
    )

except Exception as erro:

    st.error(f"Erro ao carregar os dados: {erro}")
    st.stop()


if dados.empty:

    st.warning(
        "O arquivo CSV não possui decisões registradas."
    )

    st.stop()


# ============================================================
# 6. SELECAO DA SEMENTE
# ============================================================

st.subheader("Seleção da simulação")

sementes = sorted(
    dados["semente"].unique().tolist()
)

indice_padrao = (
    sementes.index(42) if 42 in sementes else 0
)

semente_selecionada = st.selectbox(
    "Selecione a semente da simulação:",
    sementes,
    index=indice_padrao
)

dados_filtrados = dados[
    dados["semente"] == semente_selecionada
].copy()

dados_filtrados = dados_filtrados.sort_values(
    "tempo_sumo_s"
)

if dados_filtrados.empty:

    st.warning(
        "Não existem decisões para essa semente."
    )

    st.stop()


# ============================================================
# 7. VERIFICACAO DE REGISTROS REPETIDOS
# ============================================================

quantidade_registros = len(dados_filtrados)

quantidade_tempos_unicos = (
    dados_filtrados["tempo_sumo_s"].nunique()
)

if quantidade_registros > quantidade_tempos_unicos:

    st.warning(
        "Foram encontrados registros com o mesmo instante "
        "de simulação para esta semente. Isso pode ocorrer "
        "quando mais de uma execução é acrescentada ao CSV. "
        "Como o arquivo não possui identificador de execução, "
        "os registros não serão separados automaticamente."
    )


if quantidade_registros > 100:

    st.info(
        "Esta semente possui mais de 100 registros. "
        "Confira se o CSV contém dados de execuções anteriores "
        "acrescentados à mesma semente."
    )


# ============================================================
# 8. INDICADORES PRINCIPAIS
# ============================================================

ultima_decisao = dados_filtrados.iloc[-1]

st.subheader("Indicadores da simulação")

col1, col2, col3, col4 = st.columns(4)

col1.metric(
    "Decisões registradas",
    quantidade_registros
)

col2.metric(
    "Último tempo simulado",
    f"{ultima_decisao['tempo_min']:.1f} min"
)

col3.metric(
    "Verde selecionado — Via A",
    f"{ultima_decisao['verde_norte_leste_s']:.0f} s"
)

col4.metric(
    "Verde selecionado — Via B",
    f"{ultima_decisao['verde_sul_oeste_s']:.0f} s"
)


# ============================================================
# 9. INFORMACOES DA SIMULACAO
# ============================================================

st.subheader("Informações da simulação")

col1, col2, col3 = st.columns(3)

col1.write(
    f"**Semente:** {int(semente_selecionada)}"
)

col2.write(
    f"**Primeira decisão:** "
    f"{dados_filtrados['tempo_sumo_s'].iloc[0]:.0f} s"
)

col3.write(
    f"**Última decisão:** "
    f"{dados_filtrados['tempo_sumo_s'].iloc[-1]:.0f} s"
)

st.divider()


# ============================================================
# 10. GRAFICO DE DEMANDA DIRECIONAL
# ============================================================

st.subheader("Demanda veicular por sentido")

st.caption(
    "Quantidade de veículos registrados na janela móvel "
    "anterior de 600 segundos."
)

colunas_demanda = [
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
]

demanda = dados_filtrados[
    ["tempo_min"] + colunas_demanda
].copy()

demanda = demanda.rename(
    columns={
        "veiculos_norte_sul": "Norte → Sul",
        "veiculos_sul_norte": "Sul → Norte",
        "veiculos_leste_oeste": "Leste → Oeste",
        "veiculos_oeste_leste": "Oeste → Leste",
    }
)

st.line_chart(
    demanda,
    x="tempo_min",
    y=[
        "Norte → Sul",
        "Sul → Norte",
        "Leste → Oeste",
        "Oeste → Leste",
    ],
    x_label="Tempo simulado (minutos)",
    y_label="Veículos na janela móvel de 600 segundos",
    height=380
)


# ============================================================
# 11. GRAFICO DOS TEMPOS VERDES
# ============================================================

st.subheader("Tempos de sinal verde selecionados")

st.caption(
    "Configurações escolhidas pelo Random Forest "
    "durante as reavaliações do controlador."
)

colunas_verdes = [
    "verde_norte_leste_s",
    "verde_sul_oeste_s",
]

tempos_verdes = dados_filtrados[
    ["tempo_min"] + colunas_verdes
].copy()

tempos_verdes = tempos_verdes.rename(
    columns={
        "verde_norte_leste_s": "Via A — Norte/Leste",
        "verde_sul_oeste_s": "Via B — Sul/Oeste",
    }
)

st.line_chart(
    tempos_verdes,
    x="tempo_min",
    y=[
        "Via A — Norte/Leste",
        "Via B — Sul/Oeste",
    ],
    x_label="Tempo simulado (minutos)",
    y_label="Duração do sinal verde (segundos)",
    height=350
)


# ============================================================
# 12. PERIODOS DO PERFIL HIPOTETICO
# ============================================================

st.subheader("Períodos do perfil de demanda")

periodos = pd.DataFrame(
    {
        "Período representado": [
            "06h–09h",
            "11h–14h",
            "17h–20h",
        ],
        "Intervalo simulado": [
            "0 a 30 minutos",
            "30 a 60 minutos",
            "60 a 90 minutos",
        ],
        "Característica": [
            "Pico de demanda na Via A",
            "Demanda intermediária",
            "Pico de demanda na Via B",
        ],
    }
)

st.dataframe(
    periodos,
    use_container_width=True,
    hide_index=True
)

st.caption(
    "Os períodos representam faixas horárias hipotéticas "
    "comprimidas no cenário de simulação."
)


# ============================================================
# 13. HISTORICO DAS DECISOES
# ============================================================

st.subheader("Histórico das decisões do Random Forest")

colunas_tabela = [
    "tempo_sumo_s",
    "tempo_min",
    "periodo",
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
    "verde_norte_leste_s",
    "verde_sul_oeste_s",
    "espera_media_prevista_s",
    "combinacoes_avaliadas",
]

tabela = dados_filtrados[
    colunas_tabela
].rename(
    columns={
        "tempo_sumo_s": "Tempo SUMO (s)",
        "tempo_min": "Tempo simulado (min)",
        "periodo": "Período",
        "veiculos_norte_sul": "Norte-Sul",
        "veiculos_sul_norte": "Sul-Norte",
        "veiculos_leste_oeste": "Leste-Oeste",
        "veiculos_oeste_leste": "Oeste-Leste",
        "verde_norte_leste_s": "Verde Via A (s)",
        "verde_sul_oeste_s": "Verde Via B (s)",
        "espera_media_prevista_s": "Espera prevista (s)",
        "combinacoes_avaliadas": "Combinações avaliadas",
    }
)

st.dataframe(
    tabela,
    use_container_width=True,
    hide_index=True
)


# ============================================================
# 14. RODAPE E ATUALIZACAO
# ============================================================

st.divider()

st.caption(
    "Fonte: Registros gerados pelo controlador Random Forest "
    "durante as simulações do cenário D."
)

st.caption(
    "Painel de consulta dos registros experimentais. "
    "Os dados são atualizados quando a página é recarregada."
)

if st.button("Atualizar dados do CSV"):

    st.cache_data.clear()
    st.rerun()
