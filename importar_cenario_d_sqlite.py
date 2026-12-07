
import csv
import sqlite3
from pathlib import Path

import banco_dados


# ============================================================
# CONFIGURACOES
# ============================================================

PASTA = Path(__file__).resolve().parent

ARQUIVO_CSV = PASTA / "resultados_controlador_cenario_d.csv"
ARQUIVO_BANCO = PASTA / "semaforo_experimentos.db"

CENARIO = "D_dia_tipico"
CONTROLADOR = "RandomForest"
SEMENTE = 42

MARCADOR_IMPORTACAO = (
    "IMPORT_CSV:resultados_controlador_cenario_d.csv"
)


# ============================================================
# CONVERSAO DE VALORES
# ============================================================

def converter_inteiro(valor):

    if valor is None or str(valor).strip() == "":
        return None

    return int(float(valor))


def converter_decimal(valor):

    if valor is None or str(valor).strip() == "":
        return None

    return float(valor)


# ============================================================
# VALIDACAO DO CSV
# ============================================================

def validar_csv(caminho):

    if not caminho.exists():
        raise FileNotFoundError(
            f"CSV nao encontrado: {caminho}"
        )

    with caminho.open(
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as arquivo:

        leitor = csv.DictReader(arquivo)

        colunas_obrigatorias = {
            "timestamp",
            "cenario",
            "tempo_sumo_s",
            "hora_representada",
            "fase_decisao",
            "veiculos_norte_sul",
            "veiculos_sul_norte",
            "veiculos_leste_oeste",
            "veiculos_oeste_leste",
            "verde_norte_leste_s",
            "verde_sul_oeste_s",
            "espera_media_prevista_s",
            "combinacoes_avaliadas",
            "veiculos_inseridos_total",
            "modelo",
            "origem_dados",
        }

        colunas_existentes = set(leitor.fieldnames or [])

        colunas_faltantes = (
            colunas_obrigatorias - colunas_existentes
        )

        if colunas_faltantes:

            raise ValueError(
                "O CSV nao possui todas as colunas esperadas:\n"
                + ", ".join(sorted(colunas_faltantes))
            )

        registros = list(leitor)

    if not registros:
        raise ValueError(
            "O CSV nao possui registros para importar."
        )

    print("\nVALIDACAO DO CSV")
    print("----------------")
    print(f"Arquivo: {caminho.name}")
    print(f"Registros encontrados: {len(registros)}")
    print("Cabecalho validado com sucesso.")

    return registros


# ============================================================
# CRIACAO DA TABELA ESPECIFICA DO CENARIO D
# ============================================================

def criar_tabela_cenario_d(conexao):

    conexao.execute("""
        CREATE TABLE IF NOT EXISTS decisao_cenario_d (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            experimento_id INTEGER NOT NULL,

            timestamp_registro TEXT NOT NULL,

            tempo_sumo REAL NOT NULL,

            hora_representada TEXT,

            fase INTEGER,

            veiculos_norte_sul INTEGER,

            veiculos_sul_norte INTEGER,

            veiculos_leste_oeste INTEGER,

            veiculos_oeste_leste INTEGER,

            verde_norte_leste REAL,

            verde_sul_oeste REAL,

            espera_prevista REAL,

            combinacoes_avaliadas INTEGER,

            total_inseridos INTEGER,

            modelo TEXT,

            origem_dados TEXT,

            FOREIGN KEY (experimento_id)
                REFERENCES experimento(id),

            UNIQUE (experimento_id, tempo_sumo)
        )
    """)

    print("\nTabela decisao_cenario_d verificada.")


# ============================================================
# IDENTIFICACAO DO EXPERIMENTO
# ============================================================

def obter_experimento(conexao, registros):

    cursor = conexao.cursor()

    # Procura experimento anteriormente criado por este importador.
    cursor.execute("""
        SELECT id
        FROM experimento
        WHERE descricao LIKE ?
        ORDER BY id
        LIMIT 1
    """, (
        MARCADOR_IMPORTACAO + "%",
    ))

    encontrado = cursor.fetchone()

    if encontrado:

        experimento_id = encontrado[0]

        print(
            "\nExperimento existente localizado."
        )

        print(
            f"ID do experimento: {experimento_id}"
        )

        return experimento_id

    # Se ainda nao existir, cria um novo experimento.
    primeiro_registro = registros[0]

    data_inicio = primeiro_registro["timestamp"]

    descricao = (
        MARCADOR_IMPORTACAO
        + " | Simulacao SUMO com controle Random Forest"
        + " | Janela de contagem de 600 segundos"
        + " | Semente 42"
    )

    cursor.execute("""
        INSERT INTO experimento (
            data_inicio,
            tipo,
            cenario,
            controlador,
            semente,
            descricao
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        data_inicio,
        "simulacao_sumo",
        CENARIO,
        CONTROLADOR,
        SEMENTE,
        descricao
    ))

    experimento_id = cursor.lastrowid

    print("\nNovo experimento cadastrado.")
    print(f"ID do experimento: {experimento_id}")

    return experimento_id


# ============================================================
# IMPORTACAO DOS REGISTROS
# ============================================================

def importar_registros(
    conexao,
    experimento_id,
    registros
):

    inseridos = 0
    ignorados = 0

    for linha in registros:

        # Verifica se o registro pertence ao cenario esperado.
        if linha["cenario"] != CENARIO:

            raise ValueError(
                "Foi encontrado um registro de outro cenario: "
                + str(linha["cenario"])
            )

        cursor = conexao.execute("""
            INSERT INTO decisao_cenario_d (

                experimento_id,

                timestamp_registro,

                tempo_sumo,

                hora_representada,

                fase,

                veiculos_norte_sul,

                veiculos_sul_norte,

                veiculos_leste_oeste,

                veiculos_oeste_leste,

                verde_norte_leste,

                verde_sul_oeste,

                espera_prevista,

                combinacoes_avaliadas,

                total_inseridos,

                modelo,

                origem_dados
            )

            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?
            )

            ON CONFLICT (
                experimento_id,
                tempo_sumo
            )
            DO NOTHING

        """, (

            experimento_id,

            linha["timestamp"],

            converter_decimal(
                linha["tempo_sumo_s"]
            ),

            linha["hora_representada"],

            converter_inteiro(
                linha["fase_decisao"]
            ),

            converter_inteiro(
                linha["veiculos_norte_sul"]
            ),

            converter_inteiro(
                linha["veiculos_sul_norte"]
            ),

            converter_inteiro(
                linha["veiculos_leste_oeste"]
            ),

            converter_inteiro(
                linha["veiculos_oeste_leste"]
            ),

            converter_decimal(
                linha["verde_norte_leste_s"]
            ),

            converter_decimal(
                linha["verde_sul_oeste_s"]
            ),

            converter_decimal(
                linha["espera_media_prevista_s"]
            ),

            converter_inteiro(
                linha["combinacoes_avaliadas"]
            ),

            converter_inteiro(
                linha["veiculos_inseridos_total"]
            ),

            linha["modelo"],

            linha["origem_dados"]

        ))

        if cursor.rowcount == 1:
            inseridos += 1

        else:
            ignorados += 1

    return inseridos, ignorados


# ============================================================
# CONFERENCIA DOS DADOS IMPORTADOS
# ============================================================

def conferir(conexao, experimento_id):

    cursor = conexao.cursor()

    cursor.execute("""
        SELECT
            COUNT(*),

            MIN(tempo_sumo),

            MAX(tempo_sumo),

            MAX(total_inseridos),

            AVG(espera_prevista)

        FROM decisao_cenario_d

        WHERE experimento_id = ?
    """, (
        experimento_id,
    ))

    resultado = cursor.fetchone()

    total = resultado[0]
    primeiro_tempo = resultado[1]
    ultimo_tempo = resultado[2]
    total_veiculos = resultado[3]
    media_prevista = resultado[4]

    print("\n========================================")
    print("CONFERENCIA DO BANCO SQLITE")
    print("========================================")

    print(f"Experimento ID: {experimento_id}")

    print(f"Registros armazenados: {total}")

    print(f"Primeiro tempo SUMO: {primeiro_tempo}")

    print(f"Ultimo tempo SUMO: {ultimo_tempo}")

    print(
        "Veiculos inseridos no ultimo registro:",
        total_veiculos
    )

    if media_prevista is not None:

        print(
            "Media das esperas previstas: "
            f"{media_prevista:.4f} segundos"
        )

    print("========================================")


# ============================================================
# RESUMO GERAL DO BANCO
# ============================================================

def mostrar_resumo_banco(conexao):

    cursor = conexao.cursor()

    cursor.execute("""
        SELECT COUNT(*)
        FROM experimento
    """)

    total_experimentos = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*)
        FROM decisao_cenario_d
    """)

    total_decisoes = cursor.fetchone()[0]

    print("\nRESUMO GERAL DO BANCO")
    print("---------------------")

    print(
        f"Experimentos cadastrados: {total_experimentos}"
    )

    print(
        f"Decisoes do cenario D: {total_decisoes}"
    )

    print(
        f"Banco utilizado: {ARQUIVO_BANCO.name}"
    )


