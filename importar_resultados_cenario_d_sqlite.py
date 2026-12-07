# -*- coding: utf-8 -*-
"""
Importa os 12 resultados reais do cenário D para o SQLite.

- Reutiliza o experimento RF da semente 42 criado na importação das decisões,
  quando encontra a descrição IMPORT_CSV:resultados_controlador_cenario_d.csv.
- Cria um experimento separado para cada outra combinação controlador/semente.
- Preenche a tabela existente `resultado` com as métricas compatíveis.
- Cria `resultado_detalhado_cenario_d` para preservar todas as métricas originais.
- É seguro executar novamente: não duplica experimentos nem resultados.
"""

import csv
import sqlite3
from pathlib import Path

import banco_dados


PASTA = Path(__file__).resolve().parent
BANCO = PASTA / "semaforo_experimentos.db"

CSV_FIXO = PASTA / "metricas_reais_cenario_d_controle_fixo.csv"
CSV_RF = PASTA / "metricas_reais_cenario_d_random_forest.csv"

CENARIO = "D_dia_tipico"
DURACAO_ESPERADA = 5400.0
SEMENTES_ESPERADAS = {42, 101, 202, 303, 404, 505}

MARCADOR_RF_42 = "IMPORT_CSV:resultados_controlador_cenario_d.csv"
MARCADOR_NOVO = "IMPORT_METRICAS_REAIS_CENARIO_D"


def ler_csv(caminho, controlador_esperado):
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {caminho}")

    with caminho.open("r", newline="", encoding="utf-8-sig") as f:
        leitor = csv.DictReader(f)
        linhas = list(leitor)

    if not linhas:
        raise ValueError(f"O CSV está vazio: {caminho.name}")

    obrigatorias = {
        "timestamp_execucao",
        "tempo_final_s",
        "veiculos_inseridos",
        "veiculos_chegaram",
        "veiculos_pendentes",
        "espera_total_s",
        "espera_media_real_s",
        "fila_media_veiculos",
        "tempo_viagem_medio_s",
        "veiculos_com_tempo_viagem_medido",
        "cenario",
        "controlador",
        "semente",
    }

    faltantes = obrigatorias - set(leitor.fieldnames or [])
    if faltantes:
        raise ValueError(
            f"{caminho.name}: faltam colunas: {', '.join(sorted(faltantes))}"
        )

    for linha in linhas:
        if linha["cenario"] != CENARIO:
            raise ValueError(
                f"Cenário inesperado em {caminho.name}: {linha['cenario']}"
            )
        if linha["controlador"].strip().lower() != controlador_esperado.lower():
            raise ValueError(
                f"Controlador inesperado em {caminho.name}: {linha['controlador']}"
            )
        if float(linha["tempo_final_s"]) != DURACAO_ESPERADA:
            raise ValueError(
                f"Execução não terminou em {DURACAO_ESPERADA}s: "
                f"semente {linha['semente']}"
            )

    return linhas


def validar_conjunto(linhas_fixo, linhas_rf):
    fixo = {int(x["semente"]): x for x in linhas_fixo}
    rf = {int(x["semente"]): x for x in linhas_rf}

    if len(fixo) != len(linhas_fixo):
        raise ValueError("Há sementes duplicadas no CSV do controle fixo.")
    if len(rf) != len(linhas_rf):
        raise ValueError("Há sementes duplicadas no CSV do Random Forest.")

    if set(fixo) != SEMENTES_ESPERADAS:
        raise ValueError(
            f"Sementes do controle fixo incorretas: {sorted(fixo)}"
        )
    if set(rf) != SEMENTES_ESPERADAS:
        raise ValueError(
            f"Sementes do Random Forest incorretas: {sorted(rf)}"
        )

    for semente in sorted(SEMENTES_ESPERADAS):
        a = int(fixo[semente]["veiculos_inseridos"])
        b = int(rf[semente]["veiculos_inseridos"])
        if a != b:
            raise ValueError(
                f"Demanda diferente na semente {semente}: fixo={a}, RF={b}"
            )

    return fixo, rf


def colunas_tabela(conexao, tabela):
    return {
        linha[1]
        for linha in conexao.execute(f"PRAGMA table_info({tabela})").fetchall()
    }


def criar_tabela_detalhada(conexao):
    conexao.execute("""
        CREATE TABLE IF NOT EXISTS resultado_detalhado_cenario_d (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            experimento_id INTEGER NOT NULL UNIQUE,
            timestamp_execucao TEXT NOT NULL,
            cenario TEXT NOT NULL,
            controlador TEXT NOT NULL,
            semente INTEGER NOT NULL,
            tempo_final_s REAL NOT NULL,
            veiculos_inseridos INTEGER NOT NULL,
            veiculos_chegaram INTEGER NOT NULL,
            veiculos_pendentes INTEGER NOT NULL,
            espera_total_s REAL NOT NULL,
            espera_media_real_s REAL NOT NULL,
            fila_media_veiculos REAL NOT NULL,
            tempo_viagem_medio_s REAL NOT NULL,
            veiculos_com_tempo_viagem_medido INTEGER NOT NULL,
            modelo TEXT,
            decisoes_random_forest INTEGER,
            tempos_verdes_candidatos TEXT,
            verde_norte_leste_s REAL,
            verde_sul_oeste_s REAL,
            aplicacoes_de_tempo_verde INTEGER,
            FOREIGN KEY (experimento_id) REFERENCES experimento(id)
        )
    """)


