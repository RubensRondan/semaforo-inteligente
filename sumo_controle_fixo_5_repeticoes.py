"""
Cinco repetições do controle fixo 42/42 no SUMO/TraCI.

Este script reproduz as condições do experimento Random Forest:
- Cenário: moderado_norte_prioritario
- Arquivo de configuração e rotas: os mesmos do experimento IA
- Sementes: 101, 202, 303, 404 e 505
- Métrica de espera: mesma regra usada no script integrado:
  soma um deltaT para cada veículo ativo com velocidade < 0,1 m/s
- Controle fixo: 42 s para Norte/Leste e 42 s para Sul/Oeste

Não carrega nem utiliza o Random Forest. Os resultados são gravados
após cada repetição para preservar os dados caso uma execução posterior falhe.
"""

import csv
import xml.etree.ElementTree as ET
from pathlib import Path

import traci


# ============================================================
# CONFIGURAÇÕES DO EXPERIMENTO
# ============================================================

CENARIO = "moderado_norte_prioritario"
PASTA_CENARIOS = Path("cenarios_ia")
ARQUIVO_CONFIG = PASTA_CENARIOS / f"cenario_{CENARIO}.sumocfg"

TEMPO_VERDE_NORTE_LESTE = 42
TEMPO_VERDE_SUL_OESTE = 42

SEMENTES = [101, 202, 303, 404, 505]

ARQUIVO_SAIDA = Path(
    f"resultados_5_repeticoes_controle_fixo_{CENARIO}.csv"
)


# ============================================================
# VALIDAR CONFIGURAÇÃO E CONTAR VEÍCULOS NAS ROTAS
# ============================================================

def localizar_arquivo_rotas(arquivo_config: Path) -> Path:
    if not arquivo_config.exists():
        raise FileNotFoundError(
            f"Configuração SUMO não encontrada: {arquivo_config.resolve()}"
        )

    raiz = ET.parse(arquivo_config).getroot()
    elemento = raiz.find("./input/route-files")

    if elemento is None or not elemento.get("value"):
        raise ValueError(
            "A configuração SUMO não informa o arquivo route-files."
        )

    caminhos = elemento.get("value").split(",")
    if len(caminhos) != 1:
        raise ValueError(
            "Este script espera exatamente um arquivo de rotas."
        )

    arquivo_rotas = (arquivo_config.parent / caminhos[0]).resolve()

    if not arquivo_rotas.exists():
        raise FileNotFoundError(
            f"Arquivo de rotas não encontrado: {arquivo_rotas}"
        )

    return arquivo_rotas


def contar_veiculos_arquivo_rotas(arquivo_rotas: Path) -> int:
    raiz = ET.parse(arquivo_rotas).getroot()
    return len(raiz.findall("vehicle"))


# ============================================================
# EXECUTAR UMA REPETIÇÃO DO CONTROLE FIXO
# ============================================================

def executar_repeticao(semente: int, total_esperado_rotas: int) -> dict:
    inseridos = set()
    chegaram = set()
    espera_total = 0.0
    ultima_fase_observada = None
    aplicacoes = []

    comando = [
        "sumo",
        "-c", str(ARQUIVO_CONFIG),
        "--seed", str(semente),
        "--no-step-log", "true",
    ]

    traci.start(comando)

    try:
        semaforos = traci.trafficlight.getIDList()

        if len(semaforos) != 1:
            raise RuntimeError(
                "Esperado exatamente um semáforo; "
                f"encontrados: {len(semaforos)}"
            )

        id_semaforo = semaforos[0]

        while traci.simulation.getMinExpectedNumber() > 0:
            fase_atual = traci.trafficlight.getPhase(id_semaforo)

            if fase_atual != ultima_fase_observada:
                if fase_atual == 0:
                    traci.trafficlight.setPhaseDuration(
                        id_semaforo,
                        TEMPO_VERDE_NORTE_LESTE
                    )
                    aplicacoes.append({
                        "tempo_simulacao_s": traci.simulation.getTime(),
                        "fase": fase_atual,
                        "tempo_verde_aplicado_s": TEMPO_VERDE_NORTE_LESTE,
                        "via": "Norte/Leste",
                    })
                    print(
                        f"[SUMO] Fase Norte/Leste: "
                        f"{TEMPO_VERDE_NORTE_LESTE}s "
                        f"(tempo {traci.simulation.getTime():.1f}s)"
                    )

                elif fase_atual == 2:
                    traci.trafficlight.setPhaseDuration(
                        id_semaforo,
                        TEMPO_VERDE_SUL_OESTE
                    )
                    aplicacoes.append({
                        "tempo_simulacao_s": traci.simulation.getTime(),
                        "fase": fase_atual,
                        "tempo_verde_aplicado_s": TEMPO_VERDE_SUL_OESTE,
                        "via": "Sul/Oeste",
                    })
                    print(
                        f"[SUMO] Fase Sul/Oeste: "
                        f"{TEMPO_VERDE_SUL_OESTE}s "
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
            "semente": semente,
            "controle": "fixo",
            "verde_norte_leste_s": TEMPO_VERDE_NORTE_LESTE,
            "verde_sul_oeste_s": TEMPO_VERDE_SUL_OESTE,
            "veiculos_declarados_no_arquivo_rotas": total_esperado_rotas,
            "veiculos_inseridos": quantidade_inseridos,
            "veiculos_chegaram": quantidade_chegaram,
            "espera_total_s": round(espera_total, 2),
            "espera_media_real_s": round(espera_media, 4),
            "tempo_final_s": round(tempo_final, 2),
            "aplicacoes_de_fase": len(aplicacoes),
            "simulacao_valida": (
                quantidade_inseridos == total_esperado_rotas
                and quantidade_chegaram == total_esperado_rotas
            ),
        }

    finally:
        traci.close()

    print("\n========== RESULTADO DA REPETIÇÃO ==========")
    for chave, valor in resultado.items():
        print(f"{chave}: {valor}")
    print("============================================")

    return resultado


