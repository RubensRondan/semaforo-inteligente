
import traci

veiculos_inseridos = set()
veiculos_chegaram = set()
espera_total = {}

try:
    traci.start([
        "sumo",
        "-c", "cenario.sumocfg",
        "--no-step-log", "true"
    ])

    while traci.simulation.getMinExpectedNumber() > 0:
        traci.simulationStep()

        veiculos_inseridos.update(
            traci.simulation.getDepartedIDList()
        )

        veiculos_chegaram.update(
            traci.simulation.getArrivedIDList()
        )

        for veiculo in traci.vehicle.getIDList():
            espera_total.setdefault(veiculo, 0)

            if traci.vehicle.getSpeed(veiculo) < 0.1:
                espera_total[veiculo] += 1

    print("\n=== RESULTADO DA SIMULACAO ===")
    print("Tempo final:", traci.simulation.getTime())
    print("Veiculos inseridos:", len(veiculos_inseridos))
    print("Veiculos que chegaram:", len(veiculos_chegaram))
    print("Veiculos ainda na rede:", traci.vehicle.getIDCount())
    print("Espera total acumulada:", sum(espera_total.values()), "segundos")

    if veiculos_inseridos:
        print(
            "Espera media por veiculo:",
            round(sum(espera_total.values()) / len(veiculos_inseridos), 2),
            "segundos"
        )

finally:
    if traci.isLoaded():
        traci.close()