def buscar_experimento(conexao, controlador, semente, timestamp_execucao):
    # Caso especial: preservar o experimento que já possui as 77 decisões RF.
    if controlador == "RandomForest" and semente == 42:
        encontrado = conexao.execute(
            """
            SELECT id FROM experimento
            WHERE descricao LIKE ?
            ORDER BY id LIMIT 1
            """,
            (MARCADOR_RF_42 + "%",),
        ).fetchone()
        if encontrado:
            return encontrado[0]

    marcador = f"{MARCADOR_NOVO}|{controlador}|seed={semente}"
    encontrado = conexao.execute(
        "SELECT id FROM experimento WHERE descricao = ? LIMIT 1",
        (marcador,),
    ).fetchone()
    if encontrado:
        return encontrado[0]

    colunas = colunas_tabela(conexao, "experimento")
    campos = []
    valores = []

    dados = {
        "data_inicio": timestamp_execucao,
        "tipo": "simulacao_sumo",
        "cenario": CENARIO,
        "controlador": controlador,
        "semente": semente,
        "descricao": marcador,
    }

    for campo, valor in dados.items():
        if campo in colunas:
            campos.append(campo)
            valores.append(valor)

    if "descricao" not in campos:
        raise RuntimeError(
            "A tabela experimento não possui a coluna descricao; "
            "não é possível identificar importações repetidas com segurança."
        )

    placeholders = ", ".join(["?"] * len(campos))
    sql = (
        f"INSERT INTO experimento ({', '.join(campos)}) "
        f"VALUES ({placeholders})"
    )
    cursor = conexao.execute(sql, valores)
    return cursor.lastrowid


def inserir_resultado_padrao(conexao, experimento_id, linha):
    colunas = colunas_tabela(conexao, "resultado")

    # Mapeamento para o esquema existente do projeto.
    # vazao = veículos que chegaram por hora simulada (5400s = 1,5h).
    dados = {
        "experimento_id": experimento_id,
        "espera_media": float(linha["espera_media_real_s"]),
        "fila_media": float(linha["fila_media_veiculos"]),
        "vazao": int(linha["veiculos_chegaram"]) / (DURACAO_ESPERADA / 3600.0),
        "tempo_viagem": float(linha["tempo_viagem_medio_s"]),
    }

    campos = [c for c in dados if c in colunas]
    obrigatorios = {"experimento_id", "espera_media", "fila_media", "vazao", "tempo_viagem"}
    if not obrigatorios.issubset(set(campos)):
        faltam = obrigatorios - set(campos)
        raise RuntimeError(
            "A tabela resultado não tem o esquema esperado. "
            f"Colunas ausentes: {', '.join(sorted(faltam))}"
        )

    existente = conexao.execute(
        "SELECT id FROM resultado WHERE experimento_id = ?",
        (experimento_id,),
    ).fetchone()
    if existente:
        return "já existente"

    placeholders = ", ".join(["?"] * len(campos))
    sql = (
        f"INSERT INTO resultado ({', '.join(campos)}) "
        f"VALUES ({placeholders})"
    )
    conexao.execute(sql, [dados[c] for c in campos])
    return "inserido"


