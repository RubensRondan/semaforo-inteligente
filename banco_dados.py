
import sqlite3
from pathlib import Path

# ==========================================
# CONFIGURACOES DO BANCO
# ==========================================

PASTA_PROJETO = Path(__file__).resolve().parent
CAMINHO_BANCO = PASTA_PROJETO / "semaforo_experimentos.db"


# ==========================================
# CONEXAO
# ==========================================

def conectar():
    conexao = sqlite3.connect(CAMINHO_BANCO)
    conexao.execute("PRAGMA foreign_keys = ON")
    return conexao


# ==========================================
# MIGRACAO SEGURA DE COLUNAS
# ==========================================

def adicionar_colunas_se_necessario(cursor, tabela, colunas):

    cursor.execute(f"PRAGMA table_info({tabela})")
    existentes = {
        coluna[1] for coluna in cursor.fetchall()
    }

    for nome, tipo in colunas.items():

        if nome not in existentes:
            cursor.execute(
                f"ALTER TABLE {tabela} ADD COLUMN {nome} {tipo}"
            )

            print(f"Coluna adicionada: {tabela}.{nome}")


# ==========================================
# CRIACAO E ATUALIZACAO DO BANCO
# ==========================================

def criar_banco():

    with conectar() as conexao:

        cursor = conexao.cursor()

        # --------------------------------------
        # TABELA DE EXPERIMENTOS
        # --------------------------------------

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS experimento (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data_inicio TEXT NOT NULL,
                tipo TEXT NOT NULL,
                cenario TEXT,
                controlador TEXT,
                semente INTEGER,
                descricao TEXT
            )
        """)

        # --------------------------------------
        # TABELA DE DECISOES
        # --------------------------------------

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS decisao (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                experimento_id INTEGER NOT NULL,
                instante TEXT NOT NULL,

                veiculos INTEGER,
                fila INTEGER,
                velocidade_media REAL,

                verde_previsto REAL NOT NULL,

                via TEXT,

                veiculos_norte_sul INTEGER,
                veiculos_sul_norte INTEGER,
                veiculos_leste_oeste INTEGER,
                veiculos_oeste_leste INTEGER,

                verde_norte_leste REAL,
                verde_sul_oeste REAL,

                espera_media_prevista REAL,
                origem_dados TEXT,
                tempo_processamento_ms REAL,

                FOREIGN KEY (experimento_id)
                    REFERENCES experimento(id)
            )
        """)

        # --------------------------------------
        # TABELA DE RESULTADOS CONSOLIDADOS
        # --------------------------------------

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS resultado (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                experimento_id INTEGER NOT NULL UNIQUE,
                espera_media REAL,
                fila_media REAL,
                vazao REAL,
                tempo_viagem REAL,

                FOREIGN KEY (experimento_id)
                    REFERENCES experimento(id)
            )
        """)

        # --------------------------------------
        # TABELA DE TESTES DA BANCADA
        # --------------------------------------

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS teste_bancada (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                experimento_id INTEGER,
                data_hora TEXT NOT NULL,
                caso TEXT,

                distancia_cm REAL,
                veiculos INTEGER,
                fila INTEGER,
                velocidade_media REAL,

                tempo_previsto REAL,
                tempo_recebido REAL,
                led_aplicou INTEGER,
                observacao TEXT,

                veiculos_norte_sul INTEGER,
                veiculos_sul_norte INTEGER,
                veiculos_leste_oeste INTEGER,
                veiculos_oeste_leste INTEGER,

                verde_norte_leste REAL,
                verde_sul_oeste REAL,

                espera_media_prevista REAL,
                origem_dados TEXT,
                tempo_processamento_ms REAL,

                FOREIGN KEY (experimento_id)
                    REFERENCES experimento(id)
            )
        """)

        # ======================================
        # ATUALIZAR BANCOS ANTIGOS
        # ======================================

        # Mantém a coluna via que já existia
        adicionar_colunas_se_necessario(
            cursor,
            "decisao",
            {
                "via": "TEXT"
            }
        )

        # Novos campos da decisão da IA
        adicionar_colunas_se_necessario(
            cursor,
            "decisao",
            {
                "veiculos_norte_sul": "INTEGER",
                "veiculos_sul_norte": "INTEGER",
                "veiculos_leste_oeste": "INTEGER",
                "veiculos_oeste_leste": "INTEGER",
                "verde_norte_leste": "REAL",
                "verde_sul_oeste": "REAL",
                "espera_media_prevista": "REAL",
                "origem_dados": "TEXT",
                "tempo_processamento_ms": "REAL"
            }
        )

        # Novos campos dos testes físicos
        adicionar_colunas_se_necessario(
            cursor,
            "teste_bancada",
            {
                "veiculos_norte_sul": "INTEGER",
                "veiculos_sul_norte": "INTEGER",
                "veiculos_leste_oeste": "INTEGER",
                "veiculos_oeste_leste": "INTEGER",
                "verde_norte_leste": "REAL",
                "verde_sul_oeste": "REAL",
                "espera_media_prevista": "REAL",
                "origem_dados": "TEXT",
                "tempo_processamento_ms": "REAL"
            }
        )

        conexao.commit()

    print("Banco SQLite criado/atualizado com sucesso!")
    print(f"Localização: {CAMINHO_BANCO}")


# ==========================================
# VERIFICAR ESTRUTURA
# ==========================================

def verificar_tabelas():

    with conectar() as conexao:

        cursor = conexao.cursor()

        cursor.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """)

        tabelas = cursor.fetchall()

        print("\nTabelas encontradas no banco:")

        for tabela in tabelas:
            print("-", tabela[0])

        for tabela in ["decisao", "teste_bancada"]:

            cursor.execute(
                f"PRAGMA table_info({tabela})"
            )

            colunas = cursor.fetchall()

            print(f"\nColunas da tabela {tabela}:")

            for coluna in colunas:
                print("-", coluna[1])


# ==========================================
# EXECUCAO DIRETA
# ==========================================

if __name__ == "__main__":

    criar_banco()
    verificar_tabelas()
