# ============================================================
# REPETIR FLUXOS ESTOCASTICOS - TCC
# 3 cenarios x 5 repeticoes = 15 simulacoes
# Fluxos exponenciais (Poisson) no SUMO
# ============================================================

import csv
import os
import sys
import statistics
import traceback
import xml.etree.ElementTree as ET

from pathlib import Path
from collections import Counter
from datetime import datetime

# ============================================================
# LOCALIZAR SUMO E IMPORTAR TRACI
# ============================================================

if "SUMO_HOME" not in os.environ:
    candidatos = [
        r"C:\Program Files (x86)\Eclipse\Sumo",
        r"C:\Program Files\Eclipse\Sumo",
    ]

    for pasta in candidatos:
        if os.path.isdir(os.path.join(pasta, "tools")):
            os.environ["SUMO_HOME"] = pasta
            break

if "SUMO_HOME" not in os.environ:
    raise RuntimeError(
        "SUMO_HOME nao encontrado. Verifique a instalacao do SUMO."
    )

SUMO_TOOLS = os.path.join(os.environ["SUMO_HOME"], "tools")

if SUMO_TOOLS not in sys.path:
    sys.path.append(SUMO_TOOLS)

import traci

from banco_dados import conectar, criar_banco


# ============================================================
# CONFIGURACOES
# ============================================================

PASTA_PROJETO = Path(__file__).resolve().parent

CONFIG = PASTA_PROJETO / "cenario.sumocfg"
REDE = PASTA_PROJETO / "mapa.net.xml"

PASTA_RESULTADOS = (
    PASTA_PROJETO / "resultados_fluxos_repeticoes"
)

DURACAO_INSERCAO = 600

# Limite absoluto de tempo simulado.
# A insercao termina aos 600 segundos, mas os veiculos
# continuam circulando ate concluir suas viagens.
TEMPO_MAXIMO_SEGURANCA = 3600

SEMENTES = [101, 202, 303, 404, 505]

CENARIOS = {
    "A_baixo": "rotas_A_baixo.rou.xml",
    "B_medio": "rotas_B_medio.rou.xml",
    "C_alto": "rotas_C_alto.rou.xml",
}

ROTAS = ["N_S", "S_N", "L_O", "O_L"]

# Taxas esperadas em veiculos por hora, por direcao.
TAXAS_VEICULOS_HORA = {
    "A_baixo": {
        "N_S": 150,
        "S_N": 150,
        "L_O": 150,
        "O_L": 150,
    },
    "B_medio": {
        "N_S": 400,
        "S_N": 400,
        "L_O": 200,
        "O_L": 200,
    },
    "C_alto": {
        "N_S": 700,
        "S_N": 700,
        "L_O": 250,
        "O_L": 250,
    },
}


# ============================================================
# TEMPO VERDE DE REFERENCIA
# Esta funcao apenas registra um parametro.
# Ela NAO altera o semaforo no SUMO.
# ============================================================

def definir_tempo_verde(veiculos, fila, velocidade):

    if fila >= 3:
        return 12.0

    elif fila >= 1:
        return 9.0

    elif veiculos >= 3 and velocidade < 5:
        return 8.0

    elif veiculos >= 3:
        return 7.0

    elif veiculos >= 1:
        return 6.0

    return 5.0


# ============================================================
# IDENTIFICAR A ROTA DE CADA VEICULO
# ============================================================

def identificar_rota(identificador):

    for rota in ROTAS:
        prefixo = f"f_{rota}."

        if identificador.startswith(prefixo):
            return rota

        if identificador == f"f_{rota}":
            return rota

    return None


# ============================================================
# VALIDAR ARQUIVOS DE ENTRADA E TAXAS DOS FLUXOS
# ============================================================

