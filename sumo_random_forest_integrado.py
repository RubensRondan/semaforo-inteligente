"""
IntegraÃ§Ã£o direta Random Forest + SUMO/TraCI.

O modelo escolhe os tempos verdes a partir das contagens totais por rota
do arquivo de cenÃ¡rio. A decisÃ£o Ã© tomada no inÃ­cio da execuÃ§Ã£o e aplicada
pelo SUMO em cada ocorrÃªncia das fases verdes correspondentes.

Importante:
- NÃ£o hÃ¡ tempos verdes definidos manualmente para o controle IA.
- As entradas direcionais vÃªm dos veÃ­culos declarados no arquivo .rou.xml.
- Este modelo foi treinado com contagens por cenÃ¡rio, nÃ£o com contagens
  instantÃ¢neas a cada segundo. Por isso, a decisÃ£o Ã© por execuÃ§Ã£o/cenÃ¡rio,
  e nÃ£o uma reotimizaÃ§Ã£o contÃ­nua a cada ciclo.
"""

import csv
import math
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import joblib
import pandas as pd
import traci


# ============================================================
# CONFIGURAÃ‡Ã•ES DO EXPERIMENTO
# ============================================================

CENARIO = "moderado_norte_prioritario"
PASTA_CENARIOS = Path("cenarios_ia")

ARQUIVO_CONFIG = PASTA_CENARIOS / f"cenario_{CENARIO}.sumocfg"
ARQUIVO_MODELO = Path("modelo_validacao_moderado_norte_prioritario.joblib")
ARQUIVO_SAIDA = Path(f"resultado_sumO_random_forest_{CENARIO}.csv")

SEMENTE = 42
TEMPOS_CANDIDATOS = [10, 20, 30, 42]

VARIAVEIS_DIRECIONAIS = [
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
]

VARIAVEIS_MODELO_ESPERADAS = VARIAVEIS_DIRECIONAIS + [
    "verde_norte_leste",
    "verde_sul_oeste",
]

MAPA_ROTAS = {
    "norte_sul": "veiculos_norte_sul",
    "sul_norte": "veiculos_sul_norte",
    "leste_oeste": "veiculos_leste_oeste",
    "oeste_leste": "veiculos_oeste_leste",
}


# ============================================================
# CARREGAR CONFIGURAÃ‡ÃƒO E DESCOBRIR ARQUIVO DE ROTAS
# ============================================================

def localizar_arquivo_rotas(arquivo_config: Path) -> Path:
    if not arquivo_config.exists():
        raise FileNotFoundError(
            f"ConfiguraÃ§Ã£o SUMO nÃ£o encontrada: {arquivo_config}"
        )

    raiz = ET.parse(arquivo_config).getroot()
    elemento = raiz.find("./input/route-files")

    if elemento is None or not elemento.get("value"):
        raise ValueError(
            "A configuraÃ§Ã£o SUMO nÃ£o informa o arquivo route-files."
        )

    caminhos = elemento.get("value").split(",")
    if len(caminhos) != 1:
        raise ValueError(
            "Este script espera exatamente um arquivo de rotas."
        )

    arquivo_rotas = (arquivo_config.parent / caminhos[0]).resolve()

    if not arquivo_rotas.exists():
        raise FileNotFoundError(
            f"Arquivo de rotas nÃ£o encontrado: {arquivo_rotas}"
        )

    return arquivo_rotas


# ============================================================
# CONTAR VEÃCULOS POR DIREÃ‡ÃƒO NO ARQUIVO DE ROTAS
# ============================================================

def obter_contagens_direcionais(arquivo_rotas: Path) -> dict:
    raiz = ET.parse(arquivo_rotas).getroot()
    contagem = Counter()

    # Os cenÃ¡rios gerados por gerar_cenarios_ia.py usam elementos
    # <vehicle route="norte_sul"> etc.
    for veiculo in raiz.findall("vehicle"):
        rota = veiculo.get("route")
        if rota:
            contagem[rota] += 1

    dados = {
        campo_modelo: int(contagem[nome_rota])
        for nome_rota, campo_modelo in MAPA_ROTAS.items()
    }

    total = sum(dados.values())
    if total == 0:
        raise ValueError(
            "Nenhum veÃ­culo com rota direcional reconhecida foi encontrado. "
            "Verifique os IDs das rotas no XML."
        )

    return dados


# ============================================================
# CARREGAR MODELO RANDOM FOREST
# ============================================================

