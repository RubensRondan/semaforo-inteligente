
"""
Controlador MQTT - Semaforo Inteligente (TCC).

Recebe dados direcionais pelo MQTT, utiliza um modelo
RandomForestRegressor para avaliar 16 combinacoes de tempos
verdes e publica a melhor decisao.

Registra as decisoes no SQLite e em CSV.

Inclui diagnostico do conteudo bruto recebido pelo MQTT.
"""

import csv
import json
import math
import os
import time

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

TOPICO_SENSOR = os.environ.get(
    "MQTT_TOPICO_SENSOR",
    "tcc/semaforo/sensor"
)

TOPICO_CONTROLE = os.environ.get(
    "MQTT_TOPICO_CONTROLE",
    "tcc/semaforo/controle"
)

CAMINHO_MODELO = os.environ.get(
    "CAMINHO_MODELO",
    "modelo_ia_otimizador.joblib"
)

ARQUIVO_REGISTRO = Path(
    os.environ.get(
        "ARQUIVO_REGISTRO",
        "registro_ciclos.csv"
    )
)

TEMPOS_VERDE = [10, 20, 30, 42]

VARIAVEIS_ESPERADAS = [
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
    "verde_norte_leste",
    "verde_sul_oeste",
]

CAMPOS_DIRECIONAIS = [
    "veiculos_norte_sul",
    "veiculos_sul_norte",
    "veiculos_leste_oeste",
    "veiculos_oeste_leste",
]

CAMPOS_REGISTRO = [
    "timestamp",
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


# ============================================================
# 2. INICIALIZACAO DO BANCO E DO MODELO
# ============================================================

print("\nInicializando controlador MQTT...")

criar_banco()

if not Path(CAMINHO_MODELO).exists():
    raise FileNotFoundError(
        f"Arquivo do modelo nao encontrado: {CAMINHO_MODELO}"
    )

pacote_modelo = joblib.load(CAMINHO_MODELO)

if not isinstance(pacote_modelo, dict):
    raise ValueError(
        "O arquivo nao contem o pacote esperado do modelo."
    )

if "modelo" not in pacote_modelo:
    raise ValueError(
        "O pacote nao possui a chave 'modelo'."
    )

if "variaveis_entrada" not in pacote_modelo:
    raise ValueError(
        "O pacote nao possui a chave 'variaveis_entrada'."
    )

modelo = pacote_modelo["modelo"]

variaveis_modelo = pacote_modelo["variaveis_entrada"]

for variavel in VARIAVEIS_ESPERADAS:
    if variavel not in variaveis_modelo:
        raise ValueError(
            f"Variavel ausente no modelo: {variavel}"
        )

print("\nModelo de IA carregado:", CAMINHO_MODELO)
print(
    "Algoritmo:",
    pacote_modelo.get("algoritmo", "Nao informado")
)
print(
    "Registros de treinamento:",
    pacote_modelo.get("registros_treinamento", "Nao informado")
)


# ============================================================
# 3. CRIACAO DO EXPERIMENTO
# ============================================================

def criar_experimento():
    """Cria uma sessao de experimento no banco SQLite."""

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
            "Otimizacao de dois tempos verdes com dados direcionais"
        ))

        return cursor.lastrowid


ID_EXPERIMENTO = criar_experimento()


# ============================================================
# 4. VALIDACAO DAS CONTAGENS
# ============================================================

def validar_contagem(valor, nome):
    """Verifica se a contagem e um inteiro nao negativo."""

    if isinstance(valor, bool):
        raise ValueError(
            f"{nome} nao pode ser booleano."
        )

    try:
        numero = float(valor)
    except (TypeError, ValueError):
        raise ValueError(
            f"{nome} precisa ser numerico."
        )

    if not math.isfinite(numero):
        raise ValueError(
            f"{nome} precisa ser um numero finito."
        )

    if numero < 0 or not numero.is_integer():
        raise ValueError(
            f"{nome} precisa ser um inteiro nao negativo."
        )

    return int(numero)


