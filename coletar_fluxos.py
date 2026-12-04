
"""
COLETOR DE FLUXOS ESTOCASTICOS - TCC

Executa tres cenarios no SUMO utilizando TraCI.

Cenarios:
- A_baixo
- B_medio
- C_alto

Parametros:
- Insercao de veiculos: 600 segundos
- Tempo adicional para escoamento: ate 100 segundos
- Tempo maximo: 700 segundos

Preserva os dados anteriores e gera uma pasta exclusiva
para cada execucao.
"""

import csv
import os
import sys
import statistics
import xml.etree.ElementTree as ET

from pathlib import Path
from collections import Counter
from datetime import datetime


# ==========================================
# LOCALIZAR INSTALACAO DO SUMO
# ==========================================

if "SUMO_HOME" not in os.environ:

    candidatos = [
        r"C:\Program Files (x86)\Eclipse\Sumo",
        r"C:\Program Files\Eclipse\Sumo",
    ]

    for pasta in candidatos:

        if os.path.isdir(os.path.join(pasta, "tools")):
            os.environ["SUMO_HOME"] = pasta
            break

if "SUMO_HOME" not in os.environ:
    raise RuntimeError(
        "SUMO_HOME nao encontrado. Verifique a instalacao do SUMO."
    )

sys.path.append(
    os.path.join(os.environ["SUMO_HOME"], "tools")
)

import traci

from banco_dados import conectar, criar_banco


# ==========================================
# CONFIGURACOES
# ==========================================

PASTA_PROJETO = Path(__file__).resolve().parent

CONFIG = PASTA_PROJETO / "cenario.sumocfg"

PASTA_RESULTADOS = PASTA_PROJETO / "resultados_fluxos"

DURACAO_INSERCAO = 600
TEMPO_FINAL = 700

SEMENTE = 42

CENARIOS = {
    "A_baixo": "rotas_A_baixo.rou.xml",
    "B_medio": "rotas_B_medio.rou.xml",
    "C_alto": "rotas_C_alto.rou.xml",
}

ROTAS = ["N_S", "S_N", "L_O", "O_L"]

TAXAS = {
    "A_baixo": {
        "N_S": 150,
        "S_N": 150,
        "L_O": 150,
        "O_L": 150,
    },

    "B_medio": {
        "N_S": 400,
        "S_N": 400,
        "L_O": 200,
        "O_L": 200,
    },

    "C_alto": {
        "N_S": 700,
        "S_N": 700,
        "L_O": 250,
        "O_L": 250,
    },
}


# ==========================================
# REGRA DE REFERENCIA
# ==========================================

def definir_tempo_verde(veiculos, fila, velocidade):

    if fila >= 3:
        return 12.0

    elif fila >= 1:
        return 9.0

    elif veiculos >= 3 and velocidade < 5:
        return 8.0

    elif veiculos >= 3:
        return 7.0

    elif veiculos >= 1:
        return 6.0

    return 5.0


# ==========================================
# IDENTIFICAR ROTA DO VEICULO
# ==========================================

def identificar_rota(identificador):

    for rota in ROTAS:

        prefixo = f"f_{rota}."

        if identificador.startswith(prefixo):
            return rota

        if identificador == f"f_{rota}":
            return rota

    return None


# ==========================================
# VALIDAR ARQUIVOS
# ==========================================

def validar_arquivos():

    if not CONFIG.exists():
        raise FileNotFoundError(
            f"Configuracao nao encontrada: {CONFIG}"
        )

    rede = PASTA_PROJETO / "mapa.net.xml"

    if not rede.exists():
        raise FileNotFoundError(
            f"Rede SUMO nao encontrada: {rede}"
        )

    for nome, arquivo in CENARIOS.items():

        caminho = PASTA_PROJETO / arquivo

        if not caminho.exists():
            raise FileNotFoundError(
                f"Arquivo de rotas do cenario {nome} nao encontrado: "
                f"{caminho}"
            )

        raiz = ET.parse(caminho).getroot()

        rotas_xml = raiz.findall("route")
        fluxos_xml = raiz.findall("flow")

        if len(rotas_xml) != 4 or len(fluxos_xml) != 4:
            raise ValueError(
                f"O arquivo {arquivo} precisa conter "
                "4 rotas e 4 fluxos."
            )

        if raiz.find("vType") is None:
            raise ValueError(
                f"O arquivo {arquivo} nao possui o tipo de veiculo carro."
            )

    print("Validacao dos arquivos concluida.")