def carregar_modelo():
    if not ARQUIVO_MODELO.exists():
        raise FileNotFoundError(
            f"Modelo nÃ£o encontrado: {ARQUIVO_MODELO.resolve()}"
        )

    pacote = joblib.load(ARQUIVO_MODELO)

    if not isinstance(pacote, dict):
        raise ValueError("O arquivo do modelo nÃ£o contÃ©m um pacote vÃ¡lido.")

    if "modelo" not in pacote or "variaveis_entrada" not in pacote:
        raise ValueError(
            "Pacote do modelo sem as chaves 'modelo' e/ou 'variaveis_entrada'."
        )

    variaveis = pacote["variaveis_entrada"]

    ausentes = [
        nome for nome in VARIAVEIS_MODELO_ESPERADAS
        if nome not in variaveis
    ]
    if ausentes:
        raise ValueError(
            f"VariÃ¡veis esperadas ausentes no modelo: {ausentes}"
        )

    return pacote["modelo"], variaveis, pacote


# ============================================================
# RANDOM FOREST AVALIA AS 16 COMBINAÃ‡Ã•ES E ESCOLHE A MELHOR
# ============================================================

def decidir_tempos_ia(dados_direcionais, modelo, variaveis_modelo):
    candidatos = []

    for verde_norte_leste in TEMPOS_CANDIDATOS:
        for verde_sul_oeste in TEMPOS_CANDIDATOS:
            entrada = {
                **dados_direcionais,
                "verde_norte_leste": verde_norte_leste,
                "verde_sul_oeste": verde_sul_oeste,
            }

            quadro = pd.DataFrame([entrada], columns=variaveis_modelo)
            previsao = float(modelo.predict(quadro)[0])

            if not math.isfinite(previsao):
                raise ValueError(
                    "O Random Forest retornou uma previsÃ£o nÃ£o finita."
                )

            candidatos.append({
                "verde_norte_leste": verde_norte_leste,
                "verde_sul_oeste": verde_sul_oeste,
                "espera_media_prevista_s": previsao,
            })

    candidatos.sort(key=lambda item: item["espera_media_prevista_s"])
    melhor = candidatos[0]

    print("\n========== AVALIAÃ‡ÃƒO DO RANDOM FOREST ==========")
    print("CombinaÃ§Ãµes avaliadas:", len(candidatos))
    print("Melhores previsÃµes:")
    for item in candidatos[:5]:
        print(
            f"  Norte/Leste={item['verde_norte_leste']:>2}s | "
            f"Sul/Oeste={item['verde_sul_oeste']:>2}s | "
            f"espera prevista={item['espera_media_prevista_s']:.3f}s"
        )

    print("\nDECISÃƒO ESCOLHIDA PELO RANDOM FOREST")
    print("Verde Norte/Leste:", melhor["verde_norte_leste"], "s")
    print("Verde Sul/Oeste:", melhor["verde_sul_oeste"], "s")
    print(
        "Espera mÃ©dia prevista:",
        f"{melhor['espera_media_prevista_s']:.3f}s"
    )
    print("================================================\n")

    return melhor, candidatos


# ============================================================
# EXECUTAR SIMULAÃ‡ÃƒO COM A DECISÃƒO DO MODELO
# ============================================================

