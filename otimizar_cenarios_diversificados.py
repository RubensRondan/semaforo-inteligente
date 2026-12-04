
import traci
import csv
from itertools import product

# ==========================================
# CONFIGURACOES
# ==========================================

VOLUMES = {
    "baixo": 20,
    "moderado": 40,
    "alto": 60,
    "intenso": 80
}

DISTRIBUICOES = [
    "equilibrado",
    "norte_leste",
    "sul_oeste",
    "norte_prioritario"
]

TEMPOS_VERDE = [10, 20, 30, 42]
SEMENTE = 42

ARQUIVO_RESULTADOS = "resultados_otimizacao_diversificada.csv"

RESULTADOS = []

# ==========================================
# EXECUTAR UM EXPERIMENTO
# ==========================================

def executar_experimento(
    nome_cenario,
    quantidade,
    verde_norte_leste,
    verde_sul_oeste
):

    config = f"cenarios_ia/cenario_{nome_cenario}.sumocfg"

    inseridos = set()
    chegaram = set()
    espera_total = {}

    traci.start([
        "sumo",
        "-c", config,
        "--seed", str(SEMENTE),
        "--no-step-log", "true"
    ])

    try:
        semaforo = traci.trafficlight.getIDList()[0]

        fase_anterior = traci.trafficlight.getPhase(semaforo)

        if fase_anterior == 0:
            traci.trafficlight.setPhaseDuration(
                semaforo, verde_norte_leste
            )

        elif fase_anterior == 2:
            traci.trafficlight.setPhaseDuration(
                semaforo, verde_sul_oeste
            )

        while traci.simulation.getMinExpectedNumber() > 0:

            traci.simulationStep()

            inseridos.update(
                traci.simulation.getDepartedIDList()
            )

            chegaram.update(
                traci.simulation.getArrivedIDList()
            )

            fase_atual = traci.trafficlight.getPhase(semaforo)

            if fase_atual != fase_anterior:

                if fase_atual == 0:
                    traci.trafficlight.setPhaseDuration(
                        semaforo, verde_norte_leste
                    )

                elif fase_atual == 2:
                    traci.trafficlight.setPhaseDuration(
                        semaforo, verde_sul_oeste
                    )

                fase_anterior = fase_atual

            intervalo = traci.simulation.getDeltaT()

            for veiculo in traci.vehicle.getIDList():

                espera_total.setdefault(veiculo, 0)

                if traci.vehicle.getSpeed(veiculo) < 0.1:
                    espera_total[veiculo] += intervalo

        total_espera = sum(espera_total.values())

        media = (
            total_espera / len(inseridos)
            if inseridos else 0
        )

        valido = (
            len(inseridos) == quantidade
            and len(chegaram) == quantidade
        )

        return {
            "cenario": nome_cenario,
            "veiculos_esperados": quantidade,
            "veiculos_inseridos": len(inseridos),
            "veiculos_chegaram": len(chegaram),
            "verde_norte_leste": verde_norte_leste,
            "verde_sul_oeste": verde_sul_oeste,
            "espera_total": round(total_espera, 2),
            "espera_media": round(media, 2),
            "tempo_final": traci.simulation.getTime(),
            "valido": valido
        }

    finally:
        if traci.isLoaded():
            traci.close()


# ==========================================
# EXECUTAR AS 256 SIMULACOES
# ==========================================

total_experimentos = (
    len(VOLUMES)
    * len(DISTRIBUICOES)
    * len(TEMPOS_VERDE) ** 2
)

contador = 0

print("OTIMIZACAO DOS CENARIOS DIVERSIFICADOS")
print("Total de experimentos:", total_experimentos)

with open(
    ARQUIVO_RESULTADOS,
    "w",
    newline="",
    encoding="utf-8"
) as arquivo:

    campos = [
        "cenario",
        "veiculos_esperados",
        "veiculos_inseridos",
        "veiculos_chegaram",
        "verde_norte_leste",
        "verde_sul_oeste",
        "espera_total",
        "espera_media",
        "tempo_final",
        "valido"
    ]

    escritor = csv.DictWriter(
        arquivo,
        fieldnames=campos
    )

    escritor.writeheader()

    for volume, quantidade in VOLUMES.items():

        for distribuicao in DISTRIBUICOES:

            nome = f"{volume}_{distribuicao}"

            print(f"\n=== CENARIO: {nome.upper()} ===")

            for norte_leste, sul_oeste in product(
                TEMPOS_VERDE,
                repeat=2
            ):

                contador += 1

                resultado = executar_experimento(
                    nome,
                    quantidade,
                    norte_leste,
                    sul_oeste
                )

                RESULTADOS.append(resultado)
                escritor.writerow(resultado)
                arquivo.flush()

                status = (
                    "VALIDO"
                    if resultado["valido"]
                    else "INVALIDO"
                )

                print(
                    f"[{contador}/{total_experimentos}] "
                    f"Verdes {norte_leste}/{sul_oeste}s | "
                    f"Chegaram: {resultado['veiculos_chegaram']}/"
                    f"{quantidade} | "
                    f"Espera media: {resultado['espera_media']}s | "
                    f"{status}"
                )

# ==========================================
# MELHOR COMBINACAO POR CENARIO
# ==========================================

print("\n======================================")
print("MELHORES COMBINACOES POR CENARIO")
print("======================================")

for volume, quantidade in VOLUMES.items():

    for distribuicao in DISTRIBUICOES:

        nome = f"{volume}_{distribuicao}"

        validos = [
            r for r in RESULTADOS
            if r["cenario"] == nome and r["valido"]
        ]

        if not validos:
            print(f"\n{nome}: nenhum experimento valido.")
            continue

        melhor = min(
            validos,
            key=lambda x: x["espera_media"]
        )

        print(f"\nCenario: {nome}")
        print(
            "Verde Norte/Leste:",
            melhor["verde_norte_leste"], "segundos"
        )
        print(
            "Verde Sul/Oeste:",
            melhor["verde_sul_oeste"], "segundos"
        )
        print(
            "Espera media:",
            melhor["espera_media"], "segundos"
        )

print("\n======================================")
print("OTIMIZACAO CONCLUIDA")
print("======================================")
print("Experimentos executados:", contador)
print("Arquivo:", ARQUIVO_RESULTADOS)
