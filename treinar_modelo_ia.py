
import os
import joblib
import pandas as pd

from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

# ==========================================
# CONFIGURACOES
# ==========================================

ARQUIVO_DADOS = "dados_treinamento_ia.csv"
ARQUIVO_MODELO = "modelo_ia_otimizador.joblib"

VARIAVEIS_ENTRADA = [
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
    "verde_norte_leste",
    "verde_sul_oeste"
]

VARIAVEL_ALVO = "espera_media"

# ==========================================
# CARREGAR DADOS
# ==========================================

if not os.path.exists(ARQUIVO_DADOS):
    raise FileNotFoundError(
        f"Arquivo nao encontrado: {ARQUIVO_DADOS}"
    )

dados = pd.read_csv(ARQUIVO_DADOS)

if dados.empty:
    raise ValueError("O arquivo de treinamento esta vazio.")

if dados[VARIAVEIS_ENTRADA + [VARIAVEL_ALVO]].isnull().any().any():
    raise ValueError("Existem valores ausentes nos dados.")

X = dados[VARIAVEIS_ENTRADA]
y = dados[VARIAVEL_ALVO]
grupos = dados["cenario"]

print("====================================")
print("DADOS CARREGADOS")
print("====================================")
print("Registros:", len(dados))
print("Cenarios:", grupos.nunique())
print("Variaveis de entrada:", len(VARIAVEIS_ENTRADA))

# ==========================================
# SEPARAR CENARIOS PARA TESTE
# ==========================================

separador = GroupShuffleSplit(
    n_splits=1,
    test_size=0.25,
    random_state=42
)

indices_treino, indices_teste = next(
    separador.split(X, y, groups=grupos)
)

X_treino = X.iloc[indices_treino]
X_teste = X.iloc[indices_teste]

y_treino = y.iloc[indices_treino]
y_teste = y.iloc[indices_teste]

grupos_treino = set(grupos.iloc[indices_treino])
grupos_teste = set(grupos.iloc[indices_teste])

print("\n====================================")
print("SEPARACAO DOS CENARIOS")
print("====================================")

print("Cenarios para treinamento:", len(grupos_treino))
print("Cenarios para teste:", len(grupos_teste))
print("Registros de treinamento:", len(X_treino))
print("Registros de teste:", len(X_teste))

print("\nCenarios de teste:")
for cenario in sorted(grupos_teste):
    print("-", cenario)

# Garantir que nao houve vazamento entre os grupos
if grupos_treino.intersection(grupos_teste):
    raise ValueError("Vazamento de cenarios entre treino e teste!")

# ==========================================
# TREINAR MODELO PARA AVALIACAO
# ==========================================

modelo_teste = RandomForestRegressor(
    n_estimators=300,
    max_depth=None,
    min_samples_leaf=2,
    random_state=42,
    n_jobs=-1
)

modelo_teste.fit(X_treino, y_treino)

# ==========================================
# AVALIAR MODELO
# ==========================================

previsoes = modelo_teste.predict(X_teste)

mae = mean_absolute_error(y_teste, previsoes)
rmse = mean_squared_error(y_teste, previsoes) ** 0.5
r2 = r2_score(y_teste, previsoes)

print("\n====================================")
print("RESULTADOS DA AVALIACAO")
print("====================================")

print(f"MAE:  {mae:.4f} segundos")
print(f"RMSE: {rmse:.4f} segundos")
print(f"R2:   {r2:.4f}")

# ==========================================
# COMPARAR PREVISOES COM RESULTADOS REAIS
# ==========================================

comparacao = pd.DataFrame({
    "cenario": grupos.iloc[indices_teste].values,
    "espera_real": y_teste.values,
    "espera_prevista": previsoes
})

comparacao["erro_absoluto"] = (
    comparacao["espera_real"] -
    comparacao["espera_prevista"]
).abs()

print("\n====================================")
print("AMOSTRA DE PREVISOES")
print("====================================")

print(comparacao.head(15).to_string(index=False))

# ==========================================
# IMPORTANCIA DAS VARIAVEIS
# ==========================================

importancias = pd.DataFrame({
    "variavel": VARIAVEIS_ENTRADA,
    "importancia": modelo_teste.feature_importances_
})

importancias = importancias.sort_values(
    by="importancia",
    ascending=False
)

print("\n====================================")
print("IMPORTANCIA DAS VARIAVEIS")
print("====================================")

print(importancias.to_string(index=False))

# ==========================================
# TREINAR MODELO DEFINITIVO
# ==========================================

modelo_final = RandomForestRegressor(
    n_estimators=300,
    max_depth=None,
    min_samples_leaf=2,
    random_state=42,
    n_jobs=-1
)

modelo_final.fit(X, y)

# ==========================================
# SALVAR MODELO E INFORMACOES
# ==========================================

pacote_modelo = {
    "modelo": modelo_final,
    "variaveis_entrada": VARIAVEIS_ENTRADA,
    "variavel_alvo": VARIAVEL_ALVO,
    "algoritmo": "RandomForestRegressor",
    "registros_treinamento": len(dados),
    "cenarios_treinamento": grupos.nunique(),
    "mae_teste": mae,
    "rmse_teste": rmse,
    "r2_teste": r2,
    "semente": 42
}

joblib.dump(pacote_modelo, ARQUIVO_MODELO)

print("\n====================================")
print("TREINAMENTO CONCLUIDO")
print("====================================")

print("Modelo salvo em:", ARQUIVO_MODELO)
print("Registros utilizados no modelo final:", len(X))
print("Cenarios utilizados:", grupos.nunique())
