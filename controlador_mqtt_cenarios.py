
"""
Controlador MQTT - Semaforo Inteligente (TCC).

Recebe cenarios de trafego pelo MQTT, utiliza Random Forest
para avaliar 16 combinacoes de tempos verdes, publica a decisao
e recebe confirmacoes de aplicacao das duas fases pela ESP32.

Registra os resultados no SQLite e em CSV.
"""

import csv
import json
import math
import os
import time
import uuid

from datetime import datetime
from pathlib import Path

import joblib
import pandas as pd
import paho.mqtt.client as mqtt

from banco_dados import conectar, criar_banco


# ============================================================
# 1. CONFIGURACOES
# ============================================================

BROKER = os.environ.get("MQTT_HOST", "127.0.0.1")
PORTA = int(os.environ.get("MQTT_PORT", "1883"))

TOPICO_CENARIO = "tcc/semaforo/cenario"
TOPICO_SENSOR = "tcc/semaforo/sensor"
TOPICO_CONTROLE = "tcc/semaforo/controle"
TOPICO_CONFIRM = "tcc/semaforo/confirmacao"

CAMINHO_MODELO = os.environ.get(
    "CAMINHO_MODELO",
    "modelo_ia_otimizador.joblib"
)

ARQUIVO_REGISTRO = Path(
    os.environ.get(
        "ARQUIVO_REGISTRO",
        "registro_ciclos_ia.csv"
    )
)

TEMPOS_VERDE = [10, 20, 30, 42]

CAMPOS_DIRECIONAIS = [
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
]

VARIAVEIS_ESPERADAS = CAMPOS_DIRECIONAIS + [
    "verde_norte_leste",
    "verde_sul_oeste",
]

CAMPOS_REGISTRO = [
    "timestamp",
    "cenario",
    "distancia_cm",
    "veiculos",
    "fila",
    "velocidade_media_m_s",
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
    "verde_norte_leste",
    "verde_sul_oeste",
    "espera_media_prevista_s",
    "origem_dados",
    "tempo_processamento_ms",
]

# Cenarios escolhidos pelo menu.
cenario_ativo = None

# Relaciona o identificador MQTT ao registro SQLite.
pendencias_confirmacao = {}


# ============================================================
# 2. BANCO DE DADOS E MODELO
# ============================================================

print("\nInicializando controlador MQTT...")

criar_banco()


def preparar_colunas_confirmacao():
    """Adiciona colunas novas sem apagar registros existentes."""

    novas_colunas = {
        "id_comando": "TEXT",
        "tempo_recebido_via_a": "REAL",
        "tempo_recebido_via_b": "REAL",
        "confirmacao_via_a": "TEXT",
        "confirmacao_via_b": "TEXT",
    }

    with conectar() as conexao:
        cursor = conexao.cursor()

        cursor.execute("PRAGMA table_info(teste_bancada)")
        existentes = {
            linha[1] for linha in cursor.fetchall()
        }

        for nome, tipo in novas_colunas.items():
            if nome not in existentes:
                cursor.execute(
                    f"ALTER TABLE teste_bancada ADD COLUMN {nome} {tipo}"
                )


preparar_colunas_confirmacao()

if not Path(CAMINHO_MODELO).exists():
    raise FileNotFoundError(
        f"Modelo nao encontrado: {CAMINHO_MODELO}"
    )

pacote_modelo = joblib.load(CAMINHO_MODELO)

if not isinstance(pacote_modelo, dict):
    raise ValueError("Pacote do modelo invalido.")

if "modelo" not in pacote_modelo:
    raise ValueError("Chave 'modelo' ausente no pacote.")

if "variaveis_entrada" not in pacote_modelo:
    raise ValueError("Chave 'variaveis_entrada' ausente no pacote.")

modelo = pacote_modelo["modelo"]
variaveis_modelo = pacote_modelo["variaveis_entrada"]

