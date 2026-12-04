
import traci
import csv
from itertools import product

TEMPOS = [10, 20, 30, 42]
SEMENTE = 42
RESULTADOS = []

def executar_experimento(verde_norte_leste, verde_sul_oeste):
    inseridos = set()
    chegaram = set()
    espera_total = {}

    traci.start([
        "sumo",
        "-c", "cenario.sumocfg",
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

            inseridos.update(traci.simulation.getDepartedIDList())
            chegaram.update(traci.simulation.getArrivedIDList())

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

            for veiculo in traci.vehicle.getIDList():
                espera_total.setdefault(veiculo, 0)

                if traci.vehicle.getSpeed(veiculo) < 0.1:
                    espera_total[veiculo] += 1

        total_espera = sum(espera_total.values())

        media = (
            total_espera / len(inseridos)
            if inseridos else 0
        )

        return {
            "verde_norte_leste": verde_norte_leste,
            "verde_sul_oeste": verde_sul_oeste,
            "veiculos": len(inseridos),
            "chegaram": len(chegaram),
            "espera_total": total_espera,
            "espera_media": round(media, 2)
        }

    finally:
        traci.close()


print("Iniciando experimentos...\n")

for norte_leste, sul_oeste in product(TEMPOS, repeat=2):
    resultado = executar_experimento(norte_leste, sul_oeste)
    RESULTADOS.append(resultado)

    print(
        f"Verdes: {norte_leste}/{sul_oeste}s | "
        f"Chegaram: {resultado['chegaram']} | "
        f"Espera media: {resultado['espera_media']}s"
    )

with open(
    "resultados_otimizacao.csv",
    "w",
    newline="",
    encoding="utf-8"
) as arquivo:
    campos = RESULTADOS[0].keys()
    escritor = csv.DictWriter(arquivo, fieldnames=campos)
    escritor.writeheader()
    escritor.writerows(RESULTADOS)

melhor = min(RESULTADOS, key=lambda x: x["espera_media"])

print("\n=== MELHOR COMBINACAO ENCONTRADA ===")
print("Verde Norte/Leste:", melhor["verde_norte_leste"], "segundos")
print("Verde Sul/Oeste:", melhor["verde_sul_oeste"], "segundos")
print("Espera media:", melhor["espera_media"], "segundos")
print("\nArquivo salvo: resultados_otimizacao.csv")
