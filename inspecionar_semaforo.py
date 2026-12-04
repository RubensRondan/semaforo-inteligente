
import traci

try:
    traci.start([
        "sumo",
        "-c", "cenario.sumocfg",
        "--no-step-log", "true"
    ])

    print("\n=== SEMAFOROS ===")
    print(traci.trafficlight.getIDList())

    semaforo = "centro"

    print("\n=== FASES DO SEMAFORO ===")

    logicas = traci.trafficlight.getCompleteRedYellowGreenDefinition(
        semaforo
    )

    for logica in logicas:
        print("Programa:", logica.programID)

        for numero, fase in enumerate(logica.phases):
            print(
                f"Fase {numero}: "
                f"duracao={fase.duration}s | "
                f"estado={fase.state}"
            )

    print("\n=== MOVIMENTOS CONTROLADOS ===")

    movimentos = traci.trafficlight.getControlledLinks(
        semaforo
    )

    for indice, grupo in enumerate(movimentos):
        print(f"\nLink {indice}:")
        for movimento in grupo:
            print("  ", movimento)

finally:
    if traci.isLoaded():
        traci.close()