def validar_arquivos():

    if not CONFIG.exists():
        raise FileNotFoundError(
            f"Configuracao SUMO nao encontrada: {CONFIG}"
        )

    if not REDE.exists():
        raise FileNotFoundError(
            f"Rede SUMO nao encontrada: {REDE}"
        )

    if not (PASTA_PROJETO / "banco_dados.py").exists():
        raise FileNotFoundError(
            "banco_dados.py nao encontrado na pasta do projeto."
        )

    raiz_config = ET.parse(CONFIG).getroot()

    if raiz_config.find(".//route-files") is not None:
        raise ValueError(
            "O cenario.sumocfg ainda possui route-files. "
            "Remova essa entrada para carregar somente o arquivo "
            "de rotas selecionado pelo Python."
        )

    for nome_cenario, nome_arquivo in CENARIOS.items():

        caminho = PASTA_PROJETO / nome_arquivo

        if not caminho.exists():
            raise FileNotFoundError(
                f"Arquivo nao encontrado: {caminho}"
            )

        raiz = ET.parse(caminho).getroot()

        rotas_xml = raiz.findall("route")
        fluxos_xml = raiz.findall("flow")

        ids_rotas = {
            rota.get("id") for rota in rotas_xml
        }

        ids_fluxos = {
            fluxo.get("id") for fluxo in fluxos_xml
        }

        rotas_referenciadas = {
            fluxo.get("route") for fluxo in fluxos_xml
        }

        if len(rotas_xml) != 4 or ids_rotas != set(ROTAS):
            raise ValueError(
                f"{nome_arquivo}: as quatro rotas nao foram encontradas."
            )

        if len(fluxos_xml) != 4:
            raise ValueError(
                f"{nome_arquivo}: esperado 4 fluxos."
            )

        if len(ids_fluxos) != 4:
            raise ValueError(
                f"{nome_arquivo}: existem IDs de fluxo repetidos."
            )

        if rotas_referenciadas != set(ROTAS):
            raise ValueError(
                f"{nome_arquivo}: fluxos nao referenciam as quatro rotas."
            )

        if raiz.find("vType") is None:
            raise ValueError(
                f"{nome_arquivo}: tipo de veiculo nao encontrado."
            )

        for fluxo in fluxos_xml:

            periodo = fluxo.get("period", "")
            inicio = fluxo.get("begin")
            fim = fluxo.get("end")
            rota = fluxo.get("route")

            if not (
                periodo.startswith("exp(")
                and periodo.endswith(")")
            ):
                raise ValueError(
                    f"{nome_arquivo}: fluxo sem periodo exponencial."
                )

            if inicio is None or float(inicio) != 0:
                raise ValueError(
                    f"{nome_arquivo}: inicio do fluxo deve ser 0."
                )

            if fim is None or float(fim) != DURACAO_INSERCAO:
                raise ValueError(
                    f"{nome_arquivo}: fim do fluxo deve ser "
                    f"{DURACAO_INSERCAO}."
                )

            # SUMO interpreta exp(X) como taxa de veiculos
            # por segundo, e nao como intervalo medio.
            try:
                taxa_xml = float(periodo[4:-1])
            except ValueError:
                raise ValueError(
                    f"{nome_arquivo}: taxa exponencial invalida: {periodo}"
                )

            taxa_esperada = (
                TAXAS_VEICULOS_HORA[nome_cenario][rota] / 3600.0
            )

            if abs(taxa_xml - taxa_esperada) > 0.000001:
                raise ValueError(
                    f"\nTAXA EXPONENCIAL INCORRETA!\n"
                    f"Cenario: {nome_cenario}\n"
                    f"Rota: {rota}\n"
                    f"Valor encontrado: {periodo}\n"
                    f"Taxa esperada: exp({taxa_esperada:.8f})\n"
                    f"\nCorrija primeiro o gerar_fluxos.py e gere "
                    f"novamente os arquivos XML."
                )

    print("\nValidacao dos arquivos concluida.")
    print("- Configuracao e rede SUMO encontradas.")
    print("- Tres arquivos de fluxo encontrados.")
    print("- Quatro rotas e quatro fluxos por arquivo.")
    print("- Taxas exponenciais conferidas com os veiculos/hora.")
    print("- Insercao configurada para 600 segundos.")
    print(
        f"- Limite maximo de simulacao: "
        f"{TEMPO_MAXIMO_SEGURANCA} segundos."
    )


