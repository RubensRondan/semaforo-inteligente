
"""
CONTROLADOR DO CENARIO D - DIA TIPICO
TCC: Semaforo Inteligente com Random Forest e SUMO

Integracao:
- SUMO + TraCI
- Random Forest existente
- Quatro direcoes de trafego
- Janela movel de observacao de 600 segundos
- Reavaliacao a cada ciclo completo do semaforo
- Registro das decisoes em CSV

O perfil horario e hipotetico e nao representa contagens reais.
"""

import csv
import math
from collections import deque
from datetime import datetime
from pathlib import Path

import joblib
import pandas as pd
import traci


# ============================================================
# 1. ARQUIVOS E CONFIGURACOES
# ============================================================

PASTA = Path(__file__).resolve().parent

ARQUIVO_REDE = PASTA / "mapa.net.xml"
ARQUIVO_ROTAS = PASTA / "rotas_D_dia_tipico.rou.xml"

# Modelo principal utilizado no projeto.
# O segundo nome e uma alternativa ja existente no projeto.
CANDIDATOS_MODELO = [
    PASTA / "modelo_ia_otimizador.joblib",
    PASTA / "modelo_validacao_moderado_norte_prioritario.joblib",
    PASTA / "modelo_semaforo.pkl",
]

ARQUIVO_SAIDA = PASTA / "resultados_controlador_cenario_d.csv"

ID_SEMAFORO = "centro"

SEMENTE = 42

TEMPOS_CANDIDATOS = [10, 20, 30, 42]

DURACAO_JANELA = 600.0

DURACAO_SIMULACAO = 5400

DURACAO_VERDE_INICIAL = 42.0

DURACAO_AMARELO = 3.0

FASE_VIA_A = 0
FASE_AMARELO_A = 1
FASE_VIA_B = 2
FASE_AMARELO_B = 3

ROTAS_DIRECIONAIS = {
    "norte_sul": "veiculos_norte_sul",
    "sul_norte": "veiculos_sul_norte",
    "leste_oeste": "veiculos_leste_oeste",
    "oeste_leste": "veiculos_oeste_leste",
}

CAMPOS_DIRECIONAIS = list(ROTAS_DIRECIONAIS.values())

VARIAVEIS_MODELO = CAMPOS_DIRECIONAIS + [
    "verde_norte_leste",
    "verde_sul_oeste",
]


# ============================================================
# 2. CARREGAMENTO DO MODELO
# ============================================================

def localizar_modelo():

    for caminho in CANDIDATOS_MODELO:

        if caminho.exists():
            return caminho

    raise FileNotFoundError(
        "Nenhum dos modelos candidatos foi encontrado. "
        "Verifique os arquivos .joblib do projeto."
    )


def carregar_modelo():

    caminho = localizar_modelo()

    pacote = joblib.load(caminho)

    # Aceita pacotes estruturados, como os utilizados
    # nos scripts de integracao anteriores.

    if not isinstance(pacote, dict):
        raise ValueError(
            "O arquivo selecionado nao contem um pacote "
            "compativel com a integracao do projeto."
        )

    if "modelo" not in pacote:
        raise ValueError("Chave 'modelo' ausente no pacote.")

    if "variaveis_entrada" not in pacote:
        raise ValueError(
            "Chave 'variaveis_entrada' ausente no pacote."
        )

    modelo = pacote["modelo"]
    variaveis = pacote["variaveis_entrada"]

    ausentes = [
        campo for campo in VARIAVEIS_MODELO
        if campo not in variaveis
    ]

    if ausentes:
        raise ValueError(
            f"Variaveis necessarias ausentes no modelo: {ausentes}"
        )

    if list(variaveis) != VARIAVEIS_MODELO:
        raise ValueError(
            "A ordem ou quantidade das variaveis do modelo "
            "nao corresponde ao esquema esperado. "
            f"Encontrado: {list(variaveis)}"
        )

    print("\nMODELO RANDOM FOREST CARREGADO")
    print("Arquivo:", caminho.name)
    print("Algoritmo:", pacote.get("algoritmo", "nao informado"))
    print(
        "Registros de treinamento:",
        pacote.get("registros_treinamento", "nao informado")
    )
    print("Variaveis:", variaveis)

    return modelo, variaveis, caminho, pacote


# ============================================================
# 3. DECISAO RANDOM FOREST
# ============================================================