# ============================================================
# EXECUCAO PRINCIPAL
# ============================================================

def main():

    print("\n========================================")
    print("IMPORTACAO EXPERIMENTAL - CENARIO D")
    print("RANDOM FOREST + SUMO + SQLITE")
    print("========================================")

    # 1. Validar o CSV antes de qualquer importacao.
    registros = validar_csv(ARQUIVO_CSV)

    # 2. Reaproveitar a estrutura existente do projeto.
    banco_dados.criar_banco()

    # 3. Abrir o banco SQLite.
    with sqlite3.connect(ARQUIVO_BANCO) as conexao:

        conexao.execute(
            "PRAGMA foreign_keys = ON"
        )

        # 4. Criar a tabela especifica do cenario D.
        criar_tabela_cenario_d(conexao)

        # 5. Identificar ou cadastrar o experimento.
        experimento_id = obter_experimento(
            conexao,
            registros
        )

        # 6. Importar os registros do CSV.
        inseridos, ignorados = importar_registros(
            conexao,
            experimento_id,
            registros
        )

        # 7. Confirmar as alteracoes.
        conexao.commit()

        # 8. Conferir os registros armazenados.
        conferir(
            conexao,
            experimento_id
        )

        # 9. Mostrar resumo do banco.
        mostrar_resumo_banco(conexao)

    print("\n========================================")
    print("IMPORTACAO FINALIZADA")
    print("========================================")

    print(
        f"Novos registros importados: {inseridos}"
    )

    print(
        f"Registros ja existentes ignorados: {ignorados}"
    )

    print(
        f"Experimento associado: {experimento_id}"
    )

    print(
        f"Arquivo SQLite: {ARQUIVO_BANCO}"
    )

    print("========================================")


if __name__ == "__main__":

    main()
