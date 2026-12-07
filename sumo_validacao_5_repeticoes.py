
"""
Integração direta Random Forest + SUMO/TraCI.

O modelo escolhe os tempos verdes a partir das contagens totais por rota
do arquivo de cenário. A decisão é tomada no início da execução e aplicada
pelo SUMO em cada ocorrência das fases verdes correspondentes.

Importante:
- Não há tempos verdes definidos manualmente para o controle IA.
- As entradas direcionais vêm dos veículos declarados no arquivo .rou.xml.
- Este modelo foi treinado com contagens por cenário, não com contagens
  instantâneas a cada segundo. Por isso, a decisão é por execução/cenário,
  e não uma reotimização contínua a cada ciclo.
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
# CONFIGURAÇÕES DO EXPERIMENTO
# ============================================================

CENARIO = "moderado_norte_prioritario"
PASTA_CENARIOS = Path("cenarios_ia")

ARQUIVO_CONFIG = PASTA_CENARIOS / f"cenario_{CENARIO}.sumocfg"
ARQUIVO_MODELO = Path("modelo_validacao_moderado_norte_prioritario.joblib")
ARQUIVO_SAIDA = Path(f"resultados_5_repeticoes_validacao_{CENARIO}.csv")

# O programa executará somente as sementes ainda não registradas.
SEMENTES = [101, 202, 303, 404, 505]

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
# LOCALIZAR ARQUIVO DE ROTAS
# ============================================================

def localizar_arquivo_rotas(arquivo_config: Path) -> Path:
    if not arquivo_config.exists():
        raise FileNotFoundError(
            f"Configuração SUMO não encontrada: {arquivo_config}"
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


# ============================================================
# CONTAR VEÍCULOS POR DIREÇÃO
# ============================================================

def obter_contagens_direcionais(arquivo_rotas: Path) -> dict:
    raiz = ET.parse(arquivo_rotas).getroot()
    contagem = Counter()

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
            "Nenhum veículo com rota direcional reconhecida foi encontrado. "
            "Verifique os IDs das rotas no XML."
        )

    return dados


# ============================================================
# CARREGAR MODELO RANDOM FOREST
# ============================================================

def carregar_modelo():
    if not ARQUIVO_MODELO.exists():
        raise FileNotFoundError(
            f"Modelo não encontrado: {ARQUIVO_MODELO.resolve()}"
        )

    pacote = joblib.load(ARQUIVO_MODELO)

    if not isinstance(pacote, dict):
        raise ValueError("O arquivo do modelo não contém um pacote válido.")

    if "modelo" not in pacote or "variaveis_entrada" not in pacote:
        raise ValueError(
            "Pacote do modelo sem as chaves 'modelo' e/ou 'variaveis_entrada'."
        )

    cenario_excluido = pacote.get("cenario_excluido")

    if cenario_excluido != CENARIO:
        raise ValueError(
            f"Modelo de validação incorreto: cenário excluído={cenario_excluido!r}; "
            f"esperado={CENARIO!r}."
        )

    variaveis = pacote["variaveis_entrada"]

    ausentes = [
        nome for nome in VARIAVEIS_MODELO_ESPERADAS
        if nome not in variaveis
    ]

    if ausentes:
        raise ValueError(
            f"Variáveis esperadas ausentes no modelo: {ausentes}"
        )

    return pacote["modelo"], variaveis, pacote


# ============================================================
# RANDOM FOREST AVALIA AS 16 COMBINAÇÕES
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

            quadro = pd.DataFrame(
                [entrada],
                columns=variaveis_modelo
            )

            previsao = float(modelo.predict(quadro)[0])

            if not math.isfinite(previsao):
                raise ValueError(
                    "O Random Forest retornou uma previsão não finita."
                )

            candidatos.append({
                "verde_norte_leste": verde_norte_leste,
                "verde_sul_oeste": verde_sul_oeste,
                "espera_media_prevista_s": previsao,
            })

    candidatos.sort(
        key=lambda item: item["espera_media_prevista_s"]
    )

    melhor = candidatos[0]

    print("\n========== AVALIAÇÃO DO RANDOM FOREST ==========")
    print("Combinações avaliadas:", len(candidatos))
    print("Melhores previsões:")

    for item in candidatos[:5]:
        print(
            f"  Norte/Leste={item['verde_norte_leste']:>2}s | "
            f"Sul/Oeste={item['verde_sul_oeste']:>2}s | "
            f"espera prevista={item['espera_media_prevista_s']:.3f}s"
        )

    print("\nDECISÃO ESCOLHIDA PELO RANDOM FOREST")
    print("Verde Norte/Leste:", melhor["verde_norte_leste"], "s")
    print("Verde Sul/Oeste:", melhor["verde_sul_oeste"], "s")
    print(
        "Espera média prevista:",
        f"{melhor['espera_media_prevista_s']:.3f}s"
    )
    print("================================================\n")

    return melhor, candidatos


# ============================================================
# EXECUTAR SIMULAÇÃO COM A DECISÃO DO MODELO
# ============================================================

def executar_simulacao_ia(semente):
    arquivo_rotas = localizar_arquivo_rotas(ARQUIVO_CONFIG)
    dados_direcionais = obter_contagens_direcionais(arquivo_rotas)

    modelo, variaveis_modelo, pacote = carregar_modelo()

    print("Cenário:", CENARIO)
    print("Configuração:", ARQUIVO_CONFIG)
    print("Rotas:", arquivo_rotas)
    print("Modelo:", ARQUIVO_MODELO)
    print("Algoritmo:", pacote.get("algoritmo", "não informado"))
    print(
        "Registros de treinamento:",
        pacote.get("registros_treinamento", "não informado")
    )

    print("\nCONTAGENS EXTRAÍDAS DO ARQUIVO DE ROTAS")

    for campo in VARIAVEIS_DIRECIONAIS:
        print(f"{campo}: {dados_direcionais[campo]}")

    print("Total:", sum(dados_direcionais.values()))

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
        "--seed", str(semente),
        "--no-step-log", "true",
    ]

    traci.start(comando)

    try:
        semaforos = traci.trafficlight.getIDList()

        if len(semaforos) != 1:
            raise RuntimeError(
                f"Esperado exatamente um semáforo; encontrados: {len(semaforos)}"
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
            "semente": semente,
            "modelo": str(ARQUIVO_MODELO),
            "registros_treinamento": pacote.get(
                "registros_treinamento", ""
            ),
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

    print("\n========== RESULTADO DA REPETIÇÃO ==========")

    for chave, valor in resultado.items():
        print(f"{chave}: {valor}")

    print("============================================")

    return resultado


# ============================================================
# VERIFICAR SEMENTES JÁ REGISTRADAS NO CSV
# ============================================================

def obter_sementes_registradas():
    if not ARQUIVO_SAIDA.exists() or ARQUIVO_SAIDA.stat().st_size == 0:
        return set()

    with ARQUIVO_SAIDA.open(
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as arquivo:

        leitor = csv.DictReader(arquivo)

        if not leitor.fieldnames or "semente" not in leitor.fieldnames:
            raise ValueError(
                "O CSV existente não possui a coluna 'semente'. "
                "Verifique o arquivo antes de continuar."
            )

        return {
            int(linha["semente"])
            for linha in leitor
            if linha.get("semente")
        }


# ============================================================
# SALVAR RESULTADO SEM APAGAR OS REGISTROS ANTERIORES
# ============================================================

def salvar_resultado_incremental(resultado):
    campos = list(resultado.keys())
    arquivo_existe = (
        ARQUIVO_SAIDA.exists()
        and ARQUIVO_SAIDA.stat().st_size > 0
    )

    if arquivo_existe:
        with ARQUIVO_SAIDA.open(
            "r",
            newline="",
            encoding="utf-8-sig"
        ) as arquivo:

            leitor = csv.DictReader(arquivo)
            campos_existentes = leitor.fieldnames

        if campos_existentes != campos:
            raise ValueError(
                "As colunas do CSV existente são diferentes das colunas "
                "do resultado atual. O arquivo não foi alterado."
            )

        # Usa UTF-8 sem BOM ao acrescentar linhas ao arquivo existente.
        with ARQUIVO_SAIDA.open(
            "a",
            newline="",
            encoding="utf-8"
        ) as arquivo:

            escritor = csv.DictWriter(
                arquivo,
                fieldnames=campos
            )

            escritor.writerow(resultado)

    else:
        with ARQUIVO_SAIDA.open(
            "w",
            newline="",
            encoding="utf-8-sig"
        ) as arquivo:

            escritor = csv.DictWriter(
                arquivo,
                fieldnames=campos
            )

            escritor.writeheader()
            escritor.writerow(resultado)

    print(
        f"\n[CSV] Resultado da semente {resultado['semente']} "
        f"salvo em {ARQUIVO_SAIDA.resolve()}"
    )


# ============================================================
# EXECUTAR AS REPETIÇÕES PENDENTES
# ============================================================

def executar_cinco_repeticoes():
    print("\n############################################")
    print("VALIDAÇÃO INDEPENDENTE — RANDOM FOREST")
    print("Modelo:", ARQUIVO_MODELO)
    print("Cenário excluído do treinamento:", CENARIO)
    print("Sementes solicitadas:", SEMENTES)
    print("############################################")

    sementes_registradas = obter_sementes_registradas()

    if sementes_registradas:
        print(
            "\nSementes já registradas no CSV:",
            sorted(sementes_registradas)
        )

    sementes_pendentes = [
        semente
        for semente in SEMENTES
        if semente not in sementes_registradas
    ]

    if not sementes_pendentes:
        print("\nTodas as sementes solicitadas já estão registradas.")
        print("Nenhuma simulação será executada novamente.")
        print("Arquivo:", ARQUIVO_SAIDA.resolve())
        return

    print("\nSementes que serão executadas:", sementes_pendentes)

    resultados_novos = []

    for indice, semente in enumerate(sementes_pendentes, start=1):

        print(
            f"\n\n========== EXECUÇÃO "
            f"{indice}/{len(sementes_pendentes)} | "
            f"SEMENTE {semente} =========="
        )

        resultado = executar_simulacao_ia(semente)

        # Salva imediatamente para não perder resultados
        # caso uma execução posterior apresente erro.
        salvar_resultado_incremental(resultado)

        resultados_novos.append(resultado)

    validos = sum(
        1 for resultado in resultados_novos
        if resultado["simulacao_valida"]
    )

    if resultados_novos:
        media_espera = sum(
            resultado["espera_media_real_s"]
            for resultado in resultados_novos
        ) / len(resultados_novos)

        media_tempo = sum(
            resultado["tempo_final_s"]
            for resultado in resultados_novos
        ) / len(resultados_novos)

        print("\n========== RESUMO DAS NOVAS EXECUÇÕES ==========")
        print(
            f"Novas repetições concluídas: {len(resultados_novos)}"
        )
        print(
            f"Simulações válidas: {validos}/{len(resultados_novos)}"
        )
        print(
            f"Espera média real das novas execuções: "
            f"{media_espera:.4f}s"
        )
        print(
            f"Tempo final médio das novas execuções: "
            f"{media_tempo:.2f}s"
        )

        for resultado in resultados_novos:
            print(
                f"Semente {resultado['semente']}: "
                f"espera={resultado['espera_media_real_s']:.4f}s; "
                f"tempos="
                f"{resultado['verde_norte_leste_escolhido']}/"
                f"{resultado['verde_sul_oeste_escolhido']}s; "
                f"válida={resultado['simulacao_valida']}"
            )

    sementes_finais = obter_sementes_registradas()

    print("\nSementes atualmente registradas:", sorted(sementes_finais))
    print("Arquivo consolidado:", ARQUIVO_SAIDA.resolve())
    print("=================================================")


# ============================================================
# INÍCIO DO PROGRAMA
# ============================================================

if __name__ == "__main__":
    executar_cinco_repeticoes()