# ==========================================
# CRIAR EXPERIMENTO NO SQLITE
# ==========================================

def criar_experimento(nome_cenario, arquivo_rotas):

    with conectar() as conexao:

        cursor = conexao.cursor()

        cursor.execute("""
            INSERT INTO experimento (
                data_inicio,
                tipo,
                cenario,
                controlador,
                semente,
                descricao
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(timespec="seconds"),
            "SIMULACAO_FLUXO",
            nome_cenario,
            "Fluxo estocastico SUMO",
            SEMENTE,
            (
                f"Arquivo: {arquivo_rotas}; "
                f"insercao: {DURACAO_INSERCAO}s; "
                f"limite: {TEMPO_FINAL}s"
            )
        ))

        return cursor.lastrowid


# ==========================================
# REGISTRAR DECISOES NO SQLITE
# ==========================================

def registrar_decisoes(experimento_id, registros):

    with conectar() as conexao:

        cursor = conexao.cursor()

        cursor.executemany("""
            INSERT INTO decisao (
                experimento_id,
                instante,
                veiculos,
                fila,
                velocidade_media,
                verde_previsto,
                via
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, [
            (
                experimento_id,
                str(r["tempo_s"]),
                r["veiculos"],
                r["fila"],
                r["velocidade_media_m_s"],
                r["verde_previsto"],
                r["via"]
            )
            for r in registros
        ])


# ==========================================
# LER TRIPINFO
# ==========================================

def ler_tripinfo(arquivo):

    esperas = []
    duracoes = []

    if not arquivo.exists():
        return esperas, duracoes

    raiz = ET.parse(arquivo).getroot()

    for viagem in raiz.findall("tripinfo"):

        espera = viagem.get("waitingTime")
        duracao = viagem.get("duration")

        if espera is not None:
            esperas.append(float(espera))

        if duracao is not None:
            duracoes.append(float(duracao))

    return esperas, duracoes


# ==========================================
# REGISTRAR RESULTADO CONSOLIDADO
# ==========================================

def registrar_resultado(
    experimento_id,
    registros,
    total_chegadas,
    esperas,
    duracoes
):

    filas = [r["fila"] for r in registros]

    fila_media = (
        statistics.mean(filas)
        if filas else None
    )

    espera_media = (
        statistics.mean(esperas)
        if esperas else None
    )

    tempo_viagem = (
        statistics.mean(duracoes)
        if duracoes else None
    )

    with conectar() as conexao:

        cursor = conexao.cursor()

        cursor.execute("""
            INSERT INTO resultado (
                experimento_id,
                espera_media,
                fila_media,
                vazao,
                tempo_viagem
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            experimento_id,
            espera_media,
            fila_media,
            total_chegadas,
            tempo_viagem
        ))


# ==========================================
# EXECUTAR UM CENARIO
# ==========================================

def executar_cenario(
    nome_cenario,
    arquivo_rotas,
    pasta_execucao
):

    caminho_rotas = PASTA_PROJETO / arquivo_rotas

    arquivo_csv = (
        pasta_execucao /
        f"coleta_{nome_cenario}.csv"
    )

    arquivo_tripinfo = (
        pasta_execucao /
        f"tripinfo_{nome_cenario}.xml"
    )

    print("\n======================================")
    print("INICIANDO CENARIO:", nome_cenario)
    print("======================================")

    registros = []

    inseridos_por_rota = Counter()
    concluidos_por_rota = Counter()
    ativos_por_rota = Counter()

    total_inseridos = 0
    total_chegadas = 0

    veiculos_ativos = 0
    veiculos_restantes = 0

    experimento_id = None

    try:

        traci.start([
            "sumo",
            "-c", str(CONFIG),
            "--route-files", str(caminho_rotas),
            "--end", str(TEMPO_FINAL),
            "--seed", str(SEMENTE),
            "--tripinfo-output", str(arquivo_tripinfo),
            "--no-step-log", "true",
        ])

        experimento_id = criar_experimento(
            nome_cenario,
            arquivo_rotas
        )

        print("Experimento SQLite:", experimento_id)
        print("Tempo maximo:", TEMPO_FINAL, "segundos")

        vias = [
            via
            for via in traci.edge.getIDList()
            if not via.startswith(":")
        ]

        if not vias:
            raise RuntimeError(
                "Nenhuma via valida encontrada na simulacao."
            )

        with open(
            arquivo_csv,
            "w",
            newline="",
            encoding="utf-8"
        ) as arquivo:

            campos = [
                "tempo_s",
                "via",
                "veiculos",
                "fila",
                "velocidade_media_m_s",
                "verde_previsto",
            ]

            escritor = csv.DictWriter(
                arquivo,
                fieldnames=campos
            )

            escritor.writeheader()

            # Simular ate 700 segundos.
            while traci.simulation.getTime() < TEMPO_FINAL:

                traci.simulationStep()

                tempo = traci.simulation.getTime()

                # Veiculos que efetivamente entraram na rede.
                ids_inseridos = (
                    traci.simulation.getDepartedIDList()
                )

                total_inseridos += len(ids_inseridos)

                for identificador in ids_inseridos:

                    rota = identificar_rota(identificador)

                    if rota:
                        inseridos_por_rota[rota] += 1

                # Veiculos que chegaram ao destino.
                ids_chegados = (
                    traci.simulation.getArrivedIDList()
                )

                total_chegadas += len(ids_chegados)

                for identificador in ids_chegados:

                    rota = identificar_rota(identificador)

                    if rota:
                        concluidos_por_rota[rota] += 1

                # Coletar informacoes das vias.
                for via in vias:

                    veiculos = (
                        traci.edge.getLastStepVehicleNumber(via)
                    )

                    fila = (
                        traci.edge.getLastStepHaltingNumber(via)
                    )

                    velocidade = (
                        traci.edge.getLastStepMeanSpeed(via)
                    )

                    verde = definir_tempo_verde(
                        veiculos,
                        fila,
                        velocidade
                    )

                    registro = {
                        "tempo_s": tempo,
                        "via": via,
                        "veiculos": veiculos,
                        "fila": fila,
                        "velocidade_media_m_s": round(
                            velocidade, 3
                        ),
                        "verde_previsto": verde,
                    }

                    registros.append(registro)
                    escritor.writerow(registro)

        # Veiculos que ainda estao na rede ao final.
        ids_ativos = traci.vehicle.getIDList()

        veiculos_ativos = len(ids_ativos)

        for identificador in ids_ativos:

            rota = identificar_rota(identificador)

            if rota:
                ativos_por_rota[rota] += 1

        # Total de veiculos ainda esperados pelo SUMO.
        # Nao subtrair os veiculos ativos novamente.
        veiculos_restantes = (
            traci.simulation.getMinExpectedNumber()
        )

    finally:

        if traci.isLoaded():
            traci.close()

    # Ler os dados de viagens concluidas.
    esperas, duracoes = ler_tripinfo(arquivo_tripinfo)

    # Registrar dados no banco.
    registrar_decisoes(
        experimento_id,
        registros
    )

    registrar_resultado(
        experimento_id,
        registros,
        total_chegadas,
        esperas,
        duracoes
    )

    espera_media = (
        statistics.mean(esperas)
        if esperas else None
    )

    tempo_medio = (
        statistics.mean(duracoes)
        if duracoes else None
    )

    # Exibir resultados.
    print("\nRESULTADOS:", nome_cenario)

    print("Veiculos inseridos:", total_inseridos)
    print("Veiculos concluidos:", total_chegadas)
    print("Veiculos ativos ao final:", veiculos_ativos)

    print(
        "Veiculos ainda esperados pelo SUMO:",
        veiculos_restantes
    )

    print("\nVEICULOS INSERIDOS POR ROTA:")

    for rota in ROTAS:
        print(
            f"{rota}: {inseridos_por_rota[rota]}"
        )

    print("\nVEICULOS CONCLUIDOS POR ROTA:")

    for rota in ROTAS:
        print(
            f"{rota}: {concluidos_por_rota[rota]}"
        )

    print("\nVEICULOS ATIVOS POR ROTA:")

    for rota in ROTAS:
        print(
            f"{rota}: {ativos_por_rota[rota]}"
        )

    print("\nESPERA MEDIA:")

    if espera_media is not None:
        print(f"{espera_media:.2f} segundos")
    else:
        print("Sem viagens concluidas para calcular.")

    print("\nTEMPO MEDIO DE VIAGEM:")

    if tempo_medio is not None:
        print(f"{tempo_medio:.2f} segundos")
    else:
        print("Sem viagens concluidas para calcular.")

    print("\nRegistros coletados:", len(registros))
    print("CSV:", arquivo_csv)
    print("Tripinfo:", arquivo_tripinfo)
    print("Experimento SQLite:", experimento_id)

    return {
        "cenario": nome_cenario,
        "experimento_id": experimento_id,
        "inseridos": total_inseridos,
        "concluidos": total_chegadas,
        "ativos": veiculos_ativos,
        "restantes": veiculos_restantes,
        "espera_media": espera_media,
        "tempo_medio": tempo_medio,
        "inseridos_por_rota": inseridos_por_rota,
        "concluidos_por_rota": concluidos_por_rota,
    }


# ==========================================
# EXECUTAR OS TRES CENARIOS
# ==========================================

def executar_todos():

    criar_banco()
    validar_arquivos()

    # Cada execucao recebe uma pasta propria.
    identificador_execucao = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    pasta_execucao = (
        PASTA_RESULTADOS / identificador_execucao
    )

    pasta_execucao.mkdir(
        parents=True,
        exist_ok=False
    )

    resultados = []

    print("\n======================================")
    print("COLETA DE FLUXOS ESTOCASTICOS")
    print("======================================")

    print("Insercao:", DURACAO_INSERCAO, "segundos")
    print("Limite total:", TEMPO_FINAL, "segundos")
    print("Semente:", SEMENTE)
    print("Cenarios:", len(CENARIOS))
    print("Pasta de resultados:", pasta_execucao)

    for nome, arquivo_rotas in CENARIOS.items():

        resultado = executar_cenario(
            nome,
            arquivo_rotas,
            pasta_execucao
        )

        resultados.append(resultado)

    # Gerar resumo consolidado.
    arquivo_resumo = (
        pasta_execucao / "resumo_fluxos.csv"
    )

    campos = [
        "cenario",
        "experimento_id",
        "veiculos_inseridos",
        "veiculos_concluidos",
        "veiculos_ativos",
        "veiculos_restantes",
        "inseridos_N_S",
        "inseridos_S_N",
        "inseridos_L_O",
        "inseridos_O_L",
        "concluidos_N_S",
        "concluidos_S_N",
        "concluidos_L_O",
        "concluidos_O_L",
        "espera_media_s",
        "tempo_medio_viagem_s",
    ]

    with open(
        arquivo_resumo,
        "w",
        newline="",
        encoding="utf-8"
    ) as arquivo:

        escritor = csv.DictWriter(
            arquivo,
            fieldnames=campos
        )

        escritor.writeheader()

        for r in resultados:

            escritor.writerow({
                "cenario": r["cenario"],
                "experimento_id": r["experimento_id"],
                "veiculos_inseridos": r["inseridos"],
                "veiculos_concluidos": r["concluidos"],
                "veiculos_ativos": r["ativos"],
                "veiculos_restantes": r["restantes"],

                "inseridos_N_S": r["inseridos_por_rota"]["N_S"],
                "inseridos_S_N": r["inseridos_por_rota"]["S_N"],
                "inseridos_L_O": r["inseridos_por_rota"]["L_O"],
                "inseridos_O_L": r["inseridos_por_rota"]["O_L"],

                "concluidos_N_S": r["concluidos_por_rota"]["N_S"],
                "concluidos_S_N": r["concluidos_por_rota"]["S_N"],
                "concluidos_L_O": r["concluidos_por_rota"]["L_O"],
                "concluidos_O_L": r["concluidos_por_rota"]["O_L"],

                "espera_media_s": r["espera_media"],
                "tempo_medio_viagem_s": r["tempo_medio"],
            })

    print("\n======================================")
    print("TODOS OS CENARIOS FORAM EXECUTADOS")
    print("======================================")

    print("Resumo:", arquivo_resumo)
    print("Pasta:", pasta_execucao)

    print("\nIMPORTANTE:")
    print("Os resultados representam simulacoes experimentais.")
    print("As taxas configuradas nao sao contagens reais de campo.")


# ==========================================
# INICIO DO PROGRAMA
# ==========================================

if __name__ == "__main__":

    executar_todos()