def inserir_detalhado(conexao, experimento_id, linha):
    existente = conexao.execute(
        "SELECT id FROM resultado_detalhado_cenario_d WHERE experimento_id = ?",
        (experimento_id,),
    ).fetchone()
    if existente:
        return "já existente"

    dados = {
        "experimento_id": experimento_id,
        "timestamp_execucao": linha["timestamp_execucao"],
        "cenario": linha["cenario"],
        "controlador": linha["controlador"],
        "semente": int(linha["semente"]),
        "tempo_final_s": float(linha["tempo_final_s"]),
        "veiculos_inseridos": int(linha["veiculos_inseridos"]),
        "veiculos_chegaram": int(linha["veiculos_chegaram"]),
        "veiculos_pendentes": int(linha["veiculos_pendentes"]),
        "espera_total_s": float(linha["espera_total_s"]),
        "espera_media_real_s": float(linha["espera_media_real_s"]),
        "fila_media_veiculos": float(linha["fila_media_veiculos"]),
        "tempo_viagem_medio_s": float(linha["tempo_viagem_medio_s"]),
        "veiculos_com_tempo_viagem_medido": int(
            linha["veiculos_com_tempo_viagem_medido"]
        ),
        "modelo": linha.get("modelo") or None,
        "decisoes_random_forest": (
            int(linha["decisoes_random_forest"])
            if linha.get("decisoes_random_forest") else None
        ),
        "tempos_verdes_candidatos": linha.get("tempos_verdes_candidatos") or None,
        "verde_norte_leste_s": (
            float(linha["verde_norte_leste_s"])
            if linha.get("verde_norte_leste_s") else None
        ),
        "verde_sul_oeste_s": (
            float(linha["verde_sul_oeste_s"])
            if linha.get("verde_sul_oeste_s") else None
        ),
        "aplicacoes_de_tempo_verde": (
            int(linha["aplicacoes_de_tempo_verde"])
            if linha.get("aplicacoes_de_tempo_verde") else None
        ),
    }

    campos = list(dados)
    placeholders = ", ".join(["?"] * len(campos))
    conexao.execute(
        f"INSERT INTO resultado_detalhado_cenario_d "
        f"({', '.join(campos)}) VALUES ({placeholders})",
        [dados[c] for c in campos],
    )
    return "inserido"


def main():
    print("=" * 66)
    print("REGISTRO DOS RESULTADOS REAIS - CENÁRIO D")
    print("=" * 66)

    linhas_fixo = ler_csv(CSV_FIXO, "Fixo")
    linhas_rf = ler_csv(CSV_RF, "RandomForest")
    fixo, rf = validar_conjunto(linhas_fixo, linhas_rf)

    print(f"CSV controle fixo: {len(linhas_fixo)} registros")
    print(f"CSV Random Forest: {len(linhas_rf)} registros")
    print(f"Sementes pareadas: {sorted(SEMENTES_ESPERADAS)}")
    print("Validação de duração e demanda: OK")

    # Usa a função oficial do projeto para garantir a criação/atualização
    # das tabelas originais, sem apagar o banco existente.
    banco_dados.criar_banco()

    totais = {"experimentos_reutilizados_ou_criados": 0,
              "resultados_inseridos": 0,
              "detalhados_inseridos": 0,
              "linhas_ja_existentes": 0}

    with sqlite3.connect(BANCO) as conexao:
        conexao.execute("PRAGMA foreign_keys = ON")
        criar_tabela_detalhada(conexao)

        for controlador, conjunto in (
            ("Fixo_42_42", fixo),
            ("RandomForest", rf),
        ):
            for semente in sorted(SEMENTES_ESPERADAS):
                linha = conjunto[semente]
                experimento_id = buscar_experimento(
                    conexao, controlador, semente, linha["timestamp_execucao"]
                )
                totais["experimentos_reutilizados_ou_criados"] += 1

                status_padrao = inserir_resultado_padrao(
                    conexao, experimento_id, linha
                )
                status_detalhado = inserir_detalhado(
                    conexao, experimento_id, linha
                )

                if status_padrao == "inserido":
                    totais["resultados_inseridos"] += 1
                if status_detalhado == "inserido":
                    totais["detalhados_inseridos"] += 1
                if status_padrao == "já existente" and status_detalhado == "já existente":
                    totais["linhas_ja_existentes"] += 1

                print(
                    f"{controlador:14} | semente {semente:3} | "
                    f"experimento {experimento_id:>4} | "
                    f"resultado {status_padrao} | detalhado {status_detalhado}"
                )

        conexao.commit()

        print("\nCONFERÊNCIA FINAL")
        print("-----------------")
        for tabela in (
            "experimento",
            "resultado",
            "resultado_detalhado_cenario_d",
            "decisao_cenario_d",
        ):
            existe = conexao.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (tabela,),
            ).fetchone()
            if existe:
                quantidade = conexao.execute(
                    f"SELECT COUNT(*) FROM {tabela}"
                ).fetchone()[0]
                print(f"{tabela}: {quantidade} registros")

        print("\nResultados do cenário D por controlador:")
        linhas = conexao.execute("""
            SELECT controlador, COUNT(*),
                   ROUND(AVG(espera_media_real_s), 4),
                   ROUND(AVG(fila_media_veiculos), 4),
                   ROUND(AVG(tempo_viagem_medio_s), 4)
            FROM resultado_detalhado_cenario_d
            WHERE cenario = ?
            GROUP BY controlador
            ORDER BY controlador
        """, (CENARIO,)).fetchall()

        for item in linhas:
            print(
                f"{item[0]}: n={item[1]}, "
                f"espera média={item[2]}s, "
                f"fila média={item[3]}, "
                f"viagem média={item[4]}s"
            )

    print("\nIMPORTAÇÃO CONCLUÍDA")
    for chave, valor in totais.items():
        print(f"{chave}: {valor}")
    print(f"Banco: {BANCO}")


if __name__ == "__main__":
    main()