for variavel in VARIAVEIS_ESPERADAS:
    if variavel not in variaveis_modelo:
        raise ValueError(
            f"Variavel ausente no modelo: {variavel}"
        )

print("Modelo carregado:", CAMINHO_MODELO)
print("Algoritmo:", pacote_modelo.get("algoritmo", "Nao informado"))
print(
    "Registros de treinamento:",
    pacote_modelo.get("registros_treinamento", "Nao informado")
)


# ============================================================
# 3. CRIAR EXPERIMENTO
# ============================================================

def criar_experimento():
    with conectar() as conexao:
        cursor = conexao.cursor()

        cursor.execute("""
            INSERT INTO experimento
            (
                data_inicio,
                tipo,
                cenario,
                controlador,
                descricao
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(timespec="seconds"),
            "BANCADA",
            "Prototipo fisico ESP32",
            "Random Forest Regressor via MQTT",
            "Otimizacao de dois tempos verdes com confirmacao MQTT"
        ))

        return cursor.lastrowid


ID_EXPERIMENTO = criar_experimento()


# ============================================================
# 4. VALIDAR DADOS
# ============================================================

def validar_contagem(valor, nome):
    if isinstance(valor, bool):
        raise ValueError(f"{nome} nao pode ser booleano.")

    try:
        numero = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{nome} precisa ser numerico.")

    if not math.isfinite(numero):
        raise ValueError(f"{nome} precisa ser finito.")

    if numero < 0 or not numero.is_integer():
        raise ValueError(
            f"{nome} precisa ser inteiro nao negativo."
        )

    return int(numero)


def obter_dados_direcionais(leitura):
    dados = {}

    for campo in CAMPOS_DIRECIONAIS:
        if campo not in leitura:
            raise ValueError(
                f"Campo ausente: {campo}"
            )

        dados[campo] = validar_contagem(
            leitura[campo],
            campo
        )

    origem = leitura.get("origem_dados", "simulado")

    if origem not in ("simulado", "medido"):
        raise ValueError(
            "origem_dados deve ser 'simulado' ou 'medido'."
        )

    dados["origem_dados"] = origem

    return dados


# ============================================================
# 5. MODELO DE INTELIGENCIA ARTIFICIAL
# ============================================================

def decidir_tempos(dados):
    """
    Avalia as 16 combinacoes de tempos verdes.
    Seleciona a combinacao com menor espera media prevista.
    """

    candidatos = []

    for verde_a in TEMPOS_VERDE:
        for verde_b in TEMPOS_VERDE:

            entrada = {
                "veiculos_norte_sul": dados["veiculos_norte_sul"],
                "veiculos_sul_norte": dados["veiculos_sul_norte"],
                "veiculos_leste_oeste": dados["veiculos_leste_oeste"],
                "veiculos_oeste_leste": dados["veiculos_oeste_leste"],
                "verde_norte_leste": verde_a,
                "verde_sul_oeste": verde_b,
            }

            tabela = pd.DataFrame(
                [entrada],
                columns=variaveis_modelo
            )

            espera = float(modelo.predict(tabela)[0])

            if not math.isfinite(espera):
                raise ValueError(
                    "Previsao invalida retornada pelo modelo."
                )

            candidatos.append({
                "verde_norte_leste": verde_a,
                "verde_sul_oeste": verde_b,
                "espera_media_prevista_s": espera,
            })

    melhor = min(
        candidatos,
        key=lambda item: item["espera_media_prevista_s"]
    )

    return melhor, candidatos


# ============================================================
# 6. REGISTRO CSV
# ============================================================

def preparar_arquivo_csv():
    global ARQUIVO_REGISTRO

    if ARQUIVO_REGISTRO.exists():
        with ARQUIVO_REGISTRO.open(
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as arquivo:
            cabecalho = next(csv.reader(arquivo), [])

        if cabecalho != CAMPOS_REGISTRO:
            ARQUIVO_REGISTRO = Path("registro_ciclos_ia.csv")

            print(
                "CSV antigo possui cabecalho diferente."
            )
            print(
                "Novo arquivo de registro:",
                ARQUIVO_REGISTRO
            )


def registrar_ciclo_csv(linha):
    novo = not ARQUIVO_REGISTRO.exists()

    with ARQUIVO_REGISTRO.open(
        "a",
        encoding="utf-8",
        newline=""
    ) as arquivo:

        escritor = csv.DictWriter(
            arquivo,
            fieldnames=CAMPOS_REGISTRO
        )

        if novo:
            escritor.writeheader()

        escritor.writerow(linha)


preparar_arquivo_csv()


# ============================================================
# 7. REGISTRO SQLITE
# ============================================================

def registrar_ciclo_sqlite(
    instante,
    leitura,
    dados,
    veiculos,
    melhor,
    processamento_ms,
    id_comando
):
    verde_a = melhor["verde_norte_leste"]
    verde_b = melhor["verde_sul_oeste"]
    espera = melhor["espera_media_prevista_s"]

    fila = leitura.get("fila")
    velocidade = leitura.get("velocidade_media_m_s")

    with conectar() as conexao:
        cursor = conexao.cursor()

        cursor.execute("""
            INSERT INTO decisao (
                experimento_id,
                instante,
                veiculos,
                fila,
                velocidade_media,
                verde_previsto,
                via,
                veiculos_norte_sul,
                veiculos_sul_norte,
                veiculos_leste_oeste,
                veiculos_oeste_leste,
                verde_norte_leste,
                verde_sul_oeste,
                espera_media_prevista,
                origem_dados,
                tempo_processamento_ms
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ID_EXPERIMENTO,
            instante,
            veiculos,
            fila,
            velocidade,
            verde_a,
            "Norte/Leste + Sul/Oeste",
            dados["veiculos_norte_sul"],
            dados["veiculos_sul_norte"],
            dados["veiculos_leste_oeste"],
            dados["veiculos_oeste_leste"],
            verde_a,
            verde_b,
            espera,
            dados["origem_dados"],
            processamento_ms
        ))

        cursor.execute("""
            INSERT INTO teste_bancada (
                experimento_id,
                data_hora,
                caso,
                distancia_cm,
                veiculos,
                fila,
                velocidade_media,
                tempo_previsto,
                tempo_recebido,
                led_aplicou,
                observacao,
                veiculos_norte_sul,
                veiculos_sul_norte,
                veiculos_leste_oeste,
                veiculos_oeste_leste,
                verde_norte_leste,
                verde_sul_oeste,
                espera_media_prevista,
                origem_dados,
                tempo_processamento_ms,
                id_comando
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ID_EXPERIMENTO,
            instante,
            "Decisao MQTT com modelo de IA",
            leitura.get("distancia_cm"),
            veiculos,
            fila,
            velocidade,
            verde_a,
            None,
            None,
            "Decisao publicada; aguardando confirmacoes da ESP32.",
            dados["veiculos_norte_sul"],
            dados["veiculos_sul_norte"],
            dados["veiculos_leste_oeste"],
            dados["veiculos_oeste_leste"],
            verde_a,
            verde_b,
            espera,
            dados["origem_dados"],
            processamento_ms,
            id_comando
        ))

        return cursor.lastrowid


# ============================================================
# 8. PROCESSAR CONFIRMACOES DA ESP32
# ============================================================

def processar_confirmacao(leitura):
    """
    Recebe a confirmacao de inicio da fase verde
    e atualiza o registro correspondente no SQLite.
    """

    id_comando = str(leitura.get("id_comando", ""))
    fase = str(leitura.get("fase", ""))
    status = str(leitura.get("status", ""))

    if (
        not id_comando
        or id_comando not in pendencias_confirmacao
    ):
        print(
            "Confirmacao ignorada: comando nao encontrado nesta sessao."
        )
        return

    if (
        status != "fase_iniciada"
        or fase not in ("via_a", "via_b")
    ):
        print("Confirmacao ignorada: fase ou status invalido.")
        return

    try:
        tempo = float(leitura.get("tempo_verde_s"))

        if tempo not in TEMPOS_VERDE:
            raise ValueError("Tempo fora dos valores permitidos.")

    except (TypeError, ValueError) as erro:
        print("Confirmacao invalida:", erro)
        return

    test_id = pendencias_confirmacao[id_comando]

    instante_confirmacao = datetime.now().isoformat(
        timespec="milliseconds"
    )

    if fase == "via_a":
        coluna_tempo = "tempo_recebido_via_a"
        coluna_data = "confirmacao_via_a"
        nome_via = "A"
    else:
        coluna_tempo = "tempo_recebido_via_b"
        coluna_data = "confirmacao_via_b"
        nome_via = "B"

    with conectar() as conexao:
        cursor = conexao.cursor()

        cursor.execute(
            f"""
            UPDATE teste_bancada
            SET {coluna_tempo} = ?,
                {coluna_data} = ?
            WHERE id = ?
            """,
            (tempo, instante_confirmacao, test_id)
        )

        cursor.execute("""
            SELECT
                tempo_recebido_via_a,
                tempo_recebido_via_b
            FROM teste_bancada
            WHERE id = ?
        """, (test_id,))

        tempos = cursor.fetchone()

        if tempos and tempos[0] is not None and tempos[1] is not None:

            cursor.execute("""
                UPDATE teste_bancada
                SET tempo_recebido = ?,
                    led_aplicou = 1,
                    observacao = ?
                WHERE id = ?
            """, (
                tempos[0],
                (
                    "ESP32 confirmou inicio das duas fases: "
                    f"Via A={tempos[0]}s; Via B={tempos[1]}s."
                ),
                test_id
            ))

            pendencias_confirmacao.pop(id_comando, None)

            print(
                "CONFIRMACAO COMPLETA: "
                f"Via A={tempos[0]}s; Via B={tempos[1]}s."
            )

            print(
                f"Registro SQLite #{test_id} atualizado."
            )

        else:

            cursor.execute("""
                UPDATE teste_bancada
                SET led_aplicou = 0,
                    observacao = ?
                WHERE id = ?
            """, (
                (
                    f"ESP32 confirmou inicio da Via {nome_via} "
                    f"({tempo}s); aguardando a outra via."
                ),
                test_id
            ))

            print(
                f"Confirmacao recebida: Via {nome_via} iniciou "
                f"verde por {tempo}s. Aguardando outra via."
            )


# ============================================================
# 9. CALLBACK DE CONEXAO MQTT
# ============================================================

def ao_conectar(
    cliente,
    dados_callback,
    flags,
    motivo,
    propriedades
):
    print("\nConectado ao Mosquitto:", motivo)

    if motivo == 0:

        for topico in (
            TOPICO_CENARIO,
            TOPICO_SENSOR,
            TOPICO_CONFIRM
        ):

            resultado, identificador = cliente.subscribe(
                topico,
                qos=1
            )

            if resultado == mqtt.MQTT_ERR_SUCCESS:
                print("Inscrito no topico:", topico)
            else:
                print("Erro ao se inscrever:", topico)

        print("Aguardando cenarios e solicitacoes da ESP32...")

    else:
        print("Falha na conexao MQTT:", motivo)


def ao_desconectar(
    cliente,
    dados_callback,
    motivo,
    propriedades
):
    print("\nATENCAO: desconectado do Mosquitto.")
    print("Motivo:", motivo)


# ============================================================
# 10. RECEBIMENTO DAS MENSAGENS MQTT
# ============================================================

def ao_receber(
    cliente,
    dados_callback,
    mensagem
):
    global cenario_ativo

    inicio = time.perf_counter()

    print("\n" + "=" * 60)
    print("NOVA MENSAGEM MQTT RECEBIDA")
    print("Topico:", mensagem.topic)
    print("=" * 60)

    try:
        conteudo = mensagem.payload.decode(
            "utf-8",
            errors="replace"
        )

        print("Conteudo bruto:", repr(conteudo))

        leitura = json.loads(conteudo)

    except (UnicodeDecodeError, json.JSONDecodeError) as erro:
        print("Erro ao interpretar JSON:", erro)
        return

    if not isinstance(leitura, dict):
        print("Mensagem rejeitada: JSON precisa ser um objeto.")
        return

    # --------------------------------------------------------
    # CONFIRMACAO ENVIADA PELA ESP32
    # --------------------------------------------------------

    if mensagem.topic == TOPICO_CONFIRM:
        processar_confirmacao(leitura)
        return

    # --------------------------------------------------------
    # CENARIO SELECIONADO PELO MENU PYTHON
    # --------------------------------------------------------

    if mensagem.topic == TOPICO_CENARIO:

        try:
            novos_dados = obter_dados_direcionais(leitura)

        except ValueError as erro:
            print("Cenario rejeitado:", erro)
            return

        cenario_ativo = {
            "cenario": str(
                leitura.get("cenario", "cenario_sem_nome")
            ),
            **novos_dados
        }

        print(
            "\nCENARIO ATIVO ATUALIZADO:",
            cenario_ativo["cenario"]
        )

        for campo in CAMPOS_DIRECIONAIS:
            print(
                f"{campo}: {cenario_ativo[campo]}"
            )

        print(
            "Aguardando a proxima solicitacao da ESP32."
        )

        return

    # --------------------------------------------------------
    # SOLICITACAO ENVIADA PELA ESP32
    # --------------------------------------------------------

    if mensagem.topic != TOPICO_SENSOR:
        print("Topico desconhecido. Mensagem ignorada.")
        return

    if cenario_ativo is not None:

        for campo in CAMPOS_DIRECIONAIS:
            leitura[campo] = cenario_ativo[campo]

        leitura["origem_dados"] = (
            cenario_ativo["origem_dados"]
        )

        cenario = cenario_ativo["cenario"]

        print(
            "\nAplicando cenario manual ativo:",
            cenario
        )

    else:

        cenario = "Dados enviados pela ESP32"

        print(
            "\nNenhum cenario manual ativo; usando dados da ESP32."
        )

    try:
        dados = obter_dados_direcionais(leitura)

    except ValueError as erro:
        print("Dados da ESP32 rejeitados:", erro)
        return

    veiculos = sum(
        dados[campo]
        for campo in CAMPOS_DIRECIONAIS
    )

    # --------------------------------------------------------
    # EXECUTAR MODELO
    # --------------------------------------------------------

    try:
        melhor, candidatos = decidir_tempos(dados)

    except Exception as erro:
        print("Erro na execucao do modelo:", erro)
        return

    verde_a = melhor["verde_norte_leste"]
    verde_b = melhor["verde_sul_oeste"]
    espera = melhor["espera_media_prevista_s"]

    processamento_ms = (
        time.perf_counter() - inicio
    ) * 1000.0

    instante = datetime.now().isoformat(
        timespec="milliseconds"
    )

    id_comando = uuid.uuid4().hex

    # --------------------------------------------------------
    # PUBLICAR DECISAO PARA ESP32
    # --------------------------------------------------------

    resposta = {
        "id_comando": id_comando,
        "tempo_verde_s": verde_a,
        "verde_norte_leste": verde_a,
        "verde_sul_oeste": verde_b,
        "espera_media_prevista_s": round(espera, 3)
    }

    resultado_publicacao = cliente.publish(
        TOPICO_CONTROLE,
        json.dumps(resposta),
        qos=1
    )

    if resultado_publicacao.rc != mqtt.MQTT_ERR_SUCCESS:
        print("Falha ao publicar a decisao MQTT.")
        return

    # --------------------------------------------------------
    # REGISTRO CSV
    # --------------------------------------------------------

    linha = {
        "timestamp": instante,
        "cenario": cenario,
        "distancia_cm": leitura.get("distancia_cm", ""),
        "veiculos": veiculos,
        "fila": leitura.get("fila", ""),
        "velocidade_media_m_s": leitura.get(
            "velocidade_media_m_s",
            ""
        ),
        "veiculos_norte_sul": dados["veiculos_norte_sul"],
        "veiculos_sul_norte": dados["veiculos_sul_norte"],
        "veiculos_leste_oeste": dados["veiculos_leste_oeste"],
        "veiculos_oeste_leste": dados["veiculos_oeste_leste"],
        "verde_norte_leste": verde_a,
        "verde_sul_oeste": verde_b,
        "espera_media_prevista_s": round(espera, 3),
        "origem_dados": dados["origem_dados"],
        "tempo_processamento_ms": round(processamento_ms, 2)
    }

    # --------------------------------------------------------
    # REGISTRO SQLITE E VINCULO DA CONFIRMACAO
    # --------------------------------------------------------

    try:
        registrar_ciclo_csv(linha)

        id_teste_bancada = registrar_ciclo_sqlite(
            instante,
            leitura,
            dados,
            veiculos,
            melhor,
            round(processamento_ms, 2),
            id_comando
        )

        pendencias_confirmacao[id_comando] = (
            id_teste_bancada
        )

    except Exception as erro:
        print("Erro ao registrar os dados:", erro)
        return

    # --------------------------------------------------------
    # RESULTADO NO TERMINAL
    # --------------------------------------------------------

    print("\n" + "=" * 60)
    print("DECISAO DO MODELO DE INTELIGENCIA ARTIFICIAL")
    print("=" * 60)

    print("Cenario:", cenario)
    print("Origem dos dados:", dados["origem_dados"])
    print("Total de veiculos:", veiculos)

    print("\nContagens direcionais:")

    for campo in CAMPOS_DIRECIONAIS:
        print(f"{campo}: {dados[campo]}")

    print("Combinacoes avaliadas:", len(candidatos))
    print("Verde Norte/Leste:", verde_a, "segundos")
    print("Verde Sul/Oeste:", verde_b, "segundos")
    print("Espera media prevista:", round(espera, 3), "segundos")
    print("Processamento:", round(processamento_ms, 2), "ms")

    print("\nID do comando:", id_comando)
    print("Resposta publicada:", json.dumps(resposta))
    print("Registro salvo no CSV e SQLite.")
    print("=" * 60)


# ============================================================
# 11. INICIALIZACAO DO CLIENTE MQTT
# ============================================================

cliente = mqtt.Client(
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    client_id="controlador_tcc"
)

cliente.on_connect = ao_conectar
cliente.on_disconnect = ao_desconectar
cliente.on_message = ao_receber


# ============================================================
# 12. EXECUCAO
# ============================================================

print("\n" + "=" * 60)
print("CONTROLADOR DO SEMAFORO INTELIGENTE")
print("=" * 60)

print("ID do experimento:", ID_EXPERIMENTO)
print("Broker MQTT:", BROKER)
print("Porta:", PORTA)
print("Topico de entrada de cenarios:", TOPICO_CENARIO)
print("Topico de entrada da ESP32:", TOPICO_SENSOR)
print("Topico de saida:", TOPICO_CONTROLE)
print("Topico de confirmacao:", TOPICO_CONFIRM)

print("=" * 60)

try:

    cliente.connect(
        BROKER,
        PORTA,
        60
    )

    cliente.loop_forever()

except KeyboardInterrupt:

    print("\nControlador encerrado pelo usuario.")

except Exception as erro:

    print("\nERRO NA EXECUCAO DO CONTROLADOR:", erro)

finally:

    cliente.disconnect()
    cliente.loop_stop()

    print("Conexao MQTT encerrada.")
