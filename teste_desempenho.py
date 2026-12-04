
import sqlite3
import time
from pathlib import Path

BANCO = Path(__file__).resolve().parent / "semaforo_experimentos.db"

conexao = sqlite3.connect(BANCO)
cursor = conexao.cursor()

# Identifica um experimento existente
cursor.execute("SELECT id FROM experimento ORDER BY id DESC LIMIT 1")
experimento = cursor.fetchone()

if experimento is None:
    raise RuntimeError("Nenhum experimento encontrado.")

experimento_id = experimento[0]

# Teste de inserção
inicio = time.perf_counter()

for i in range(100):
    cursor.execute("""
        INSERT INTO decisao
        (experimento_id, instante, veiculos, fila,
         velocidade_media, verde_previsto)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        experimento_id,
        f"TESTE_DESEMPENHO_{i}",
        3,
        2,
        3.0,
        9.0
    ))

conexao.commit()
tempo_insercao = (time.perf_counter() - inicio) * 1000

# Teste de consulta
inicio = time.perf_counter()

cursor.execute("""
    SELECT COUNT(*), AVG(verde_previsto)
    FROM decisao
    WHERE experimento_id = ?
""", (experimento_id,))

resultado = cursor.fetchone()
tempo_consulta = (time.perf_counter() - inicio) * 1000

print("RESULTADOS DO TESTE")
print(f"Registros inseridos: 100")
print(f"Tempo total de inserção: {tempo_insercao:.3f} ms")
print(f"Tempo médio por inserção: {tempo_insercao / 100:.3f} ms")
print(f"Tempo da consulta: {tempo_consulta:.3f} ms")
print(f"Total de registros consultados: {resultado[0]}")
print(f"Tempo verde médio: {resultado[1]:.2f} s")

conexao.close()
