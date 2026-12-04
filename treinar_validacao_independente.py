
import os
import pandas as pd
import joblib

from sklearn.ensemble import RandomForestRegressor

# ==========================================
# CONFIGURACOES
# ==========================================

ARQUIVO_DADOS = "dados_treinamento_ia.csv"

# Cenario que sera reservado para validacao
CENARIO_EXCLUIDO = "moderado_norte_prioritario"

# Arquivo exclusivo deste modelo de validacao
ARQUIVO_MODELO = "modelo_validacao_moderado_norte_prioritario.joblib"

VARIAVEIS = [
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
    "verde_norte_leste",
    "verde_sul_oeste"
]

ALVO = "espera_media"

# ==========================================
# VERIFICAR ARQUIVO
# ==========================================

if not os.path.exists(ARQUIVO_DADOS):
    raise FileNotFoundError(
        f"Arquivo nao encontrado: {ARQUIVO_DADOS}"
    )

# ==========================================
# CARREGAR DADOS
# ==========================================

dados = pd.read_csv(ARQUIVO_DADOS)

if dados.empty:
    raise ValueError("O arquivo de treinamento esta vazio.")

colunas_necessarias = [
    "cenario",
    *VARIAVEIS,
    ALVO
]

for coluna in colunas_necessarias:
    if coluna not in dados.columns:
        raise ValueError(
            f"Coluna obrigatoria ausente: {coluna}"
        )

if dados[colunas_necessarias].isnull().any().any():
    raise ValueError("Existem valores ausentes nos dados.")

print("======================================")
print("CARREGAMENTO DOS DADOS")
print("======================================")

print("Registros totais:", len(dados))
print("Cenarios totais:", dados["cenario"].nunique())

# ==========================================
# SEPARAR CENARIO DE VALIDACAO
# ==========================================

treinamento = dados[
    dados["cenario"] != CENARIO_EXCLUIDO
].copy()

validacao = dados[
    dados["cenario"] == CENARIO_EXCLUIDO
].copy()

if validacao.empty:
    raise ValueError(
        f"Cenario nao encontrado: {CENARIO_EXCLUIDO}"
    )

# ==========================================
# CONFERIR SEPARACAO
# ==========================================

if len(treinamento) != 240:
    raise ValueError(
        f"Esperados 240 registros para treinamento. "
        f"Encontrados: {len(treinamento)}"
    )

if len(validacao) != 16:
    raise ValueError(
        f"Esperados 16 registros para validacao. "
        f"Encontrados: {len(validacao)}"
    )

if treinamento["cenario"].nunique() != 15:
    raise ValueError(
        "Esperados 15 cenarios no treinamento."
    )

if CENARIO_EXCLUIDO in treinamento["cenario"].unique():
    raise ValueError(
        "Erro: o cenario reservado entrou no treinamento."
    )

print("\n======================================")
print("SEPARACAO DOS DADOS")
print("======================================")

print("Cenario reservado:", CENARIO_EXCLUIDO)
print("Cenarios para treinamento:",
      treinamento["cenario"].nunique())

print("Registros para treinamento:", len(treinamento))
print("Registros reservados:", len(validacao))

# ==========================================
# PREPARAR ENTRADAS E ALVO
# ==========================================

X_treino = treinamento[VARIAVEIS]
y_treino = treinamento[ALVO]

# Os dados de validacao ficam separados.
# Nao serao utilizados para ajustar o modelo.

# ==========================================
# TREINAR RANDOM FOREST
# ==========================================

print("\n======================================")
print("TREINAMENTO DO RANDOM FOREST")
print("======================================")

modelo = RandomForestRegressor(
    n_estimators=300,
    max_depth=None,
    min_samples_leaf=2,
    random_state=42,
    n_jobs=-1
)

modelo.fit(X_treino, y_treino)

print("Treinamento concluido.")

# ==========================================
# IMPORTANCIA DAS VARIAVEIS
# ==========================================

importancias = pd.DataFrame({
    "variavel": VARIAVEIS,
    "importancia": modelo.feature_importances_
})

importancias = importancias.sort_values(
    by="importancia",
    ascending=False
)

print("\n======================================")
print("IMPORTANCIA DAS VARIAVEIS")
print("======================================")

print(importancias.to_string(index=False))

# ==========================================
# SALVAR MODELO
# ==========================================

pacote_modelo = {
    "modelo": modelo,
    "variaveis_entrada": VARIAVEIS,
    "variavel_alvo": ALVO,
    "cenario_excluido": CENARIO_EXCLUIDO,
    "registros_treinamento": len(treinamento),
    "cenarios_treinamento": treinamento["cenario"].nunique(),
    "algoritmo": "RandomForestRegressor",
    "semente": 42
}

joblib.dump(
    pacote_modelo,
    ARQUIVO_MODELO
)

# ==========================================
# RELATORIO FINAL
# ==========================================

print("\n======================================")
print("VALIDACAO INDEPENDENTE PREPARADA")
print("======================================")

print("Algoritmo: RandomForestRegressor")
print("Cenario excluido:", CENARIO_EXCLUIDO)
print("Cenarios utilizados:", treinamento["cenario"].nunique())
print("Registros utilizados:", len(treinamento))
print("Registros reservados:", len(validacao))

print("\nModelo salvo em:")
print(ARQUIVO_MODELO)

print("\nO cenario reservado nao participou do treinamento.")
