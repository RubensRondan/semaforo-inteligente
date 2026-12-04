
import traci

CENARIOS = {
    "baixo": 20,
    "moderado": 40,
    "alto": 60,
    "intenso": 80
}

SEMENTE = 42

for nome, quantidade_esperada in CENARIOS.items():

    config = f"cenarios_ia/cenario_{nome}.sumocfg"

    inseridos = set()
    chegaram = set()

    print(f"\nTestando cenario: {nome}")

    try:
        traci.start([
            "sumo",
            "-c", config,
            "--seed", str(SEMENTE),
            "--no-step-log", "true"
        ])

        while traci.simulation.getMinExpectedNumber() > 0:
            traci.simulationStep()

            inseridos.update(
                traci.simulation.getDepartedIDList()
            )

            chegaram.update(
                traci.simulation.getArrivedIDList()
            )

        print("Veiculos esperados:", quantidade_esperada)
        print("Veiculos inseridos:", len(inseridos))
        print("Veiculos que chegaram:", len(chegaram))
        print("Tempo final:", traci.simulation.getTime())

        if (
            len(inseridos) == quantidade_esperada
            and len(chegaram) == quantidade_esperada
        ):
            print("Resultado: APROVADO")
        else:
            print("Resultado: VERIFICAR")

    except Exception as erro:
        print("ERRO:", erro)

    finally:
        if traci.isLoaded():
            traci.close()

print("\nValidacao dos cenarios concluida.")