# ============================================================
# REGISTROS NO SQLITE
# Preserva os registros existentes.
# ============================================================

def criar_experimento(
    nome_cenario,
    arquivo_rotas,
    repeticao,
    semente
):

    descricao = (
        f"Repeticao {repeticao}; arquivo: {arquivo_rotas}; "
        f"insercao: {DURACAO_INSERCAO}s; "
        f"limite de seguranca: {TEMPO_MAXIMO_SEGURANCA}s; "
        "chegadas exponenciais; validacao pendente."
    )

    with conectar() as conexao:

        cursor = conexao.cursor()

        cursor.execute(
            """
            INSERT INTO experimento (
                data_inicio,
                tipo,
                cenario,
                controlador,
                semente,
                descricao
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now().isoformat(timespec="seconds"),
                "SIMULACAO_FLUXO_ESTOCASTICO",
                nome_cenario,
                "SUMO - fluxo exponencial; sem controle adaptativo",
                semente,
                descricao,
            ),
        )

        return cursor.lastrowid


def atualizar_descricao_experimento(
    experimento_id,
    descricao
):

    with conectar() as conexao:

        conexao.execute(
            """
            UPDATE experimento
            SET descricao = ?
            WHERE id = ?
            """,
            (descricao, experimento_id),
        )


def registrar_decisoes(experimento_id, registros):

    if not registros:
        return

    with conectar() as conexao:

        cursor = conexao.cursor()

        cursor.executemany(
            """
            INSERT INTO decisao (
                experimento_id,
                instante,
                veiculos,
                fila,
                velocidade_media,
                verde_previsto,
                via
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    experimento_id,
                    str(r["tempo_s"]),
                    r["veiculos"],
                    r["fila"],
                    r["velocidade_media_m_s"],
                    r["verde_previsto"],
                    r["via"],
                )
                for r in registros
            ],
        )