def obter_dados_direcionais(leitura):
    """Extrai e valida as quatro contagens direcionais."""

    dados = {}

    for campo in CAMPOS_DIRECIONAIS:

        if campo not in leitura:
            raise ValueError(
                f"Campo obrigatorio ausente na mensagem MQTT: {campo}"
            )

        dados[campo] = validar_contagem(
            leitura[campo],
            campo
        )

    origem = leitura.get(
        "origem_dados",
        "simulado"
    )

    if origem not in ("simulado", "medido"):
        raise ValueError(
            "origem_dados deve ser 'simulado' ou 'medido'."
        )

    dados["origem_dados"] = origem

    return dados


# ============================================================
# 5. DECISAO DO MODELO DE IA
# ============================================================

def decidir_tempos(dados):
    """
    Avalia as 16 combinacoes de tempos verdes.

    O modelo estima a espera media para cada combinacao.
    A menor previsao determina a decisao.
    """

    candidatos = []

    for verde_norte_leste in TEMPOS_VERDE:

        for verde_sul_oeste in TEMPOS_VERDE:

            entrada = {
                "veiculos_norte_sul":
                    dados["veiculos_norte_sul"],

                "veiculos_sul_norte":
                    dados["veiculos_sul_norte"],

                "veiculos_leste_oeste":
                    dados["veiculos_leste_oeste"],

                "veiculos_oeste_leste":
                    dados["veiculos_oeste_leste"],

                "verde_norte_leste":
                    verde_norte_leste,

                "verde_sul_oeste":
                    verde_sul_oeste,
            }

            tabela_entrada = pd.DataFrame(
                [entrada],
                columns=variaveis_modelo
            )

            espera_prevista = float(
                modelo.predict(tabela_entrada)[0]
            )

            if not math.isfinite(espera_prevista):
                raise ValueError(
                    "O modelo retornou uma previsao invalida."
                )

            candidatos.append({
                "verde_norte_leste": verde_norte_leste,
                "verde_sul_oeste": verde_sul_oeste,
                "espera_media_prevista_s": espera_prevista,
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
    """
    Verifica se o CSV existente possui o cabecalho esperado.

    Se o arquivo antigo tiver colunas diferentes, utiliza
    um novo arquivo para preservar os registros anteriores.
    """

    global ARQUIVO_REGISTRO

    if ARQUIVO_REGISTRO.exists():

        with ARQUIVO_REGISTRO.open(
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as arquivo:

            cabecalho = next(
                csv.reader(arquivo),
                []
            )

        if cabecalho != CAMPOS_REGISTRO:

            ARQUIVO_REGISTRO = Path(
                "registro_ciclos_ia.csv"
            )

            print(
                "Aviso: CSV antigo possui colunas diferentes."
            )

            print(
                "Novo registro sera salvo em:",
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
    processamento_ms
):

    verde_norte_leste = melhor["verde_norte_leste"]
    verde_sul_oeste = melhor["verde_sul_oeste"]

    espera_prevista = (
        melhor["espera_media_prevista_s"]
    )

    fila = leitura.get("fila")

    velocidade = leitura.get(
        "velocidade_media_m_s"
    )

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
            verde_norte_leste,
            "Norte/Leste + Sul/Oeste",
            dados["veiculos_norte_sul"],
            dados["veiculos_sul_norte"],
            dados["veiculos_leste_oeste"],
            dados["veiculos_oeste_leste"],
            verde_norte_leste,
            verde_sul_oeste,
            espera_prevista,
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
                tempo_processamento_ms
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ID_EXPERIMENTO,
            instante,
            "Decisao MQTT com modelo de IA",
            leitura.get("distancia_cm"),
            veiculos,
            fila,
            velocidade,
            verde_norte_leste,
            None,
            None,
            "Decisao publicada; confirmacao da aplicacao pela ESP32 ainda nao recebida.",
            dados["veiculos_norte_sul"],
            dados["veiculos_sul_norte"],
            dados["veiculos_leste_oeste"],
            dados["veiculos_oeste_leste"],
            verde_norte_leste,
            verde_sul_oeste,
            espera_prevista,
            dados["origem_dados"],
            processamento_ms
        ))


# ============================================================
# 8. CONEXAO MQTT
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

        resultado, identificador = cliente.subscribe(
            TOPICO_SENSOR
        )

        if resultado == mqtt.MQTT_ERR_SUCCESS:

            print(
                "Inscrito no topico:",
                TOPICO_SENSOR
            )

            print(
                "Aguardando mensagens MQTT..."
            )

        else:

            print(
                "Erro ao se inscrever no topico:",
                resultado
            )

    else:

        print(
            "Falha na conexao MQTT:",
            motivo
        )


def ao_desconectar(
    cliente,
    dados_callback,
    motivo,
    propriedades
):

    print(
        "\nATENCAO: desconectado do Mosquitto."
    )

    print(
        "Motivo da desconexao:",
        motivo
    )


# ============================================================
# 9. RECEBIMENTO DAS MENSAGENS MQTT
# ============================================================

def ao_receber(
    cliente,
    dados_callback,
    mensagem
):

    inicio = time.perf_counter()

    print("\n")
    print("=" * 60)
    print("NOVA MENSAGEM MQTT RECEBIDA")
    print("=" * 60)

    print(
        "Topico:",
        mensagem.topic
    )

    print(
        "Tamanho:",
        len(mensagem.payload),
        "bytes"
    )

    # --------------------------------------------------------
    # 9.1 DIAGNOSTICO DO CONTEUDO BRUTO
    # --------------------------------------------------------

    try:

        conteudo = mensagem.payload.decode(
            "utf-8",
            errors="replace"
        )

    except Exception as erro:

        print(
            "Erro ao decodificar mensagem:",
            erro
        )

        return

    print("\nCONTEUDO BRUTO RECEBIDO:")
    print(repr(conteudo))

    # --------------------------------------------------------
    # 9.2 CONVERSAO JSON
    # --------------------------------------------------------

    try:

        leitura = json.loads(conteudo)

    except json.JSONDecodeError as erro:

        print("\nERRO: JSON INVALIDO.")
        print("Detalhe:", erro)
        print("Mensagem recebida:", repr(conteudo))
        print("A mensagem foi rejeitada.")
        print("=" * 60)

        return

    if not isinstance(leitura, dict):

        print(
            "Erro: a mensagem JSON precisa ser um objeto."
        )

        return

    print("\nJSON interpretado corretamente.")

    # --------------------------------------------------------
    # 9.3 VALIDACAO DAS CONTAGENS
    # --------------------------------------------------------

    try:

        dados = obter_dados_direcionais(leitura)

    except ValueError as erro:

        print(
            "\nERRO NA VALIDACAO DOS DADOS:",
            erro
        )

        print("Mensagem rejeitada.")
        print("=" * 60)

        return

    # --------------------------------------------------------
    # 9.4 SOMA DOS VEICULOS
    # --------------------------------------------------------

    veiculos = sum(
        dados[campo]
        for campo in CAMPOS_DIRECIONAIS
    )

    # --------------------------------------------------------
    # 9.5 DECISAO DO MODELO
    # --------------------------------------------------------

    try:

        melhor, candidatos = decidir_tempos(dados)

    except Exception as erro:

        print(
            "\nERRO NA EXECUCAO DO MODELO:",
            erro
        )

        print("=" * 60)

        return

    verde_norte_leste = (
        melhor["verde_norte_leste"]
    )

    verde_sul_oeste = (
        melhor["verde_sul_oeste"]
    )

    espera_prevista = (
        melhor["espera_media_prevista_s"]
    )

    processamento_ms = (
        time.perf_counter() - inicio
    ) * 1000.0

    instante = datetime.now().isoformat(
        timespec="milliseconds"
    )

    # --------------------------------------------------------
    # 9.6 RESPOSTA MQTT
    # --------------------------------------------------------

    resposta = {

        # Compatibilidade temporaria com o firmware antigo.
        "tempo_verde_s": verde_norte_leste,

        "verde_norte_leste": verde_norte_leste,

        "verde_sul_oeste": verde_sul_oeste,

        "espera_media_prevista_s": round(
            espera_prevista,
            3
        )
    }

    try:

        resultado_publicacao = cliente.publish(
            TOPICO_CONTROLE,
            json.dumps(resposta),
            qos=1
        )

        if resultado_publicacao.rc != mqtt.MQTT_ERR_SUCCESS:

            raise RuntimeError(
                "Falha ao publicar a decisao MQTT."
            )

    except Exception as erro:

        print(
            "\nERRO NA PUBLICACAO MQTT:",
            erro
        )

        return

    # --------------------------------------------------------
    # 9.7 REGISTRO CSV
    # --------------------------------------------------------

    linha = {

        "timestamp": instante,

        "distancia_cm":
            leitura.get("distancia_cm", ""),

        "veiculos": veiculos,

        "fila":
            leitura.get("fila", ""),

        "velocidade_media_m_s":
            leitura.get("velocidade_media_m_s", ""),

        "veiculos_norte_sul":
            dados["veiculos_norte_sul"],

        "veiculos_sul_norte":
            dados["veiculos_sul_norte"],

        "veiculos_leste_oeste":
            dados["veiculos_leste_oeste"],

        "veiculos_oeste_leste":
            dados["veiculos_oeste_leste"],

        "verde_norte_leste":
            verde_norte_leste,

        "verde_sul_oeste":
            verde_sul_oeste,

        "espera_media_prevista_s":
            round(espera_prevista, 3),

        "origem_dados":
            dados["origem_dados"],

        "tempo_processamento_ms":
            round(processamento_ms, 2)
    }

    # --------------------------------------------------------
    # 9.8 REGISTRO SQLITE
    # --------------------------------------------------------

    try:

        registrar_ciclo_csv(linha)

        registrar_ciclo_sqlite(
            instante,
            leitura,
            dados,
            veiculos,
            melhor,
            round(processamento_ms, 2)
        )

    except Exception as erro:

        print(
            "\nERRO AO REGISTRAR OS DADOS:",
            erro
        )

        return

    # --------------------------------------------------------
    # 9.9 RESULTADO NO TERMINAL
    # --------------------------------------------------------

    print("\n")
    print("=" * 60)
    print("DECISAO DO MODELO DE INTELIGENCIA ARTIFICIAL")
    print("=" * 60)

    print(
        "Origem dos dados:",
        dados["origem_dados"]
    )

    print(
        "Total de veiculos:",
        veiculos
    )

    print("\nContagens direcionais:")

    for campo in CAMPOS_DIRECIONAIS:

        print(
            campo,
            ":",
            dados[campo]
        )

    print(
        "\nCombinacoes avaliadas:",
        len(candidatos)
    )

    print(
        "Tempo verde Norte/Leste:",
        verde_norte_leste,
        "segundos"
    )

    print(
        "Tempo verde Sul/Oeste:",
        verde_sul_oeste,
        "segundos"
    )

    print(
        "Espera media prevista:",
        round(espera_prevista, 3),
        "segundos"
    )

    print(
        "Processamento:",
        round(processamento_ms, 2),
        "ms"
    )

    print(
        "\nResposta publicada:",
        json.dumps(resposta)
    )

    print(
        "\nRegistro salvo no CSV e SQLite."
    )

    print("=" * 60)


# ============================================================
# 10. INICIALIZACAO DO CLIENTE
# ============================================================

cliente = mqtt.Client(
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    client_id="controlador_tcc"
)

cliente.on_connect = ao_conectar

cliente.on_disconnect = ao_desconectar

cliente.on_message = ao_receber


# ============================================================
# 11. EXECUCAO
# ============================================================

print("\n" + "=" * 60)
print("CONTROLADOR DO SEMAFORO INTELIGENTE")
print("=" * 60)

print(
    "ID do experimento:",
    ID_EXPERIMENTO
)

print(
    "Broker MQTT:",
    BROKER
)

print(
    "Porta:",
    PORTA
)

print(
    "Topico de entrada:",
    TOPICO_SENSOR
)

print(
    "Topico de saida:",
    TOPICO_CONTROLE
)

print("=" * 60)

try:

    cliente.connect(
        BROKER,
        PORTA,
        60
    )

    cliente.loop_forever()

except KeyboardInterrupt:

    print(
        "\nControlador encerrado pelo usuario."
    )

except Exception as erro:

    print(
        "\nERRO NA EXECUCAO DO CONTROLADOR:",
        erro
    )

finally:

    cliente.disconnect()

    cliente.loop_stop()

    print(
        "Conexao MQTT encerrada."
    )
