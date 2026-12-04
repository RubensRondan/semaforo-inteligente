
import traci
import csv
from itertools import product

# ==========================================
# CONFIGURACOES
# ==========================================

CENARIOS = {
    "baixo": 20,
    "moderado": 40,
    "alto": 60,
    "intenso": 80
}

TEMPOS_VERDE = [10, 20, 30, 42]
SEMENTE = 42

ARQUIVO_RESULTADOS = "resultados_cenarios_ia.csv"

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
            "cenario": nome_cenario,
            "veiculos_esperados": quantidade,
            "veiculos_inseridos": len(inseridos),
            "veiculos_chegaram": len(chegaram),
            "verde_norte_leste": verde_norte_leste,
            "verde_sul_oeste": verde_sul_oeste,
            "espera_total": total_espera,
            "espera_media": round(media, 2),
            "tempo_final": traci.simulation.getTime()
        }

    finally:
        if traci.isLoaded():
            traci.close()


# ==========================================
# EXECUTAR TODAS AS COMBINACOES
# ==========================================

print("INICIANDO OTIMIZACAO DOS CENARIOS")
print("Total previsto: 64 experimentos\n")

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
        "tempo_final"
    ]

    escritor = csv.DictWriter(
        arquivo,
        fieldnames=campos
    )

    escritor.writeheader()

    for nome, quantidade in CENARIOS.items():

        print(f"\n=== CENARIO: {nome.upper()} ===")

        for norte_leste, sul_oeste in product(
            TEMPOS_VERDE,
            repeat=2
        ):

            resultado = executar_experimento(
                nome,
                quantidade,
                norte_leste,
                sul_oeste
            )

            RESULTADOS.append(resultado)
            escritor.writerow(resultado)
            arquivo.flush()

            print(
                f"Verdes {norte_leste}/{sul_oeste}s | "
                f"Chegaram: {resultado['veiculos_chegaram']}/"
                f"{quantidade} | "
                f"Espera media: {resultado['espera_media']}s"
            )

# ==========================================
# MELHOR RESULTADO POR CENARIO
# ==========================================

print("\n======================================")
print("MELHORES COMBINACOES POR CENARIO")
print("======================================")

for nome in CENARIOS:

    resultados_cenario = [
        r for r in RESULTADOS
        if r["cenario"] == nome
        and r["veiculos_inseridos"] == r["veiculos_esperados"]
        and r["veiculos_chegaram"] == r["veiculos_esperados"]
    ]

    if resultados_cenario:

        melhor = min(
            resultados_cenario,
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

    else:
        print(f"\nCenario {nome}: nenhum experimento valido.")

print("\nArquivo gerado:", ARQUIVO_RESULTADOS)
print("Otimizacao concluida.")
