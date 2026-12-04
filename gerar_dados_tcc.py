
import csv
import os
import sys
import statistics
from datetime import datetime

# Localiza a instalação do SUMO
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
        "SUMO_HOME não encontrado. Verifique a instalação do SUMO."
    )

sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci

from banco_dados import conectar, criar_banco

CONFIG = "cenario.sumocfg"
ARQUIVO_SAIDA = "dados_tcc_sumo.csv"
DURACAO = 100


def definir_tempo_verde(veiculos, fila, velocidade):
    """
    Aplica a regra de referência utilizada na geração
    dos rótulos do conjunto de treinamento.
    """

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
    else:
        return 5.0


def criar_experimento():
    with conectar() as conexao:
        cursor = conexao.cursor()

        cursor.execute("""
            INSERT INTO experimento
            (data_inicio, tipo, cenario, controlador, semente, descricao)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(timespec="seconds"),
            "SIMULACAO",
            CONFIG,
            "Regra de referência do treinamento",
            None,
            "Execução SUMO com coleta automática via TraCI"
        ))

        return cursor.lastrowid


def registrar_decisoes(experimento_id, registros):
    with conectar() as conexao:
        cursor = conexao.cursor()

        # Garante a coluna via também em bancos já existentes.
        cursor.execute("PRAGMA table_info(decisao)")
        colunas = [coluna[1] for coluna in cursor.fetchall()]

        if "via" not in colunas:
            cursor.execute("""
                ALTER TABLE decisao ADD COLUMN via TEXT
            """)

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
                str(registro["tempo_s"]),
                registro["veiculos"],
                registro["fila"],
                registro["velocidade_media_m_s"],
                registro["verde_previsto"],
                registro["via"]
            )
            for registro in registros
        ])


def registrar_resultado(experimento_id, registros, vazao):
    filas = [r["fila"] for r in registros]

    fila_media = (
        statistics.mean(filas) if filas else None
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
            None,
            fila_media,
            vazao,
            None
        ))


def executar_simulacao():

    criar_banco()

    registros = []
    total_chegadas = 0
    experimento_id = None

    try:
        traci.start([
            "sumo",
            "-c", CONFIG,
            "--end", str(DURACAO),
            "--no-step-log", "true",
        ])

        experimento_id = criar_experimento()

        print("\nExperimento SUMO criado.")
        print("ID do experimento:", experimento_id)

        vias = [
            via for via in traci.edge.getIDList()
            if not via.startswith(":")
        ]

        print("\nVias identificadas na simulação:")

        for via in vias:
            print("-", via)

        if not vias:
            raise RuntimeError(
                "Nenhuma via válida foi encontrada."
            )

        with open(
            ARQUIVO_SAIDA,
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
            ]

            escritor = csv.DictWriter(
                arquivo,
                fieldnames=campos
            )

            escritor.writeheader()

            while traci.simulation.getMinExpectedNumber() > 0:

                traci.simulationStep()

                tempo = traci.simulation.getTime()

                total_chegadas += (
                    traci.simulation.getArrivedNumber()
                )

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

                    escritor.writerow({
                        "tempo_s": tempo,
                        "via": via,
                        "veiculos": veiculos,
                        "fila": fila,
                        "velocidade_media_m_s": round(
                            velocidade, 3
                        ),
                    })

        registrar_decisoes(experimento_id, registros)

        registrar_resultado(
            experimento_id,
            registros,
            total_chegadas
        )

        print("\nSIMULAÇÃO CONCLUÍDA")
        print("Experimento:", experimento_id)
        print("Registros coletados:", len(registros))
        print("Veículos que chegaram:", total_chegadas)
        print("CSV gerado:", ARQUIVO_SAIDA)
        print("Dados registrados no SQLite.")

    finally:
        if traci.isLoaded():
            traci.close()


if __name__ == "__main__":
    executar_simulacao()