def registrar_resultado(
    experimento_id,
    registros,
    total_chegadas,
    esperas,
    duracoes
):

    filas = [r["fila"] for r in registros]

    fila_media = (
        statistics.mean(filas) if filas else None
    )

    espera_media = (
        statistics.mean(esperas) if esperas else None
    )

    tempo_viagem = (
        statistics.mean(duracoes) if duracoes else None
    )

    with conectar() as conexao:

        conexao.execute(
            """
            INSERT INTO resultado (
                experimento_id,
                espera_media,
                fila_media,
                vazao,
                tempo_viagem
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                experimento_id,
                espera_media,
                fila_media,
                total_chegadas,
                tempo_viagem,
            ),
        )


# ============================================================
# LER ARQUIVO TRIPINFO
# ============================================================

def ler_tripinfo(arquivo):

    esperas = []
    duracoes = []

    if not arquivo.exists():
        return esperas, duracoes, 0

    raiz = ET.parse(arquivo).getroot()

    for viagem in raiz.findall("tripinfo"):

        espera = viagem.get("waitingTime")
        duracao = viagem.get("duration")

        if espera is not None and duracao is not None:

            esperas.append(float(espera))
            duracoes.append(float(duracao))

    return esperas, duracoes, len(esperas)


# ============================================================
# VALIDAR RESULTADO DA SIMULACAO
# ============================================================

def validar_resultado(
    total_inseridos,
    total_chegadas,
    ativos,
    restantes,
    inseridos_por_rota,
    concluidos_por_rota,
    quantidade_tripinfo,
    limite_atingido,
    erro
):

    problemas = []

    if erro:
        problemas.append(
            f"Erro durante a simulacao: {erro}"
        )

    if limite_atingido:
        problemas.append(
            f"Limite de seguranca de "
            f"{TEMPO_MAXIMO_SEGURANCA}s atingido."
        )

    if total_inseridos <= 0:
        problemas.append(
            "Nenhum veiculo foi inserido."
        )

    if total_chegadas != total_inseridos:
        problemas.append(
            f"{total_chegadas} chegadas para "
            f"{total_inseridos} inseridos."
        )

    if ativos != 0:
        problemas.append(
            f"{ativos} veiculo(s) ainda ativo(s)."
        )

    if restantes != 0:
        problemas.append(
            f"SUMO informa {restantes} veiculo(s) ainda esperado(s)."
        )

    if quantidade_tripinfo != total_chegadas:
        problemas.append(
            f"{quantidade_tripinfo} registros tripinfo para "
            f"{total_chegadas} chegadas."
        )

    if sum(inseridos_por_rota.values()) != total_inseridos:
        problemas.append(
            "Nem todos os veiculos inseridos foram associados a uma rota."
        )

    if sum(concluidos_por_rota.values()) != total_chegadas:
        problemas.append(
            "Nem todos os veiculos concluidos foram associados a uma rota."
        )

    for rota in ROTAS:

        if concluidos_por_rota[rota] > inseridos_por_rota[rota]:
            problemas.append(
                f"Mais chegadas do que insercoes na rota {rota}."
            )

    return len(problemas) == 0, problemas


# ============================================================
# EXECUTAR UMA REPETICAO
# ============================================================

def executar_repeticao(
    nome_cenario,
    arquivo_rotas,
    repeticao,
    semente,
    pasta_execucao
):

    caminho_rotas = PASTA_PROJETO / arquivo_rotas

    identificador = (
        f"{nome_cenario}_rep{repeticao:02d}_seed{semente}"
    )

    pasta_individual = pasta_execucao / identificador
    pasta_individual.mkdir(parents=True, exist_ok=False)

    arquivo_csv = (
        pasta_individual / f"coleta_{identificador}.csv"
    )

    arquivo_tripinfo = (
        pasta_individual / f"tripinfo_{identificador}.xml"
    )

    print("\n" + "=" * 60)
    print(
        f"CENARIO: {nome_cenario} | "
        f"REPETICAO: {repeticao} | SEMENTE: {semente}"
    )
    print("=" * 60)

    registros = []

    inseridos_por_rota = Counter()
    concluidos_por_rota = Counter()

    total_inseridos = 0
    total_chegadas = 0

    ativos = 0
    restantes = -1

    tempo_simulado = 0.0
    erro = None
    limite_atingido = False

    experimento_id = criar_experimento(
        nome_cenario,
        arquivo_rotas,
        repeticao,
        semente,
    )

    campos = [
        "tempo_s",
        "via",
        "veiculos",
        "fila",
        "velocidade_media_m_s",
        "verde_previsto",
    ]

    try:

        with open(
            arquivo_csv,
            "w",
            newline="",
            encoding="utf-8-sig",
        ) as arquivo:

            escritor = csv.DictWriter(
                arquivo,
                fieldnames=campos,
            )

            escritor.writeheader()

            traci.start([
                "sumo",
                "-c", str(CONFIG),
                "--route-files", str(caminho_rotas),
                "--end", str(TEMPO_MAXIMO_SEGURANCA),
                "--seed", str(semente),
                "--tripinfo-output", str(arquivo_tripinfo),
                "--no-step-log", "true",
            ])

            vias = [
                via
                for via in traci.edge.getIDList()
                if not via.startswith(":")
            ]

            if not vias:
                raise RuntimeError(
                    "Nenhuma via valida encontrada na rede SUMO."
                )

            print(
                "Insercao de veiculos: 0 a "
                f"{DURACAO_INSERCAO} segundos."
            )
            print(
                "Aguardando a conclusao de todos os veiculos..."
            )

            # Continua enquanto o SUMO indicar veiculos
            # ativos ou ainda aguardando insercao.
            # A insercao termina aos 600 segundos por causa
            # do atributo end dos fluxos XML.
            while tempo_simulado < TEMPO_MAXIMO_SEGURANCA:

                traci.simulationStep()

                tempo = traci.simulation.getTime()
                tempo_simulado = tempo

                # Veiculos que entraram na rede neste passo
                ids_inseridos = (
                    traci.simulation.getDepartedIDList()
                )

                total_inseridos += len(ids_inseridos)

                for id_veiculo in ids_inseridos:

                    rota = identificar_rota(id_veiculo)

                    if rota:
                        inseridos_por_rota[rota] += 1

                # Veiculos que chegaram ao destino neste passo
                ids_chegados = (
                    traci.simulation.getArrivedIDList()
                )

                total_chegadas += len(ids_chegados)

                for id_veiculo in ids_chegados:

                    rota = identificar_rota(id_veiculo)

                    if rota:
                        concluidos_por_rota[rota] += 1

                # Coleta das vias durante toda a simulacao,
                # inclusive durante a etapa de esvaziamento.
                for via in vias:

                    veiculos = (
                        traci.edge.getLastStepVehicleNumber(via)
                    )

                    fila = (
                        traci.edge.getLastStepHaltingNumber(via)
                    )

                    velocidade = (
                        traci.edge.getLastStepMeanSpeed(via)
                    )

                    verde = definir_tempo_verde(
                        veiculos,
                        fila,
                        velocidade,
                    )

                    registro = {
                        "tempo_s": tempo,
                        "via": via,
                        "veiculos": veiculos,
                        "fila": fila,
                        "velocidade_media_m_s": round(
                            velocidade, 3
                        ),
                        "verde_previsto": verde,
                    }

                    registros.append(registro)
                    escritor.writerow(registro)

                # Consultar a quantidade minima de veiculos
                # ainda esperados pelo SUMO.
                restantes = (
                    traci.simulation.getMinExpectedNumber()
                )

                ativos = len(traci.vehicle.getIDList())

                # Se nao ha veiculos ativos nem pendentes,
                # todas as viagens foram concluidas.
                if restantes == 0 and ativos == 0:
                    break

                # Mensagem de acompanhamento a cada 100 s.
                if int(tempo) % 100 == 0:
                    print(
                        f"Tempo: {tempo:.0f}s | "
                        f"Inseridos: {total_inseridos} | "
                        f"Concluidos: {total_chegadas} | "
                        f"Ativos: {ativos} | "
                        f"Esperados: {restantes}"
                    )

            # Estado final da rede
            ativos = len(traci.vehicle.getIDList())

            restantes = (
                traci.simulation.getMinExpectedNumber()
            )

            if tempo_simulado >= TEMPO_MAXIMO_SEGURANCA:
                if ativos > 0 or restantes > 0:
                    limite_atingido = True

    except Exception as exc:

        erro = f"{type(exc).__name__}: {exc}"

        print(f"ERRO NA SIMULACAO: {erro}")
        traceback.print_exc()

    finally:

        try:
            if traci.isLoaded():
                traci.close()

        except Exception as exc:

            if erro is None:
                erro = f"Falha ao encerrar TraCI: {exc}"

    # ========================================================
    # LER RESULTADOS DO TRIPINFO
    # ========================================================

    try:

        esperas, duracoes, tripinfo_quantidade = ler_tripinfo(
            arquivo_tripinfo
        )

    except Exception as exc:

        esperas = []
        duracoes = []
        tripinfo_quantidade = 0

        if erro is None:
            erro = f"Falha ao ler tripinfo: {exc}"

    # ========================================================
    # VALIDACAO DA REPETICAO
    # ========================================================

    valida, problemas = validar_resultado(
        total_inseridos,
        total_chegadas,
        ativos,
        restantes,
        inseridos_por_rota,
        concluidos_por_rota,
        tripinfo_quantidade,
        limite_atingido,
        erro,
    )

    status = "VALIDA" if valida else "INVALIDA"

    # Registrar os dados observados no SQLite,
    # mesmo quando a simulacao for classificada como invalida.
    registrar_decisoes(
        experimento_id,
        registros,
    )

    registrar_resultado(
        experimento_id,
        registros,
        total_chegadas,
        esperas,
        duracoes,
    )

    descricao = (
        f"Repeticao {repeticao}; arquivo: {arquivo_rotas}; "
        f"semente: {semente}; insercao: {DURACAO_INSERCAO}s; "
        f"limite de seguranca: {TEMPO_MAXIMO_SEGURANCA}s; "
        f"tempo final: {tempo_simulado}s; "
        f"fluxo exponencial; status: {status}; "
        f"inseridos: {total_inseridos}; "
        f"chegadas: {total_chegadas}; ativos: {ativos}; "
        f"restantes: {restantes}; tripinfo: {tripinfo_quantidade}. "
        "Tempo verde registrado apenas como referencia; "
        "sem atuacao adaptativa neste script."
    )

    if problemas:
        descricao += " Problemas: " + " | ".join(problemas)

    atualizar_descricao_experimento(
        experimento_id,
        descricao,
    )

    espera_media = (
        statistics.mean(esperas) if esperas else None
    )

    tempo_medio = (
        statistics.mean(duracoes) if duracoes else None
    )

    print(f"Tempo simulado: {tempo_simulado:.1f} s")
    print(
        f"Inseridos: {total_inseridos} | "
        f"Concluidos: {total_chegadas}"
    )

    print(
        f"Ativos ao final: {ativos} | "
        f"Esperados pelo SUMO: {restantes}"
    )

    print("Inseridos por rota:", dict(inseridos_por_rota))
    print("Concluidos por rota:", dict(concluidos_por_rota))

    print(f"Registros tripinfo: {tripinfo_quantidade}")
    print(f"Registros de coleta: {len(registros)}")
    print(f"Experimento SQLite: {experimento_id}")

    print(f"VALIDACAO: {status}")

    for problema in problemas:
        print(" -", problema)

    if espera_media is not None:
        print(
            f"Espera media dos veiculos concluidos: "
            f"{espera_media:.3f} s"
        )
    else:
        print("Espera media: indisponivel")

    if tempo_medio is not None:
        print(
            f"Tempo medio de viagem: "
            f"{tempo_medio:.3f} s"
        )
    else:
        print("Tempo medio de viagem: indisponivel")

    return {
        "cenario": nome_cenario,
        "repeticao": repeticao,
        "semente": semente,
        "experimento_id": experimento_id,
        "status_validacao": status,
        "motivo_invalidacao": " | ".join(problemas),
        "tempo_simulado_s": tempo_simulado,
        "limite_atingido": limite_atingido,
        "inseridos": total_inseridos,
        "concluidos": total_chegadas,
        "ativos": ativos,
        "restantes": restantes,
        "tripinfo_registros": tripinfo_quantidade,
        "registros_coleta": len(registros),
        "espera_media_s": espera_media,
        "tempo_medio_viagem_s": tempo_medio,
        "inseridos_N_S": inseridos_por_rota["N_S"],
        "inseridos_S_N": inseridos_por_rota["S_N"],
        "inseridos_L_O": inseridos_por_rota["L_O"],
        "inseridos_O_L": inseridos_por_rota["O_L"],
        "concluidos_N_S": concluidos_por_rota["N_S"],
        "concluidos_S_N": concluidos_por_rota["S_N"],
        "concluidos_L_O": concluidos_por_rota["L_O"],
        "concluidos_O_L": concluidos_por_rota["O_L"],
    }


# ============================================================
# CALCULAR MEDIA E DESVIO-PADRAO
# ============================================================

def media_e_desvio(valores):

    validos = [
        float(valor)
        for valor in valores
        if valor is not None
    ]

    if not validos:
        return None, None

    media = statistics.mean(validos)

    desvio = (
        statistics.stdev(validos)
        if len(validos) >= 2
        else 0.0
    )

    return media, desvio


# ============================================================
# SALVAR CSVs DETALHADOS E RESUMO
# ============================================================

def salvar_resultados(pasta_execucao, resultados):

    campos_detalhados = [
        "cenario",
        "repeticao",
        "semente",
        "experimento_id",
        "status_validacao",
        "motivo_invalidacao",
        "tempo_simulado_s",
        "limite_atingido",
        "inseridos",
        "concluidos",
        "ativos",
        "restantes",
        "tripinfo_registros",
        "registros_coleta",
        "inseridos_N_S",
        "inseridos_S_N",
        "inseridos_L_O",
        "inseridos_O_L",
        "concluidos_N_S",
        "concluidos_S_N",
        "concluidos_L_O",
        "concluidos_O_L",
        "espera_media_s",
        "tempo_medio_viagem_s",
    ]

    arquivo_detalhado = (
        pasta_execucao / "resultados_repeticoes.csv"
    )

    with open(
        arquivo_detalhado,
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as arquivo:

        escritor = csv.DictWriter(
            arquivo,
            fieldnames=campos_detalhados,
        )

        escritor.writeheader()
        escritor.writerows(resultados)

    campos_resumo = [
        "cenario",
        "repeticoes_executadas",
        "repeticoes_validas",
        "repeticoes_invalidas",
        "media_veiculos_inseridos",
        "desvio_veiculos_inseridos",
        "media_veiculos_concluidos",
        "desvio_veiculos_concluidos",
        "media_espera_s",
        "desvio_espera_s",
        "media_tempo_viagem_s",
        "desvio_tempo_viagem_s",
        "media_ativos_ao_final",
    ]

    arquivo_resumo = (
        pasta_execucao / "resumo_estatistico.csv"
    )

    resumo = []

    for nome_cenario in CENARIOS:

        grupo = [
            r for r in resultados
            if r["cenario"] == nome_cenario
        ]

        # Estatisticas calculadas somente com repeticoes validas
        grupo_valido = [
            r for r in grupo
            if r["status_validacao"] == "VALIDA"
        ]

        mi, di = media_e_desvio(
            [r["inseridos"] for r in grupo_valido]
        )

        mc, dc = media_e_desvio(
            [r["concluidos"] for r in grupo_valido]
        )

        me, de = media_e_desvio(
            [r["espera_media_s"] for r in grupo_valido]
        )

        mt, dt = media_e_desvio(
            [r["tempo_medio_viagem_s"] for r in grupo_valido]
        )

        ma, _ = media_e_desvio(
            [r["ativos"] for r in grupo_valido]
        )

        resumo.append({
            "cenario": nome_cenario,
            "repeticoes_executadas": len(grupo),
            "repeticoes_validas": len(grupo_valido),
            "repeticoes_invalidas": (
                len(grupo) - len(grupo_valido)
            ),
            "media_veiculos_inseridos": mi,
            "desvio_veiculos_inseridos": di,
            "media_veiculos_concluidos": mc,
            "desvio_veiculos_concluidos": dc,
            "media_espera_s": me,
            "desvio_espera_s": de,
            "media_tempo_viagem_s": mt,
            "desvio_tempo_viagem_s": dt,
            "media_ativos_ao_final": ma,
        })

    with open(
        arquivo_resumo,
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as arquivo:

        escritor = csv.DictWriter(
            arquivo,
            fieldnames=campos_resumo,
        )

        escritor.writeheader()
        escritor.writerows(resumo)

    return arquivo_detalhado, arquivo_resumo, resumo


# ============================================================
# EXECUCAO PRINCIPAL
# ============================================================

def executar_todas_repeticoes():

    # A validacao acontece antes de criar experimentos no banco.
    # Se as taxas XML estiverem erradas, o programa para aqui.
    validar_arquivos()

    criar_banco()

    identificador_execucao = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    pasta_execucao = (
        PASTA_RESULTADOS / identificador_execucao
    )

    pasta_execucao.mkdir(
        parents=True,
        exist_ok=False,
    )

    total_execucoes = len(CENARIOS) * len(SEMENTES)

    print("\n" + "=" * 60)
    print("REPETICOES DE FLUXOS ESTOCASTICOS - SUMO")
    print("=" * 60)

    print(f"Cenarios: {len(CENARIOS)}")
    print(f"Repeticoes por cenario: {len(SEMENTES)}")
    print(f"Total de simulacoes: {total_execucoes}")
    print(f"Sementes: {SEMENTES}")
    print(f"Insercao: {DURACAO_INSERCAO} segundos")
    print(
        f"Limite de seguranca: "
        f"{TEMPO_MAXIMO_SEGURANCA} segundos"
    )
    print(f"Resultados: {pasta_execucao}")

    print(
        "\nOs registros anteriores do SQLite e os CSVs "
        "nao serao apagados."
    )

    resultados = []
    numero = 0

    for nome_cenario, arquivo_rotas in CENARIOS.items():

        for repeticao, semente in enumerate(
            SEMENTES,
            start=1,
        ):

            numero += 1

            print(
                f"\nSIMULACAO {numero}/{total_execucoes}"
            )

            resultado = executar_repeticao(
                nome_cenario,
                arquivo_rotas,
                repeticao,
                semente,
                pasta_execucao,
            )

            resultados.append(resultado)

            # Salvar o progresso depois de cada simulacao
            salvar_resultados(
                pasta_execucao,
                resultados,
            )

    arquivo_detalhado, arquivo_resumo, resumo = (
        salvar_resultados(
            pasta_execucao,
            resultados,
        )
    )

    validas = sum(
        1 for r in resultados
        if r["status_validacao"] == "VALIDA"
    )

    invalidas = len(resultados) - validas

    print("\n" + "=" * 60)
    print("EXECUCAO DAS REPETICOES FINALIZADA")
    print("=" * 60)

    print(
        f"Simulacoes executadas: "
        f"{len(resultados)}/{total_execucoes}"
    )

    print(f"Execucoes validas: {validas}")
    print(f"Execucoes invalidas: {invalidas}")

    print(f"Resultados individuais: {arquivo_detalhado}")
    print(f"Resumo estatistico: {arquivo_resumo}")
    print(f"Pasta: {pasta_execucao}")

    print(
        "\nRESUMO POR CENARIO "
        "(somente repeticoes validas)"
    )

    for item in resumo:

        print(f"\n{item['cenario']}:")

        print(
            f"  Repeticoes validas: "
            f"{item['repeticoes_validas']}/"
            f"{item['repeticoes_executadas']}"
        )

        if item["media_espera_s"] is not None:

            print(
                f"  Espera media: "
                f"{item['media_espera_s']:.3f} "
                f"+/- {item['desvio_espera_s']:.3f} s"
            )

        else:
            print("  Espera media: sem dados validos")

        if item["media_tempo_viagem_s"] is not None:

            print(
                f"  Tempo medio de viagem: "
                f"{item['media_tempo_viagem_s']:.3f} "
                f"+/- {item['desvio_tempo_viagem_s']:.3f} s"
            )

        if item["media_veiculos_inseridos"] is not None:

            print(
                f"  Veiculos inseridos (media): "
                f"{item['media_veiculos_inseridos']:.2f}"
            )

    print(
        "\nMedia e desvio-padrao calculados somente "
        "com repeticoes validas."
    )

    print(
        "As contagens variam entre sementes devido "
        "aos intervalos exponenciais."
    )

    print(
        "\nEste script avalia o fluxo no SUMO. "
        "Ele nao implementa controle adaptativo do semaforo."
    )


if __name__ == "__main__":
    executar_todas_repeticoes()