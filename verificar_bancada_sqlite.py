import sqlite3

conexao = sqlite3.connect("semaforo_experimentos.db")

consulta = """
SELECT
    experimento_id,
    COUNT(*) AS total_testes,
    COUNT(distancia_cm) AS leituras_sensor,
    COUNT(tempo_previsto) AS previsoes
FROM teste_bancada
GROUP BY experimento_id
ORDER BY experimento_id DESC;
"""

resultados = conexao.execute(consulta).fetchall()

print("\n=== HISTORICO DOS TESTES DE BANCADA ===")

for linha in resultados:
    print(linha)

if not resultados:
    print("Nenhum teste de bancada encontrado.")

conexao.close()