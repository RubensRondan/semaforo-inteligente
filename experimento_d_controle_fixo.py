# -*- coding: utf-8 -*-
"""
Experimento do cenário D com controle fixo 42s/42s.
Utiliza a mesma rede, rotas, duração, sementes e instrumentação do Random Forest.
"""

import argparse

import csv
from datetime import datetime
from pathlib import Path

import traci

PASTA = Path(__file__).resolve().parent
ARQUIVO_REDE = PASTA / "mapa.net.xml"
ARQUIVO_ROTAS = PASTA / "rotas_D_dia_tipico.rou.xml"

DURACAO_SIMULACAO = 5400
DURACAO_AMARELO = 3.0
ID_SEMAFORO = "centro"

FASE_VIA_A = 0
FASE_AMARELO_A = 1
FASE_VIA_B = 2
FASE_AMARELO_B = 3

def iniciar_simulacao(semente):
    for arquivo in (ARQUIVO_REDE, ARQUIVO_ROTAS):
        if not arquivo.exists():
            raise FileNotFoundError(f"Arquivo necessário não encontrado: {arquivo}")

    comando = [
        "sumo",
        "-n", str(ARQUIVO_REDE),
        "-r", str(ARQUIVO_ROTAS),
        "--end", str(DURACAO_SIMULACAO),
        "--seed", str(semente),
        "--no-step-log", "true",
        "--duration-log.disable", "true",
    ]
    traci.start(comando)

def criar_coletor_metricas():
    return {
        "inseridos": {},
        "chegaram": set(),
        "espera_total_s": 0.0,
        "soma_fila": 0,
        "amostras_fila": 0,
        "tempos_viagem": [],
    }

def registrar_passo_metricas(coletor):
    """Atualiza métricas reais após cada simulationStep()."""
    tempo = traci.simulation.getTime()
    intervalo = traci.simulation.getDeltaT()

    for veiculo in traci.simulation.getDepartedIDList():
        if veiculo not in coletor["inseridos"]:
            try:
                rota = traci.vehicle.getRouteID(veiculo)
            except traci.TraCIException:
                rota = ""
            coletor["inseridos"][veiculo] = (tempo, rota)

    for veiculo in traci.simulation.getArrivedIDList():
        if veiculo in coletor["inseridos"] and veiculo not in coletor["chegaram"]:
            coletor["chegaram"].add(veiculo)
            tempo_partida, _ = coletor["inseridos"][veiculo]
            coletor["tempos_viagem"].append(max(0.0, tempo - tempo_partida))

    fila_atual = 0
    for veiculo in traci.vehicle.getIDList():
        if traci.vehicle.getSpeed(veiculo) < 0.1:
            fila_atual += 1

    coletor["espera_total_s"] += fila_atual * intervalo
    coletor["soma_fila"] += fila_atual
    coletor["amostras_fila"] += 1

def finalizar_metricas(coletor):
    tempo_final = traci.simulation.getTime()
    total_inseridos = len(coletor["inseridos"])
    total_chegaram = len(coletor["chegaram"])
    pendentes = max(0, total_inseridos - total_chegaram)
    espera_total = coletor["espera_total_s"]
    tempos_viagem = coletor["tempos_viagem"]

    return {
        "timestamp_execucao": datetime.now().isoformat(timespec="seconds"),
        "tempo_final_s": round(tempo_final, 2),
        "veiculos_inseridos": total_inseridos,
        "veiculos_chegaram": total_chegaram,
        "veiculos_pendentes": pendentes,
        "espera_total_s": round(espera_total, 2),
        "espera_media_real_s": round(espera_total / total_inseridos if total_inseridos else 0.0, 4),
        "fila_media_veiculos": round(coletor["soma_fila"] / coletor["amostras_fila"] if coletor["amostras_fila"] else 0.0, 4),
        "tempo_viagem_medio_s": round(sum(tempos_viagem) / len(tempos_viagem) if tempos_viagem else 0.0, 4),
        "veiculos_com_tempo_viagem_medido": len(tempos_viagem),
    }

def salvar_resultado(caminho, resultado):
    caminho = Path(caminho)
    existe = caminho.exists()
    with caminho.open("a", newline="", encoding="utf-8-sig") as arquivo:
        campos = list(resultado.keys())
        escritor = csv.DictWriter(arquivo, fieldnames=campos)
        if not existe:
            escritor.writeheader()
        escritor.writerow(resultado)


ARQUIVO_RESULTADOS = PASTA / "metricas_reais_cenario_d_controle_fixo.csv"
TEMPO_VERDE_NORTE_LESTE = 42.0
TEMPO_VERDE_SUL_OESTE = 42.0

def executar_repeticao(semente):
    iniciar_simulacao(semente)
    coletor = criar_coletor_metricas()
    ultima_fase = None
    aplicacoes = 0

    try:
        semaforos = traci.trafficlight.getIDList()
        if ID_SEMAFORO not in semaforos:
            raise RuntimeError(f"Semáforo '{ID_SEMAFORO}' não encontrado. Disponíveis: {semaforos}")

        while (
            traci.simulation.getTime() < DURACAO_SIMULACAO
            and traci.simulation.getMinExpectedNumber() > 0
        ):
            fase = traci.trafficlight.getPhase(ID_SEMAFORO)

            if fase != ultima_fase:
                if fase == FASE_VIA_A:
                    traci.trafficlight.setPhaseDuration(
                        ID_SEMAFORO, TEMPO_VERDE_NORTE_LESTE
                    )
                    aplicacoes += 1
                elif fase == FASE_AMARELO_A:
                    traci.trafficlight.setPhaseDuration(
                        ID_SEMAFORO, DURACAO_AMARELO
                    )
                elif fase == FASE_VIA_B:
                    traci.trafficlight.setPhaseDuration(
                        ID_SEMAFORO, TEMPO_VERDE_SUL_OESTE
                    )
                    aplicacoes += 1
                elif fase == FASE_AMARELO_B:
                    traci.trafficlight.setPhaseDuration(
                        ID_SEMAFORO, DURACAO_AMARELO
                    )
                ultima_fase = fase

            traci.simulationStep()
            registrar_passo_metricas(coletor)

        metricas = finalizar_metricas(coletor)
        metricas.update({
            "cenario": "D_dia_tipico",
            "controlador": "Fixo",
            "semente": semente,
            "verde_norte_leste_s": TEMPO_VERDE_NORTE_LESTE,
            "verde_sul_oeste_s": TEMPO_VERDE_SUL_OESTE,
            "aplicacoes_de_tempo_verde": aplicacoes,
        })
        return metricas
    finally:
        traci.close()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--semente", type=int, default=42)
    args = parser.parse_args()

    print(f"\nControle fixo 42/42 | Cenário D | Semente {args.semente}")
    resultado = executar_repeticao(args.semente)
    salvar_resultado(ARQUIVO_RESULTADOS, resultado)
    for chave, valor in resultado.items():
        print(f"{chave}: {valor}")
    print(f"\nResultado salvo em: {ARQUIVO_RESULTADOS}")

if __name__ == "__main__":
    main()
