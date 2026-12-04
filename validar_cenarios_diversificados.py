
import traci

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

SEMENTE = 42

aprovados = 0
total_cenarios = 0

for volume, quantidade_esperada in VOLUMES.items():

    for distribuicao in DISTRIBUICOES:

        nome = f"{volume}_{distribuicao}"
        config = f"cenarios_ia/cenario_{nome}.sumocfg"

        inseridos = set()
        chegaram = set()

        total_cenarios += 1

        print(f"\nTestando: {nome}")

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

            valido = (
                len(inseridos) == quantidade_esperada
                and len(chegaram) == quantidade_esperada
            )

            print("Esperados:", quantidade_esperada)
            print("Inseridos:", len(inseridos))
            print("Chegaram:", len(chegaram))
            print("Tempo final:", traci.simulation.getTime())

            if valido:
                print("RESULTADO: APROVADO")
                aprovados += 1
            else:
                print("RESULTADO: VERIFICAR")

        except Exception as erro:
            print("ERRO:", erro)

        finally:
            if traci.isLoaded():
                traci.close()

print("\n================================")
print("RESULTADO FINAL DA VALIDACAO")
print("================================")
print(f"Cenarios aprovados: {aprovados}/{total_cenarios}")