def executar_simulacao_ia():
    arquivo_rotas = localizar_arquivo_rotas(ARQUIVO_CONFIG)
    dados_direcionais = obter_contagens_direcionais(arquivo_rotas)

    modelo, variaveis_modelo, pacote = carregar_modelo()

    print("CenÃ¡rio:", CENARIO)
    print("ConfiguraÃ§Ã£o:", ARQUIVO_CONFIG)
    print("Rotas:", arquivo_rotas)
    print("Modelo:", ARQUIVO_MODELO)
    print("Algoritmo:", pacote.get("algoritmo", "nÃ£o informado"))
    print("Registros de treinamento:", pacote.get("registros_treinamento", "nÃ£o informado"))

    print("\nCONTAGENS EXTRAÃDAS DO ARQUIVO DE ROTAS")
    for campo in VARIAVEIS_DIRECIONAIS:
        print(f"{campo}: {dados_direcionais[campo]}")
    print("Total:", sum(dados_direcionais.values()))

    # A decisÃ£o Ã© produzida pelo modelo, sem tempos IA hardcoded.
    melhor, candidatos = decidir_tempos_ia(
        dados_direcionais,
        modelo,
        variaveis_modelo
    )

    verde_norte_leste = int(melhor["verde_norte_leste"])
    verde_sul_oeste = int(melhor["verde_sul_oeste"])
    espera_prevista = float(melhor["espera_media_prevista_s"])

    inseridos = set()
    chegaram = set()
    espera_total = 0.0
    ultima_fase_observada = None
    aplicacoes = []

    comando = [
        "sumo",
        "-c", str(ARQUIVO_CONFIG),
        "--seed", str(SEMENTE),
        "--no-step-log", "true",
    ]

    traci.start(comando)

    try:
        semaforos = traci.trafficlight.getIDList()

        if len(semaforos) != 1:
            raise RuntimeError(
                f"Esperado exatamente um semÃ¡foro; encontrados: {len(semaforos)}"
            )

        id_semaforo = semaforos[0]

        while traci.simulation.getMinExpectedNumber() > 0:
            fase_atual = traci.trafficlight.getPhase(id_semaforo)

            if fase_atual != ultima_fase_observada:
                if fase_atual == 0:
                    traci.trafficlight.setPhaseDuration(
                        id_semaforo,
                        verde_norte_leste
                    )
                    aplicacoes.append({
                        "tempo_simulacao_s": traci.simulation.getTime(),
                        "fase": fase_atual,
                        "tempo_verde_aplicado_s": verde_norte_leste,
                        "via": "Norte/Leste",
                    })
                    print(
                        f"[SUMO] Fase Norte/Leste: {verde_norte_leste}s "
                        f"(tempo {traci.simulation.getTime():.1f}s)"
                    )

                elif fase_atual == 2:
                    traci.trafficlight.setPhaseDuration(
                        id_semaforo,
                        verde_sul_oeste
                    )
                    aplicacoes.append({
                        "tempo_simulacao_s": traci.simulation.getTime(),
                        "fase": fase_atual,
                        "tempo_verde_aplicado_s": verde_sul_oeste,
                        "via": "Sul/Oeste",
                    })
                    print(
                        f"[SUMO] Fase Sul/Oeste: {verde_sul_oeste}s "
                        f"(tempo {traci.simulation.getTime():.1f}s)"
                    )

                ultima_fase_observada = fase_atual

            traci.simulationStep()

            inseridos.update(traci.simulation.getDepartedIDList())
            chegaram.update(traci.simulation.getArrivedIDList())

            intervalo = traci.simulation.getDeltaT()
            for veiculo in traci.vehicle.getIDList():
                if traci.vehicle.getSpeed(veiculo) < 0.1:
                    espera_total += intervalo

        tempo_final = traci.simulation.getTime()
        quantidade_inseridos = len(inseridos)
        quantidade_chegaram = len(chegaram)

        espera_media = (
            espera_total / quantidade_inseridos
            if quantidade_inseridos else 0.0
        )

        resultado = {
            "cenario": CENARIO,
            "semente": SEMENTE,
            "modelo": str(ARQUIVO_MODELO),
            "registros_treinamento": pacote.get("registros_treinamento", ""),
            **dados_direcionais,
            "verde_norte_leste_escolhido": verde_norte_leste,
            "verde_sul_oeste_escolhido": verde_sul_oeste,
            "espera_media_prevista_s": round(espera_prevista, 4),
            "combinacoes_avaliadas": len(candidatos),
            "veiculos_inseridos": quantidade_inseridos,
            "veiculos_chegaram": quantidade_chegaram,
            "espera_total_s": round(espera_total, 2),
            "espera_media_real_s": round(espera_media, 4),
            "tempo_final_s": round(tempo_final, 2),
            "aplicacoes_de_fase": len(aplicacoes),
            "simulacao_valida": (
                quantidade_inseridos == quantidade_chegaram
                and quantidade_inseridos > 0
            ),
        }

    finally:
        traci.close()

    with ARQUIVO_SAIDA.open("w", newline="", encoding="utf-8-sig") as arquivo:
        escritor = csv.DictWriter(
            arquivo,
            fieldnames=list(resultado.keys())
        )
        escritor.writeheader()
        escritor.writerow(resultado)

    print("\n========== RESULTADO FINAL ==========")
    for chave, valor in resultado.items():
        print(f"{chave}: {valor}")
    print("Resultado salvo em:", ARQUIVO_SAIDA.resolve())
    print("=====================================")


if __name__ == "__main__":
    executar_simulacao_ia()

