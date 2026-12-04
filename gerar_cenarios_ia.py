
import xml.etree.ElementTree as ET
import copy
import os
import random
import math

# ==========================================
# CONFIGURACOES
# ==========================================

ARQUIVO_ROTAS = "rotas.rou.xml"
ARQUIVO_CONFIG = "cenario.sumocfg"

PASTA_SAIDA = "cenarios_ia"

VOLUMES = {
    "baixo": 20,
    "moderado": 40,
    "alto": 60,
    "intenso": 80
}

DISTRIBUICOES = {
    "equilibrado": {
        "norte_sul": 25,
        "sul_norte": 25,
        "leste_oeste": 25,
        "oeste_leste": 25
    },
    "norte_leste": {
        "norte_sul": 35,
        "sul_norte": 15,
        "leste_oeste": 35,
        "oeste_leste": 15
    },
    "sul_oeste": {
        "norte_sul": 15,
        "sul_norte": 35,
        "leste_oeste": 15,
        "oeste_leste": 35
    },
    "norte_prioritario": {
        "norte_sul": 55,
        "sul_norte": 15,
        "leste_oeste": 15,
        "oeste_leste": 15
    }
}

DURACAO = 600
JANELA_PARTIDAS = 20
SEMENTE = 42

# ==========================================
# LEITURA DOS ARQUIVOS
# ==========================================

arvore_rotas = ET.parse(ARQUIVO_ROTAS)
raiz_original = arvore_rotas.getroot()

arvore_config = ET.parse(ARQUIVO_CONFIG)
config_original = arvore_config.getroot()

# Organizar modelos de veiculos por rota
modelos_por_rota = {}

for veiculo in raiz_original.findall("vehicle"):
    rota = veiculo.get("route")

    if rota:
        modelos_por_rota.setdefault(rota, []).append(veiculo)

# Verificar se todas as rotas existem
for distribuicao in DISTRIBUICOES.values():
    for rota in distribuicao:
        if rota not in modelos_por_rota:
            raise ValueError(
                f"Nao foi encontrado modelo para a rota: {rota}"
            )

os.makedirs(PASTA_SAIDA, exist_ok=True)

# ==========================================
# DISTRIBUIR QUANTIDADE DE VEICULOS
# ==========================================

def calcular_quantidades(total, percentuais):

    quantidades = {}
    restos = {}

    for rota, percentual in percentuais.items():
        valor = total * percentual / 100
        quantidades[rota] = math.floor(valor)
        restos[rota] = valor - quantidades[rota]

    faltantes = total - sum(quantidades.values())

    rotas_ordenadas = sorted(
        restos,
        key=restos.get,
        reverse=True
    )

    for rota in rotas_ordenadas[:faltantes]:
        quantidades[rota] += 1

    return quantidades

# ==========================================
# GERAR OS 16 CENARIOS
# ==========================================

for nome_volume, quantidade in VOLUMES.items():

    for nome_distribuicao, percentuais in DISTRIBUICOES.items():

        nome = f"{nome_volume}_{nome_distribuicao}"

        quantidades = calcular_quantidades(
            quantidade,
            percentuais
        )

        sequencia_rotas = []

        for rota, total_rota in quantidades.items():
            sequencia_rotas.extend([rota] * total_rota)

        # Misturar a ordem de partida sem alterar as proporcoes
        gerador = random.Random(SEMENTE)
        gerador.shuffle(sequencia_rotas)

        nova_raiz = copy.deepcopy(raiz_original)

        # Remover veiculos originais
        for veiculo in nova_raiz.findall("vehicle"):
            nova_raiz.remove(veiculo)

        # Criar veiculos conforme a distribuicao
        contadores = {}

        for i, rota in enumerate(sequencia_rotas):

            modelos = modelos_por_rota[rota]

            modelo = modelos[
                contadores.get(rota, 0) % len(modelos)
            ]

            contadores[rota] = contadores.get(rota, 0) + 1

            novo = copy.deepcopy(modelo)

            novo.set("id", f"{nome}_{i + 1}")
            novo.set("depart", f"{i * JANELA_PARTIDAS / quantidade:.3f}")

            nova_raiz.append(novo)

        # Salvar arquivo de rotas
        arquivo_rotas = os.path.join(
            PASTA_SAIDA,
            f"rotas_{nome}.rou.xml"
        )

        ET.ElementTree(nova_raiz).write(
            arquivo_rotas,
            encoding="UTF-8",
            xml_declaration=True
        )

        # Criar configuracao SUMO
        nova_config = copy.deepcopy(config_original)

        entrada = nova_config.find("input")

        entrada.find("net-file").set(
            "value",
            "../mapa.net.xml"
        )

        entrada.find("route-files").set(
            "value",
            f"rotas_{nome}.rou.xml"
        )

        nova_config.find("time").find("end").set(
            "value",
            str(DURACAO)
        )

        arquivo_config = os.path.join(
            PASTA_SAIDA,
            f"cenario_{nome}.sumocfg"
        )

        ET.ElementTree(nova_config).write(
            arquivo_config,
            encoding="UTF-8",
            xml_declaration=True
        )

        print(f"\nCenario: {nome}")
        print("Total:", quantidade)

        for rota, total_rota in quantidades.items():
            print(f"  {rota}: {total_rota} veiculos")

print("\n16 CENARIOS DIVERSIFICADOS GERADOS COM SUCESSO!")
