# -*- coding: utf-8 -*-
"""
Experimento do cenário D com Random Forest.
Mede métricas reais do SUMO durante a mesma janela usada pelo controle fixo.
O CSV antigo de decisões não é sobrescrito.
"""

import argparse
import math
from collections import deque
from pathlib import Path

import joblib
import pandas as pd
import traci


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


CANDIDATOS_MODELO = [
    PASTA / "modelo_ia_otimizador.joblib",
    PASTA / "modelo_validacao_moderado_norte_prioritario.joblib",
    PASTA / "modelo_semaforo.pkl",
]
ARQUIVO_RESULTADOS = PASTA / "metricas_reais_cenario_d_random_forest.csv"
ARQUIVO_DECISOES = PASTA / "decisoes_cenario_d_random_forest.csv"

SEMENTES_PADRAO = [42]
TEMPOS_CANDIDATOS = [10, 20, 30, 42]
DURACAO_JANELA = 600.0
VERDE_INICIAL = 42.0
ROTAS_DIRECIONAIS = {
    "norte_sul": "veiculos_norte_sul",
    "sul_norte": "veiculos_sul_norte",
    "leste_oeste": "veiculos_leste_oeste",
    "oeste_leste": "veiculos_oeste_leste",
}
CAMPOS_DIRECIONAIS = list(ROTAS_DIRECIONAIS.values())
VARIAVEIS_MODELO = CAMPOS_DIRECIONAIS + [
    "verde_norte_leste",
    "verde_sul_oeste",
]

def carregar_modelo():
    caminho = next((p for p in CANDIDATOS_MODELO if p.exists()), None)
    if caminho is None:
        raise FileNotFoundError("Nenhum modelo candidato foi encontrado.")

    pacote = joblib.load(caminho)
    if not isinstance(pacote, dict):
        raise ValueError("O modelo não contém o pacote estruturado esperado.")
    if "modelo" not in pacote or "variaveis_entrada" not in pacote:
        raise ValueError("Pacote do modelo sem 'modelo' ou 'variaveis_entrada'.")

    variaveis = pacote["variaveis_entrada"]
    if list(variaveis) != VARIAVEIS_MODELO:
        raise ValueError(
            "As variáveis/ordem do modelo diferem do controlador original. "
            f"Encontrado: {list(variaveis)}"
        )
    print(f"Modelo carregado: {caminho.name}")
    print(f"Algoritmo: {pacote.get('algoritmo', 'não informado')}")
    print(f"Registros de treinamento: {pacote.get('registros_treinamento', 'não informado')}")
    return pacote["modelo"], variaveis, caminho

def escolher_tempos(dados, modelo, variaveis):
    candidatos = []
    for verde_a in TEMPOS_CANDIDATOS:
        for verde_b in TEMPOS_CANDIDATOS:
            entrada = {
                **dados,
                "verde_norte_leste": verde_a,
                "verde_sul_oeste": verde_b,
            }
            quadro = pd.DataFrame([entrada], columns=variaveis)
            previsao = float(modelo.predict(quadro)[0])
            if not math.isfinite(previsao):
                raise ValueError("O modelo retornou previsão não finita.")
            candidatos.append({
                "verde_norte_leste": verde_a,
                "verde_sul_oeste": verde_b,
                "espera_media_prevista_s": previsao,
            })
    candidatos.sort(key=lambda x: x["espera_media_prevista_s"])
    return candidatos[0], candidatos

def obter_demanda(historico):
    dados = {campo: 0 for campo in CAMPOS_DIRECIONAIS}
    for evento in historico:
        dados[ROTAS_DIRECIONAIS[evento["rota"]]] += 1
    return dados

def registrar_decisao(registro):
    novo = not ARQUIVO_DECISOES.exists()
    campos = [
        "semente", "tempo_sumo_s", "fase", *CAMPOS_DIRECIONAIS,
        "verde_norte_leste_s", "verde_sul_oeste_s",
        "espera_media_prevista_s", "combinacoes_avaliadas",
    ]
    with ARQUIVO_DECISOES.open("a", newline="", encoding="utf-8-sig") as f:
        escritor = csv.DictWriter(f, fieldnames=campos)
        if novo:
            escritor.writeheader()
        escritor.writerow(registro)

