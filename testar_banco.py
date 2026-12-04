
from banco_dados import conectar

# Inserção de um registro temporário
with conectar() as conexao:
    cursor = conexao.cursor()

    cursor.execute("""
        INSERT INTO experimento
        (data_inicio, tipo, cenario, controlador, semente, descricao)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        "2026-12-02 16:00:00",
        "TESTE",
        "Cenário fictício",
        "Controlador de teste",
        123,
        "Registro temporário para validar o SQLite"
    ))

    id_teste = cursor.lastrowid

    cursor.execute(
        "SELECT * FROM experimento WHERE id = ?",
        (id_teste,)
    )

    print("Registro inserido:")
    print(cursor.fetchone())

    # Remoção do registro temporário
    cursor.execute(
        "DELETE FROM experimento WHERE id = ?",
        (id_teste,)
    )

    print("\nRegistro temporário removido.")