# ============================================================
# EXECUTAR AS CINCO REPETIÇÕES E SALVAR PROGRESSIVAMENTE
# ============================================================

def executar_cinco_repeticoes():
    arquivo_rotas = localizar_arquivo_rotas(ARQUIVO_CONFIG)
    total_esperado_rotas = contar_veiculos_arquivo_rotas(arquivo_rotas)

    if total_esperado_rotas != 40:
        raise ValueError(
            "O cenário esperado para comparação possui 40 veículos, "
            f"mas o arquivo de rotas contém {total_esperado_rotas}."
        )

    print("############################################")
    print("CONTROLE FIXO — CINCO REPETIÇÕES NO SUMO")
    print("Cenário:", CENARIO)
    print("Configuração:", ARQUIVO_CONFIG)
    print("Rotas:", arquivo_rotas)
    print("Controle: 42s / 42s")
    print("Veículos declarados:", total_esperado_rotas)
    print("Sementes:", SEMENTES)
    print("Métrica de espera: velocidade < 0,1 m/s")
    print("############################################")

    resultados = []
    campos = [
        "cenario",
        "semente",
        "controle",
        "verde_norte_leste_s",
        "verde_sul_oeste_s",
        "veiculos_declarados_no_arquivo_rotas",
        "veiculos_inseridos",
        "veiculos_chegaram",
        "espera_total_s",
        "espera_media_real_s",
        "tempo_final_s",
        "aplicacoes_de_fase",
        "simulacao_valida",
    ]

    # Cria o CSV com cabeçalho antes das simulações.
    with ARQUIVO_SAIDA.open("w", newline="", encoding="utf-8-sig") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=campos)
        escritor.writeheader()

    for indice, semente in enumerate(SEMENTES, start=1):
        print(
            f"\n========== REPETIÇÃO {indice}/5 | "
            f"SEMENTE {semente} =========="
        )

        resultado = executar_repeticao(semente, total_esperado_rotas)
        resultados.append(resultado)

        # Salva cada linha imediatamente para preservar o progresso.
        with ARQUIVO_SAIDA.open(
            "a", newline="", encoding="utf-8-sig"
        ) as arquivo:
            escritor = csv.DictWriter(arquivo, fieldnames=campos)
            escritor.writerow(resultado)

    validos = sum(1 for r in resultados if r["simulacao_valida"])
    media_espera = (
        sum(r["espera_media_real_s"] for r in resultados) / len(resultados)
    )
    media_tempo = (
        sum(r["tempo_final_s"] for r in resultados) / len(resultados)
    )

    print("\n========== RESUMO DO CONTROLE FIXO ==========")
    print(f"Repetições concluídas: {len(resultados)}/5")
    print(f"Simulações válidas: {validos}/{len(resultados)}")
    print(f"Espera média real: {media_espera:.4f}s")
    print(f"Tempo final médio: {media_tempo:.2f}s")

    for r in resultados:
        print(
            f"  Semente {r['semente']}: "
            f"espera={r['espera_media_real_s']:.4f}s; "
            f"tempos=42/42s; válida={r['simulacao_valida']}"
        )

    print("Arquivo consolidado:", ARQUIVO_SAIDA.resolve())
    print("=============================================")

    if validos != 5:
        print(
            "ATENÇÃO: nem todas as simulações foram válidas. "
            "Verifique os registros antes de comparar com o Random Forest."
        )


if __name__ == "__main__":
    executar_cinco_repeticoes()