def executar_repeticao(semente, modelo, variaveis, caminho_modelo):
    iniciar_simulacao(semente)
    coletor = criar_coletor_metricas()
    historico = deque()
    ultima_fase = None
    verde_a = VERDE_INICIAL
    verde_b = VERDE_INICIAL
    decisoes = 0

    try:
        semaforos = traci.trafficlight.getIDList()
        if ID_SEMAFORO not in semaforos:
            raise RuntimeError(f"Semáforo '{ID_SEMAFORO}' não encontrado. Disponíveis: {semaforos}")

        while (
            traci.simulation.getTime() < DURACAO_SIMULACAO
            and traci.simulation.getMinExpectedNumber() > 0
        ):
            tempo = traci.simulation.getTime()
            fase = traci.trafficlight.getPhase(ID_SEMAFORO)

            if fase != ultima_fase:
                if fase == FASE_VIA_A and tempo >= DURACAO_JANELA:
                    limite = tempo - DURACAO_JANELA
                    while historico and historico[0]["tempo"] < limite:
                        historico.popleft()

                    dados = obter_demanda(historico)
                    melhor, candidatos = escolher_tempos(dados, modelo, variaveis)
                    verde_a = melhor["verde_norte_leste"]
                    verde_b = melhor["verde_sul_oeste"]
                    decisoes += 1

                    registrar_decisao({
                        "semente": semente,
                        "tempo_sumo_s": round(tempo, 2),
                        "fase": fase,
                        **dados,
                        "verde_norte_leste_s": verde_a,
                        "verde_sul_oeste_s": verde_b,
                        "espera_media_prevista_s": round(melhor["espera_media_prevista_s"], 4),
                        "combinacoes_avaliadas": len(candidatos),
                    })

                if fase == FASE_VIA_A:
                    traci.trafficlight.setPhaseDuration(ID_SEMAFORO, verde_a)
                elif fase == FASE_AMARELO_A:
                    traci.trafficlight.setPhaseDuration(ID_SEMAFORO, DURACAO_AMARELO)
                elif fase == FASE_VIA_B:
                    traci.trafficlight.setPhaseDuration(ID_SEMAFORO, verde_b)
                elif fase == FASE_AMARELO_B:
                    traci.trafficlight.setPhaseDuration(ID_SEMAFORO, DURACAO_AMARELO)

                ultima_fase = fase

            traci.simulationStep()
            registrar_passo_metricas(coletor)
            tempo_coleta = traci.simulation.getTime()
            for veiculo in traci.simulation.getDepartedIDList():
                try:
                    rota = traci.vehicle.getRouteID(veiculo)
                except traci.TraCIException:
                    rota = ""
                if rota in ROTAS_DIRECIONAIS:
                    historico.append({"tempo": tempo_coleta, "rota": rota})

        metricas = finalizar_metricas(coletor)
        metricas.update({
            "cenario": "D_dia_tipico",
            "controlador": "RandomForest",
            "semente": semente,
            "modelo": caminho_modelo.name,
            "decisoes_random_forest": decisoes,
            "tempos_verdes_candidatos": "10,20,30,42",
        })
        return metricas
    finally:
        traci.close()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--semente", type=int, default=42)
    args = parser.parse_args()

    modelo, variaveis, caminho_modelo = carregar_modelo()
    print(f"\nRandom Forest | Cenário D | Semente {args.semente}")
    resultado = executar_repeticao(args.semente, modelo, variaveis, caminho_modelo)
    salvar_resultado(ARQUIVO_RESULTADOS, resultado)
    for chave, valor in resultado.items():
        print(f"{chave}: {valor}")
    print(f"\nResultado salvo em: {ARQUIVO_RESULTADOS}")

if __name__ == "__main__":
    import csv
    main()
