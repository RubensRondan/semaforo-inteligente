
import csv
import os
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

# ==========================================
# CONFIGURACOES
# ==========================================

ARQUIVO_RESULTADOS = "resultados_otimizacao_diversificada.csv"
PASTA_CENARIOS = "cenarios_ia"
ARQUIVO_SAIDA = "dados_treinamento_ia.csv"

ROTAS = [
    "norte_sul",
    "sul_norte",
    "leste_oeste",
    "oeste_leste"
]

CAMPOS_ENTRADA = [
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
    "verde_norte_leste",
    "verde_sul_oeste"
]

# ==========================================
# VERIFICAR ARQUIVO DE RESULTADOS
# ==========================================

if not os.path.exists(ARQUIVO_RESULTADOS):
    raise FileNotFoundError(
        f"Arquivo nao encontrado: {ARQUIVO_RESULTADOS}"
    )

# ==========================================
# LER RESULTADOS EXPERIMENTAIS
# ==========================================

with open(
    ARQUIVO_RESULTADOS,
    "r",
    encoding="utf-8-sig",
    newline=""
) as arquivo:

    leitor = csv.DictReader(arquivo)
    resultados = list(leitor)

print("Registros encontrados:", len(resultados))

if len(resultados) != 256:
    raise ValueError(
        "Esperados 256 experimentos. Verifique o CSV."
    )

# ==========================================
# CONTAR VEICULOS POR ROTA
# ==========================================

def contar_veiculos_por_rota(nome_cenario):

    arquivo_rotas = os.path.join(
        PASTA_CENARIOS,
        f"rotas_{nome_cenario}.rou.xml"
    )

    if not os.path.exists(arquivo_rotas):
        raise FileNotFoundError(
            f"Arquivo de rotas nao encontrado: {arquivo_rotas}"
        )

    arvore = ET.parse(arquivo_rotas)
    raiz = arvore.getroot()

    contagem = Counter()

    for veiculo in raiz.findall("vehicle"):

        rota = veiculo.get("route")

        if rota:
            contagem[rota] += 1

    return contagem


# ==========================================
# PREPARAR DADOS
# ==========================================

contagens_cenarios = {}
dados_preparados = []
combinacoes_por_cenario = defaultdict(set)

for registro in resultados:

    nome_cenario = registro["cenario"]

    # Descartar experimentos invalidos
    if registro["valido"].lower() != "true":
        continue

    # Contar as rotas uma unica vez por cenario
    if nome_cenario not in contagens_cenarios:
        contagens_cenarios[nome_cenario] = (
            contar_veiculos_por_rota(nome_cenario)
        )

    contagem = contagens_cenarios[nome_cenario]

    # Conferir se todas as rotas existem
    for rota in ROTAS:
        if rota not in contagem:
            raise ValueError(
                f"Rota ausente no cenario {nome_cenario}: {rota}"
            )

    # Conferir se os veiculos correspondem ao experimento
    total_rotas = sum(contagem[r] for r in ROTAS)
    total_esperado = int(registro["veiculos_esperados"])

    if total_rotas != total_esperado:
        raise ValueError(
            f"Quantidade divergente no cenario {nome_cenario}"
        )

    # Construir as seis variaveis de entrada
    linha = {
        "cenario": nome_cenario,

        "veiculos_norte_sul": contagem["norte_sul"],
        "veiculos_sul_norte": contagem["sul_norte"],
        "veiculos_leste_oeste": contagem["leste_oeste"],
        "veiculos_oeste_leste": contagem["oeste_leste"],

        "verde_norte_leste": int(
            registro["verde_norte_leste"]
        ),

        "verde_sul_oeste": int(
            registro["verde_sul_oeste"]
        ),

        # Variavel que o modelo aprendera a prever
        "espera_media": float(registro["espera_media"])
    }

    combinacao = (
        linha["verde_norte_leste"],
        linha["verde_sul_oeste"]
    )

    combinacoes_por_cenario[nome_cenario].add(combinacao)

    dados_preparados.append(linha)

# ==========================================
# VALIDAR DADOS PREPARADOS
# ==========================================

if len(dados_preparados) != 256:
    raise ValueError(
        f"Quantidade de registros validos inesperada: "
        f"{len(dados_preparados)}"
    )

for nome, combinacoes in combinacoes_por_cenario.items():

    if len(combinacoes) != 16:
        raise ValueError(
            f"Cenario {nome} nao possui 16 combinacoes distintas."
        )

# ==========================================
# SALVAR NOVO CSV
# ==========================================

campos_saida = [
    "cenario",
    *CAMPOS_ENTRADA,
    "espera_media"
]

with open(
    ARQUIVO_SAIDA,
    "w",
    encoding="utf-8",
    newline=""
) as arquivo:

    escritor = csv.DictWriter(
        arquivo,
        fieldnames=campos_saida
    )

    escritor.writeheader()
    escritor.writerows(dados_preparados)

# ==========================================
# RELATORIO FINAL
# ==========================================

print("\n====================================")
print("PREPARACAO DOS DADOS CONCLUIDA")
print("====================================")

print("Cenarios:", len(contagens_cenarios))
print("Registros preparados:", len(dados_preparados))
print("Variaveis de entrada:", len(CAMPOS_ENTRADA))
print("Variavel prevista: espera_media")

print("\nExemplo do primeiro registro:")

for campo, valor in dados_preparados[0].items():
    print(f"{campo}: {valor}")

print("\nArquivo gerado:", ARQUIVO_SAIDA)
