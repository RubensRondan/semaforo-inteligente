# REPETIR FLUXOS ESTOCASTICOS - TCC
#
# Executa 5 repeticoes independentes de cada cenario (A, B e C),
# usando sementes aleatorias diferentes.
#
# Preserva coletar_fluxos.py, os resultados anteriores e os arquivos
# de rotas existentes. Salva cada repeticao em pasta exclusiva e
# registra cada experimento no banco SQLite existente.

import csv
import os
import sys
import statistics
import xml.etree.ElementTree as ET

from pathlib import Path
from collections import Counter
from datetime import datetime


# ============================================================
# LOCALIZAR SUMO
# ============================================================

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

sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))

import traci

from banco_dados import conectar, criar_banco


# ============================================================
# CONFIGURACOES
# ============================================================

PASTA_PROJETO = Path(__file__).resolve().parent
CONFIG = PASTA_PROJETO / "cenario.sumocfg"
PASTA_RESULTADOS = PASTA_PROJETO / "resultados_fluxos_repeticoes"

DURACAO_INSERCAO = 600
TEMPO_FINAL = 700

# Cinco sementes diferentes. A mesma lista e usada nos tres
# cenarios para facilitar a comparacao entre eles.
SEMENTES = [101, 202, 303, 404, 505]

CENARIOS = {
    "A_baixo": "rotas_A_baixo.rou.xml",
    "B_medio": "rotas_B_medio.rou.xml",
    "C_alto": "rotas_C_alto.rou.xml",
}

ROTAS = ["N_S", "S_N", "L_O", "O_L"]


# ============================================================
# REGRA DE REFERENCIA (mantida igual ao coletor original)
# ============================================================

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


# ============================================================
# IDENTIFICAR ROTA
# ============================================================

def identificar_rota(identificador):
    for rota in ROTAS:
        prefixo = f"f_{rota}."
        if identificador.startswith(prefixo):
            return rota
        if identificador == f"f_{rota}":
            return rota
    return None


# ============================================================
# VALIDAR ARQUIVOS
# ============================================================

def validar_arquivos():
    if not CONFIG.exists():
        raise FileNotFoundError(f"Configuracao nao encontrada: {CONFIG}")

    rede = PASTA_PROJETO / "mapa.net.xml"
    if not rede.exists():
        raise FileNotFoundError(f"Rede SUMO nao encontrada: {rede}")

    for nome, arquivo in CENARIOS.items():
        caminho = PASTA_PROJETO / arquivo
        if not caminho.exists():
            raise FileNotFoundError(
                f"Arquivo de rotas do cenario {nome} nao encontrado: {caminho}"
            )

        raiz = ET.parse(caminho).getroot()
        if len(raiz.findall("route")) != 4 or len(raiz.findall("flow")) != 4:
            raise ValueError(
                f"O arquivo {arquivo} precisa conter 4 rotas e 4 fluxos."
            )
        if raiz.find("vType") is None:
            raise ValueError(f"O arquivo {arquivo} nao possui vType.")

    print("Validacao dos arquivos concluida.")


# ============================================================
# SQLITE
# ============================================================

def criar_experimento(nome_cenario, arquivo_rotas, repeticao, semente):
    with conectar() as conexao:
        cursor = conexao.cursor()
        cursor.execute(
            """
            INSERT INTO experimento (
                data_inicio, tipo, cenario, controlador, semente, descricao
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now().isoformat(timespec="seconds"),
                "SIMULACAO_FLUXO_REPETICAO",
                nome_cenario,
                "Fluxo estocastico SUMO",
                semente,
                (
                    f"Repeticao {repeticao}; arquivo: {arquivo_rotas}; "
                    f"insercao: {DURACAO_INSERCAO}s; limite: {TEMPO_FINAL}s"
                ),
            ),
        )
        return cursor.lastrowid


def registrar_decisoes(experimento_id, registros):
    if not registros:
        return

    with conectar() as conexao:
        cursor = conexao.cursor()
        cursor.executemany(
            """
            INSERT INTO decisao (
                experimento_id, instante, veiculos, fila,
                velocidade_media, verde_previsto, via
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    experimento_id,
                    str(r["tempo_s"]),
                    r["veiculos"],
                    r["fila"],
                    r["velocidade_media_m_s"],
                    r["verde_previsto"],
                    r["via"],
                )
                for r in registros
            ],
        )


