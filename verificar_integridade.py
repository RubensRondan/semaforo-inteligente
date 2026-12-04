import sqlite3

conexao = sqlite3.connect("semaforo_experimentos.db")

resultado = conexao.execute("""
    SELECT COUNT(*)
    FROM decisao d
    LEFT JOIN experimento e
        ON d.experimento_id = e.id
    WHERE e.id IS NULL;
""").fetchone()

print("Registros sem experimento correspondente:", resultado[0])

conexao.close()