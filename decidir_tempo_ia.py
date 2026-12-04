
import os
import joblib
import pandas as pd
import xml.etree.ElementTree as ET
from collections import Counter

# ==========================================
# CONFIGURACOES
# ==========================================

MODELO_ARQUIVO = "modelo_validacao_moderado_norte_prioritario.joblib"

CENARIO = "moderado_norte_prioritario"

ARQUIVO_ROTAS = os.path.join(
    "cenarios_ia",
    f"rotas_{CENARIO}.rou.xml"
)

TEMPOS_VERDE = [10, 20, 30, 42]

# ==========================================
# VERIFICAR ARQUIVOS
# ==========================================

if not os.path.exists(MODELO_ARQUIVO):
    raise FileNotFoundError(
        f"Modelo nao encontrado: {MODELO_ARQUIVO}. "
        "Execute primeiro treinar_validacao_independente.py."
    )

if not os.path.exists(ARQUIVO_ROTAS):
    raise FileNotFoundError(
        f"Arquivo de rotas nao encontrado: {ARQUIVO_ROTAS}"
    )

# ==========================================
# CARREGAR MODELO
# ==========================================

pacote = joblib.load(MODELO_ARQUIVO)

modelo = pacote["modelo"]
variaveis = pacote["variaveis_entrada"]

if pacote["cenario_excluido"] != CENARIO:
    raise ValueError(
        "O modelo nao foi treinado com a exclusao do cenario "
        "que esta sendo avaliado."
    )

print("======================================")
print("SISTEMA DE DECISAO DA INTELIGENCIA ARTIFICIAL")
print("======================================")

print("Modelo:", MODELO_ARQUIVO)
print("Cenario:", CENARIO)
print("Cenario excluido do treinamento:",
      pacote["cenario_excluido"])

print("Cenarios utilizados no treinamento:",
      pacote["cenarios_treinamento"])

print("Registros utilizados no treinamento:",
      pacote["registros_treinamento"])

# ==========================================
# CONTAR VEICULOS POR ROTA
# ==========================================

arvore = ET.parse(ARQUIVO_ROTAS)
raiz = arvore.getroot()

contagem = Counter()

for veiculo in raiz.findall("vehicle"):

    rota = veiculo.get("route")

    if rota:
        contagem[rota] += 1

# ==========================================
# IDENTIFICAR FLUXO DE TRAFEGO
# ==========================================

fluxo = {
    "veiculos_norte_sul": contagem["norte_sul"],
    "veiculos_sul_norte": contagem["sul_norte"],
    "veiculos_leste_oeste": contagem["leste_oeste"],
    "veiculos_oeste_leste": contagem["oeste_leste"]
}

print("\n======================================")
print("FLUXO DE TRAFEGO IDENTIFICADO")
print("======================================")

for direcao, quantidade in fluxo.items():
    print(f"{direcao}: {quantidade} veiculos")

print("Total de veiculos:", sum(fluxo.values()))

# ==========================================
# AVALIAR AS 16 COMBINACOES
# ==========================================

candidatos = []

for verde_norte_leste in TEMPOS_VERDE:

    for verde_sul_oeste in TEMPOS_VERDE:

        entrada = {
            **fluxo,
            "verde_norte_leste": verde_norte_leste,
            "verde_sul_oeste": verde_sul_oeste
        }

        dados_entrada = pd.DataFrame(
            [entrada],
            columns=variaveis
        )

        espera_prevista = modelo.predict(
            dados_entrada
        )[0]

        candidatos.append({
            "verde_norte_leste": verde_norte_leste,
            "verde_sul_oeste": verde_sul_oeste,
            "espera_prevista": espera_prevista
        })

# ==========================================
# CLASSIFICAR PREVISOES
# ==========================================

resultados = pd.DataFrame(candidatos)

resultados = resultados.sort_values(
    by="espera_prevista",
    ascending=True
).reset_index(drop=True)

print("\n======================================")
print("RESULTADOS DAS PREVISOES")
print("======================================")

print(
    resultados.to_string(
        index=False,
        formatters={
            "espera_prevista": lambda valor: f"{valor:.2f} s"
        }
    )
)

# ==========================================
# DECISAO FINAL DA IA
# ==========================================

melhor = resultados.iloc[0]

verde_norte_leste = int(
    melhor["verde_norte_leste"]
)

verde_sul_oeste = int(
    melhor["verde_sul_oeste"]
)

espera_prevista = float(
    melhor["espera_prevista"]
)

print("\n======================================")
print("DECISAO DA INTELIGENCIA ARTIFICIAL")
print("======================================")

print(
    f"Verde Norte/Leste: {verde_norte_leste} segundos"
)

print(
    f"Verde Sul/Oeste: {verde_sul_oeste} segundos"
)

print(
    f"Espera media prevista: {espera_prevista:.2f} segundos"
)

print("\nDecisao concluida.")