def decidir_tempos(dados, modelo, variaveis_modelo):
    """
    Reaproveita a estrategia do controlador MQTT:
    avalia as 16 combinacoes de tempos verdes e escolhe
    aquela com menor espera media prevista.
    """

    candidatos = []

    for verde_a in TEMPOS_CANDIDATOS:

        for verde_b in TEMPOS_CANDIDATOS:

            entrada = {
                "veiculos_norte_sul": dados["veiculos_norte_sul"],
                "veiculos_sul_norte": dados["veiculos_sul_norte"],
                "veiculos_leste_oeste": dados["veiculos_leste_oeste"],
                "veiculos_oeste_leste": dados["veiculos_oeste_leste"],
                "verde_norte_leste": verde_a,
                "verde_sul_oeste": verde_b,
            }

            quadro = pd.DataFrame(
                [entrada],
                columns=variaveis_modelo
            )

            previsao = float(modelo.predict(quadro)[0])

            if not math.isfinite(previsao):
                raise ValueError(
                    "O modelo retornou uma previsao nao finita."
                )

            candidatos.append({
                "verde_norte_leste": verde_a,
                "verde_sul_oeste": verde_b,
                "espera_media_prevista_s": previsao,
            })

    candidatos.sort(
        key=lambda item: item["espera_media_prevista_s"]
    )

    return candidatos[0], candidatos


# ============================================================
# 4. REGISTRO DAS CHEGADAS POR DIRECAO
# ============================================================

def registrar_chegadas(tempo_atual, chegadas, historico):

    for veiculo in chegadas:

        rota = traci.vehicle.getRouteID(veiculo)

        if rota in ROTAS_DIRECIONAIS:

            historico.append({
                "tempo": tempo_atual,
                "rota": rota,
            })


def limpar_janela(tempo_atual, historico):

    limite = tempo_atual - DURACAO_JANELA

    while historico and historico[0]["tempo"] < limite:
        historico.popleft()


def contar_demanda(historico):

    dados = {
        campo: 0
        for campo in CAMPOS_DIRECIONAIS
    }

    for evento in historico:

        campo = ROTAS_DIRECIONAIS[evento["rota"]]

        dados[campo] += 1

    return dados


# ============================================================
# 5. REGISTRO CSV
# ============================================================

CAMPOS_CSV = [
    "timestamp",
    "cenario",
    "tempo_sumo_s",
    "hora_representada",
    "fase_decisao",
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
    "verde_norte_leste_s",
    "verde_sul_oeste_s",
    "espera_media_prevista_s",
    "combinacoes_avaliadas",
    "veiculos_inseridos_total",
    "modelo",
    "origem_dados",
]


def registrar_csv(registro):

    arquivo_novo = not ARQUIVO_SAIDA.exists()

    with ARQUIVO_SAIDA.open(
        "a",
        newline="",
        encoding="utf-8-sig"
    ) as arquivo:

        escritor = csv.DictWriter(
            arquivo,
            fieldnames=CAMPOS_CSV
        )

        if arquivo_novo:
            escritor.writeheader()

        escritor.writerow(registro)


# ============================================================
# 6. IDENTIFICAR HORA REPRESENTADA
# ============================================================

