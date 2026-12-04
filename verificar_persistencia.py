
import sqlite3
from pathlib import Path

banco = Path(__file__).resolve().parent / "semaforo_experimentos.db"

conexao = sqlite3.connect(banco)

resultado = conexao.execute("""
    SELECT COUNT(*)
    FROM decisao
    WHERE instante LIKE 'TESTE_DESEMPENHO_%'
""").fetchone()

print("Registros preservados:", resultado[0])

conexao.close()