def registrar_resultado(experimento_id, registros, total_chegadas,
                        esperas, duracoes):
    filas = [r["fila"] for r in registros]
    fila_media = statistics.mean(filas) if filas else None
    espera_media = statistics.mean(esperas) if esperas else None
    tempo_viagem = statistics.mean(duracoes) if duracoes else None

    with conectar() as conexao:
        cursor = conexao.cursor()
        cursor.execute(
            """
            INSERT INTO resultado (
                experimento_id, espera_media, fila_media, vazao, tempo_viagem
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                experimento_id,
                espera_media,
                fila_media,
                total_chegadas,
                tempo_viagem,
            ),
        )


# ============================================================
# LER TRIPINFO
# ============================================================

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


# ============================================================
# EXECUTAR UMA REPETICAO
# ============================================================

def executar_repeticao(nome_cenario, arquivo_rotas, repeticao,
                       semente, pasta_execucao):
    caminho_rotas = PASTA_PROJETO / arquivo_rotas
    identificador = f"{nome_cenario}_rep{repeticao:02d}_seed{semente}"

    arquivo_csv = pasta_execucao / f"coleta_{identificador}.csv"
    arquivo_tripinfo = pasta_execucao / f"tripinfo_{identificador}.xml"

    print("\n" + "=" * 58)
    print(f"CENARIO: {nome_cenario} | REPETICAO: {repeticao} | SEMENTE: {semente}")
    print("=" * 58)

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
            "--seed", str(semente),
            "--tripinfo-output", str(arquivo_tripinfo),
            "--no-step-log", "true",
        ])

        experimento_id = criar_experimento(
            nome_cenario, arquivo_rotas, repeticao, semente
        )

        vias = [
            via for via in traci.edge.getIDList()
            if not via.startswith(":")
        ]
        if not vias:
            raise RuntimeError("Nenhuma via valida encontrada na simulacao.")

        with open(arquivo_csv, "w", newline="", encoding="utf-8") as arquivo:
            campos = [
                "tempo_s", "via", "veiculos", "fila",
                "velocidade_media_m_s", "verde_previsto",
            ]
            escritor = csv.DictWriter(arquivo, fieldnames=campos)
            escritor.writeheader()

            while traci.simulation.getTime() < TEMPO_FINAL:
                traci.simulationStep()
                tempo = traci.simulation.getTime()

                ids_inseridos = traci.simulation.getDepartedIDList()
                total_inseridos += len(ids_inseridos)
                for identificador_veiculo in ids_inseridos:
                    rota = identificar_rota(identificador_veiculo)
                    if rota:
                        inseridos_por_rota[rota] += 1

                ids_chegados = traci.simulation.getArrivedIDList()
                total_chegadas += len(ids_chegados)
                for identificador_veiculo in ids_chegados:
                    rota = identificar_rota(identificador_veiculo)
                    if rota:
                        concluidos_por_rota[rota] += 1

                for via in vias:
                    veiculos = traci.edge.getLastStepVehicleNumber(via)
                    fila = traci.edge.getLastStepHaltingNumber(via)
                    velocidade = traci.edge.getLastStepMeanSpeed(via)
                    verde = definir_tempo_verde(veiculos, fila, velocidade)

                    registro = {
                        "tempo_s": tempo,
                        "via": via,
                        "veiculos": veiculos,
                        "fila": fila,
                        "velocidade_media_m_s": round(velocidade, 3),
                        "verde_previsto": verde,
                    }
                    registros.append(registro)
                    escritor.writerow(registro)

        ids_ativos = traci.vehicle.getIDList()
        veiculos_ativos = len(ids_ativos)

        for identificador_veiculo in ids_ativos:
            rota = identificar_rota(identificador_veiculo)
            if rota:
                ativos_por_rota[rota] += 1

        veiculos_restantes = traci.simulation.getMinExpectedNumber()

    finally:
        if traci.isLoaded():
            traci.close()

    esperas, duracoes = ler_tripinfo(arquivo_tripinfo)

    if experimento_id is None:
        raise RuntimeError("A simulacao terminou sem criar registro de experimento.")

    registrar_decisoes(experimento_id, registros)
    registrar_resultado(
        experimento_id, registros, total_chegadas, esperas, duracoes
    )

    espera_media = statistics.mean(esperas) if esperas else None
    tempo_medio = statistics.mean(duracoes) if duracoes else None

    print(f"Inseridos: {total_inseridos} | Concluidos: {total_chegadas}")
    print(f"Ativos ao final: {veiculos_ativos} | Esperados pelo SUMO: {veiculos_restantes}")
    print("Inseridos por rota:", dict(inseridos_por_rota))
    print("Concluidos por rota:", dict(concluidos_por_rota))
    print(f"Espera media: {espera_media:.2f} s" if espera_media is not None
          else "Espera media: sem viagens concluidas")
    print(f"Tempo medio de viagem: {tempo_medio:.2f} s"
          if tempo_medio is not None else "Tempo medio: sem viagens concluidas")
    print(f"Registros coletados: {len(registros)}")
    print(f"Experimento SQLite: {experimento_id}")

    return {
        "cenario": nome_cenario,
        "repeticao": repeticao,
        "semente": semente,
        "experimento_id": experimento_id,
        "inseridos": total_inseridos,
        "concluidos": total_chegadas,
        "ativos": veiculos_ativos,
        "restantes": veiculos_restantes,
        "espera_media_s": espera_media,
        "tempo_medio_viagem_s": tempo_medio,
        "inseridos_N_S": inseridos_por_rota["N_S"],
        "inseridos_S_N": inseridos_por_rota["S_N"],
        "inseridos_L_O": inseridos_por_rota["L_O"],
        "inseridos_O_L": inseridos_por_rota["O_L"],
        "concluidos_N_S": concluidos_por_rota["N_S"],
        "concluidos_S_N": concluidos_por_rota["S_N"],
        "concluidos_L_O": concluidos_por_rota["L_O"],
        "concluidos_O_L": concluidos_por_rota["O_L"],
    }


# ============================================================
# ESTATISTICAS DAS CINCO REPETICOES
# ============================================================

def media_e_desvio(valores):
    validos = [float(v) for v in valores if v is not None]
    if not validos:
        return None, None
    media = statistics.mean(validos)
    desvio = statistics.stdev(validos) if len(validos) >= 2 else 0.0
    return media, desvio


def salvar_resultados(pasta_execucao, resultados):
    campos_detalhados = [
        "cenario", "repeticao", "semente", "experimento_id",
        "inseridos", "concluidos", "ativos", "restantes",
        "inseridos_N_S", "inseridos_S_N", "inseridos_L_O", "inseridos_O_L",
        "concluidos_N_S", "concluidos_S_N", "concluidos_L_O", "concluidos_O_L",
        "espera_media_s", "tempo_medio_viagem_s",
    ]

    arquivo_detalhado = pasta_execucao / "resultados_repeticoes.csv"
    with open(arquivo_detalhado, "w", newline="", encoding="utf-8-sig") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=campos_detalhados)
        escritor.writeheader()
        escritor.writerows(resultados)

    campos_resumo = [
        "cenario", "repeticoes",
        "media_veiculos_inseridos", "desvio_veiculos_inseridos",
        "media_veiculos_concluidos", "desvio_veiculos_concluidos",
        "media_espera_s", "desvio_espera_s",
        "media_tempo_viagem_s", "desvio_tempo_viagem_s",
        "media_ativos_ao_final",
    ]

    arquivo_resumo = pasta_execucao / "resumo_estatistico.csv"
    resumo = []

    for nome_cenario in CENARIOS:
        grupo = [r for r in resultados if r["cenario"] == nome_cenario]

        mi, di = media_e_desvio([r["inseridos"] for r in grupo])
        mc, dc = media_e_desvio([r["concluidos"] for r in grupo])
        me, de = media_e_desvio([r["espera_media_s"] for r in grupo])
        mt, dt = media_e_desvio([r["tempo_medio_viagem_s"] for r in grupo])
        ma, _ = media_e_desvio([r["ativos"] for r in grupo])

        resumo.append({
            "cenario": nome_cenario,
            "repeticoes": len(grupo),
            "media_veiculos_inseridos": mi,
            "desvio_veiculos_inseridos": di,
            "media_veiculos_concluidos": mc,
            "desvio_veiculos_concluidos": dc,
            "media_espera_s": me,
            "desvio_espera_s": de,
            "media_tempo_viagem_s": mt,
            "desvio_tempo_viagem_s": dt,
            "media_ativos_ao_final": ma,
        })

    with open(arquivo_resumo, "w", newline="", encoding="utf-8-sig") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=campos_resumo)
        escritor.writeheader()
        escritor.writerows(resumo)

    return arquivo_detalhado, arquivo_resumo, resumo


# ============================================================
# EXECUCAO PRINCIPAL
# ============================================================

def executar_todas_repeticoes():
    criar_banco()
    validar_arquivos()

    identificador_execucao = datetime.now().strftime("%Y%m%d_%H%M%S")
    pasta_execucao = PASTA_RESULTADOS / identificador_execucao
    pasta_execucao.mkdir(parents=True, exist_ok=False)

    total_execucoes = len(CENARIOS) * len(SEMENTES)

    print("\n" + "=" * 58)
    print("REPETICOES DE FLUXOS ESTOCASTICOS")
    print("=" * 58)
    print(f"Cenarios: {len(CENARIOS)}")
    print(f"Repeticoes por cenario: {len(SEMENTES)}")
    print(f"Total de simulacoes: {total_execucoes}")
    print(f"Sementes: {SEMENTES}")
    print(f"Insercao: {DURACAO_INSERCAO} segundos")
    print(f"Limite total: {TEMPO_FINAL} segundos")
    print(f"Resultados: {pasta_execucao}")
    print("\nOs arquivos e resultados anteriores nao serao sobrescritos.")

    resultados = []
    numero = 0

    for nome_cenario, arquivo_rotas in CENARIOS.items():
        for repeticao, semente in enumerate(SEMENTES, start=1):
            numero += 1
            print(f"\nSIMULACAO {numero}/{total_execucoes}")
            resultado = executar_repeticao(
                nome_cenario,
                arquivo_rotas,
                repeticao,
                semente,
                pasta_execucao,
            )
            resultados.append(resultado)

    arquivo_detalhado, arquivo_resumo, resumo = salvar_resultados(
        pasta_execucao, resultados
    )

    print("\n" + "=" * 58)
    print("REPETICOES CONCLUIDAS")
    print("=" * 58)
    print(f"Resultados individuais: {arquivo_detalhado}")
    print(f"Resumo estatistico: {arquivo_resumo}")
    print(f"Pasta: {pasta_execucao}")

    print("\nRESUMO DAS CINCO REPETICOES POR CENARIO")
    for r in resumo:
        print(f"\n{r['cenario']}:")
        if r["media_espera_s"] is not None:
            print(
                f"  Espera media: {r['media_espera_s']:.2f} "
                f"+/- {r['desvio_espera_s']:.2f} s"
            )
        if r["media_tempo_viagem_s"] is not None:
            print(
                f"  Tempo medio de viagem: {r['media_tempo_viagem_s']:.2f} "
                f"+/- {r['desvio_tempo_viagem_s']:.2f} s"
            )
        print(
            f"  Veiculos inseridos (media): "
            f"{r['media_veiculos_inseridos']:.2f}"
        )

    print("\nObservacao: taxas configuradas sao parametros experimentais,")
    print("nao contagens reais de campo.")
    print("O desvio-padrao e calculado entre as cinco execucoes.")


if __name__ == "__main__":
    executar_todas_repeticoes()