def obter_hora_representada(tempo):

    if tempo < 1800:
        hora_inicial = 6 + int(tempo // 600)

    elif tempo < 3600:
        hora_inicial = 11 + int((tempo - 1800) // 600)

    else:
        hora_inicial = 17 + int((tempo - 3600) // 600)

    return f"{hora_inicial:02d}h"


# ============================================================
# 7. EXECUCAO DO EXPERIMENTO
# ============================================================

def executar():

    for arquivo in (ARQUIVO_REDE, ARQUIVO_ROTAS):

        if not arquivo.exists():
            raise FileNotFoundError(
                f"Arquivo necessario nao encontrado: {arquivo}"
            )

    modelo, variaveis, caminho_modelo, pacote = carregar_modelo()

    comando = [
        "sumo",
        "-n", str(ARQUIVO_REDE),
        "-r", str(ARQUIVO_ROTAS),
        "--end", str(DURACAO_SIMULACAO),
        "--seed", str(SEMENTE),
        "--no-step-log", "true",
        "--duration-log.disable", "true",
    ]

    historico = deque()

    inseridos = set()

    ultima_fase = None

    verde_a_atual = DURACAO_VERDE_INICIAL
    verde_b_atual = DURACAO_VERDE_INICIAL

    decisoes = 0

    print("\n" + "=" * 65)
    print("CONTROLADOR RANDOM FOREST - CENARIO D")
    print("=" * 65)

    traci.start(comando)

    try:

        semaforos = traci.trafficlight.getIDList()

        if ID_SEMAFORO not in semaforos:
            raise RuntimeError(
                f"Semaforo '{ID_SEMAFORO}' nao encontrado. "
                f"Disponiveis: {semaforos}"
            )

        while traci.simulation.getTime() < DURACAO_SIMULACAO:

            tempo = traci.simulation.getTime()

            fase = traci.trafficlight.getPhase(ID_SEMAFORO)

            # Coleta veiculos que entraram no SUMO.

            chegadas = traci.simulation.getDepartedIDList()

            inseridos.update(chegadas)

            registrar_chegadas(
                tempo,
                chegadas,
                historico
            )

            limpar_janela(
                tempo,
                historico
            )

            # Detecta a entrada em uma nova fase.

            if fase != ultima_fase:

                # A decisao e realizada no inicio da fase 0,
                # depois da janela inicial de aquecimento.

                if fase == FASE_VIA_A and tempo >= DURACAO_JANELA:

                    dados = contar_demanda(historico)

                    melhor, candidatos = decidir_tempos(
                        dados,
                        modelo,
                        variaveis
                    )

                    verde_a_atual = melhor["verde_norte_leste"]
                    verde_b_atual = melhor["verde_sul_oeste"]

                    decisoes += 1

                    registro = {
                        "timestamp": datetime.now().isoformat(
                            timespec="seconds"
                        ),
                        "cenario": "D_dia_tipico",
                        "tempo_sumo_s": round(tempo, 2),
                        "hora_representada": obter_hora_representada(
                            tempo
                        ),
                        "fase_decisao": fase,
                        **dados,
                        "verde_norte_leste_s": verde_a_atual,
                        "verde_sul_oeste_s": verde_b_atual,
                        "espera_media_prevista_s": round(
                            melhor["espera_media_prevista_s"], 4
                        ),
                        "combinacoes_avaliadas": len(candidatos),
                        "veiculos_inseridos_total": len(inseridos),
                        "modelo": caminho_modelo.name,
                        "origem_dados": "SUMO_TRACI_janela_600s",
                    }

                    registrar_csv(registro)

                    print("\n" + "-" * 65)
                    print("NOVA DECISAO RANDOM FOREST")
                    print("Tempo SUMO:", round(tempo, 2), "s")
                    print("Horario representado:", obter_hora_representada(tempo))
                    print("Demanda direcional:", dados)
                    print("Combinacoes avaliadas:", len(candidatos))
                    print("Verde Via A:", verde_a_atual, "s")
                    print("Verde Via B:", verde_b_atual, "s")
                    print(
                        "Espera prevista:",
                        round(melhor["espera_media_prevista_s"], 3),
                        "s"
                    )
                    print("-" * 65)

                # Aplica o tempo verde escolhido na Via A.

                if fase == FASE_VIA_A:

                    traci.trafficlight.setPhaseDuration(
                        ID_SEMAFORO,
                        verde_a_atual
                    )

                # Preserva o amarelo da Via A.

                elif fase == FASE_AMARELO_A:

                    traci.trafficlight.setPhaseDuration(
                        ID_SEMAFORO,
                        DURACAO_AMARELO
                    )

                # Aplica o tempo verde escolhido na Via B.

                elif fase == FASE_VIA_B:

                    traci.trafficlight.setPhaseDuration(
                        ID_SEMAFORO,
                        verde_b_atual
                    )

                # Preserva o amarelo da Via B.

                elif fase == FASE_AMARELO_B:

                    traci.trafficlight.setPhaseDuration(
                        ID_SEMAFORO,
                        DURACAO_AMARELO
                    )

                ultima_fase = fase

            traci.simulationStep()

        print("\n" + "=" * 65)
        print("SIMULACAO CONCLUIDA")
        print("=" * 65)

        print("Tempo final:", traci.simulation.getTime(), "s")
        print("Veiculos inseridos:", len(inseridos))
        print("Decisoes Random Forest:", decisoes)
        print("Registros:", ARQUIVO_SAIDA.resolve())

    finally:

        traci.close()


# ============================================================
# 8. INICIALIZACAO
# ============================================================

if __name__ == "__main__":

    executar()
