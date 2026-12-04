
import traci
import csv

# ==========================================
# CONFIGURACOES DO EXPERIMENTO
# ==========================================

CENARIO = "moderado_norte_prioritario"

QUANTIDADE_VEICULOS = 40
SEMENTE = 42

CONTROLES = {
    "Fixo_42_42": {
        "norte_leste": 42,
        "sul_oeste": 42
    },
    "IA": {
        "norte_leste": 20,
        "sul_oeste": 10
    }
}

CONFIGURACAO = (
    f"cenarios_ia/cenario_{CENARIO}.sumocfg"
)

ARQUIVO_SAIDA = (
    "comparacao_moderado_norte_prioritario.csv"
)


# ==========================================
# EXECUCAO DE UMA SIMULACAO
# ==========================================

def executar_simulacao(nome_controle, tempos):

    print("\n======================================")
    print(f"EXECUTANDO CONTROLE: {nome_controle}")
    print("======================================")

    print(f"Cenario: {CENARIO}")
    print(
        f"Verde Norte/Leste: "
        f"{tempos['norte_leste']} segundos"
    )
    print(
        f"Verde Sul/Oeste: "
        f"{tempos['sul_oeste']} segundos"
    )

    traci.start([
        "sumo",
        "-c", CONFIGURACAO,
        "--seed", str(SEMENTE),
        "--no-step-log", "true"
    ])

    try:

        semaforos = traci.trafficlight.getIDList()

        if not semaforos:
            raise RuntimeError(
                "Nenhum semaforo encontrado na simulacao."
            )

        if len(semaforos) != 1:
            raise RuntimeError(
                f"Esperado um semaforo, mas foram encontrados "
                f"{len(semaforos)}."
            )

        id_semaforo = semaforos[0]

        inseridos = set()
        chegaram = set()

        espera_total = 0.0

        ultimo_fase_aplicada = None

        # ==========================================
        # LOOP PRINCIPAL DA SIMULACAO
        # ==========================================

        while traci.simulation.getMinExpectedNumber() > 0:

            fase_atual = (
                traci.trafficlight.getPhase(id_semaforo)
            )

            # Aplica o tempo de verde ao entrar
            # em uma nova fase verde.

            if fase_atual != ultimo_fase_aplicada:

                if fase_atual == 0:

                    traci.trafficlight.setPhaseDuration(
                        id_semaforo,
                        tempos["norte_leste"]
                    )

                elif fase_atual == 2:

                    traci.trafficlight.setPhaseDuration(
                        id_semaforo,
                        tempos["sul_oeste"]
                    )

                ultimo_fase_aplicada = fase_atual

            traci.simulationStep()

            # ==========================================
            # REGISTRO DOS VEICULOS
            # ==========================================

            veiculos_inseridos = (
                traci.simulation.getDepartedIDList()
            )

            for veiculo in veiculos_inseridos:
                inseridos.add(veiculo)

            veiculos_chegaram = (
                traci.simulation.getArrivedIDList()
            )

            for veiculo in veiculos_chegaram:
                chegaram.add(veiculo)

            # ==========================================
            # CALCULO DO TEMPO DE ESPERA
            # ==========================================

            intervalo = traci.simulation.getDeltaT()

            for veiculo in traci.vehicle.getIDList():

                velocidade = traci.vehicle.getSpeed(
                    veiculo
                )

                if velocidade < 0.1:
                    espera_total += intervalo

        # ==========================================
        # RESULTADOS DA SIMULACAO
        # ==========================================

        tempo_final = traci.simulation.getTime()

        quantidade_inseridos = len(inseridos)
        quantidade_chegaram = len(chegaram)

        if quantidade_inseridos > 0:

            espera_media = (
                espera_total / quantidade_inseridos
            )

        else:
            espera_media = 0.0

        valido = (
            quantidade_inseridos == QUANTIDADE_VEICULOS
            and quantidade_chegaram == QUANTIDADE_VEICULOS
        )

        resultado = {
            "controle": nome_controle,
            "cenario": CENARIO,
            "veiculos_esperados": QUANTIDADE_VEICULOS,
            "veiculos_inseridos": quantidade_inseridos,
            "veiculos_chegaram": quantidade_chegaram,
            "verde_norte_leste": tempos["norte_leste"],
            "verde_sul_oeste": tempos["sul_oeste"],
            "espera_total": round(espera_total, 2),
            "espera_media": round(espera_media, 2),
            "tempo_final": round(tempo_final, 2),
            "valido": valido
        }

        print("\nRESULTADO DA SIMULACAO")
        print("--------------------------------------")

        print(
            f"Veiculos inseridos: "
            f"{quantidade_inseridos}/{QUANTIDADE_VEICULOS}"
        )

        print(
            f"Veiculos que chegaram: "
            f"{quantidade_chegaram}/{QUANTIDADE_VEICULOS}"
        )

        print(
            f"Espera total: {espera_total:.2f} segundos"
        )

        print(
            f"Espera media: {espera_media:.2f} segundos"
        )

        print(
            f"Tempo final: {tempo_final:.2f} segundos"
        )

        print(f"Simulacao valida: {valido}")

        return resultado

    finally:
        traci.close()


# ==========================================
# EXECUCAO DOS CONTROLES
# ==========================================

def main():

    resultados = []

    for nome_controle, tempos in CONTROLES.items():

        resultado = executar_simulacao(
            nome_controle,
            tempos
        )

        resultados.append(resultado)

    # ==========================================
    # SALVAMENTO DOS RESULTADOS
    # ==========================================

    colunas = [
        "controle",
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

    with open(
        ARQUIVO_SAIDA,
        "w",
        newline="",
        encoding="utf-8"
    ) as arquivo:

        escritor = csv.DictWriter(
            arquivo,
            fieldnames=colunas
        )

        escritor.writeheader()
        escritor.writerows(resultados)

    # ==========================================
    # COMPARACAO FINAL
    # ==========================================

    print("\n======================================")
    print("COMPARACAO FINAL")
    print("======================================")

    fixo = resultados[0]
    ia = resultados[1]

    if not fixo["valido"] or not ia["valido"]:

        print(
            "ATENCAO: Uma ou ambas as simulacoes "
            "foram invalidas."
        )

        print(
            "Nao sera calculada uma reducao percentual confiavel."
        )

    else:

        if fixo["espera_media"] > 0:

            reducao = (
                (
                    fixo["espera_media"]
                    - ia["espera_media"]
                )
                / fixo["espera_media"]
            ) * 100

            print(
                f"Espera media - Controle fixo: "
                f"{fixo['espera_media']:.2f} segundos"
            )

            print(
                f"Espera media - IA: "
                f"{ia['espera_media']:.2f} segundos"
            )

            print(
                f"\nReducao da espera media: "
                f"{reducao:.2f}%"
            )

            if reducao > 0:

                print(
                    "A IA apresentou reducao no "
                    "tempo medio de espera."
                )

            elif reducao < 0:

                print(
                    "A IA apresentou aumento no "
                    "tempo medio de espera."
                )

            else:

                print(
                    "Os dois controles apresentaram "
                    "a mesma espera media."
                )

        else:

            print(
                "Nao foi possivel calcular a reducao: "
                "espera fixa igual a zero."
            )

    print("\n======================================")
    print("EXPERIMENTO CONCLUIDO")
    print("======================================")

    print(
        f"Resultados salvos em: {ARQUIVO_SAIDA}"
    )


# ==========================================
# INICIO DO PROGRAMA
# ==========================================

if __name__ == "__main__":
    main()
