
"""
Gera arquivos de rotas do SUMO com fluxo estocástico de veículos.

São gerados três cenários:
- A_baixo: fluxo baixo
- B_medio: fluxo médio
- C_alto: fluxo alto

Os veículos chegam de maneira aleatória durante 600 segundos.

COMO USAR:
1) Execute: python gerar_fluxos.py
2) Serão criados três arquivos:
   - rotas_A_baixo.rou.xml
   - rotas_B_medio.rou.xml
   - rotas_C_alto.rou.xml
"""

# ==========================================
# CONFIGURACOES DAS ROTAS
# ==========================================

ROTAS = {
    "N_S": "norte_centro centro_sul",
    "S_N": "sul_centro centro_norte",
    "L_O": "leste_centro centro_oeste",
    "O_L": "oeste_centro centro_leste",
}

# Agrupamento das direcoes por via
VIA = {
    "N_S": "NS",
    "S_N": "NS",
    "L_O": "LO",
    "O_L": "LO",
}

# ==========================================
# CENARIOS DE FLUXO
# ==========================================

# Taxas expressas em veiculos por hora,
# aplicadas individualmente a cada direcao
# pertencente a respectiva via.

CENARIOS = {
    "A_baixo": {
        "NS": 150,
        "LO": 150,
    },

    "B_medio": {
        "NS": 400,
        "LO": 200,
    },

    "C_alto": {
        "NS": 700,
        "LO": 250,
    },
}

# Tempo durante o qual novos veiculos
# podem ser inseridos na simulacao.
DURACAO_S = 600

# ==========================================
# CARACTERISTICAS DOS VEICULOS
# ==========================================

# Valores preservados do rotas.rou.xml original.

TIPO_VEICULO = {
    "id": "carro",
    "accel": "1.0",
    "decel": "4.5",
    "sigma": "0.5",
    "length": "5",
    "maxSpeed": "25",
}

# ==========================================
# VALIDACAO DAS CONFIGURACOES
# ==========================================

def validar_configuracoes():

    if DURACAO_S <= 0:
        raise ValueError("A duracao precisa ser maior que zero.")

    if set(ROTAS.keys()) != set(VIA.keys()):
        raise ValueError(
            "As rotas definidas em ROTAS e VIA precisam corresponder."
        )

    for nome_cenario, taxas in CENARIOS.items():

        for via in ("NS", "LO"):

            if via not in taxas:
                raise ValueError(
                    f"Taxa da via {via} ausente no cenario {nome_cenario}."
                )

            if taxas[via] < 0:
                raise ValueError(
                    f"Taxa negativa encontrada no cenario {nome_cenario}."
                )


# ==========================================
# GERAR ARQUIVO DE ROTAS
# ==========================================

def gerar(nome, taxas):

    linhas = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<routes xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        'xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/routes_file.xsd">',
        "",
        "    <!-- Tipo de veiculo preservado do projeto original -->",
        (
            f'    <vType id="{TIPO_VEICULO["id"]}" '
            f'accel="{TIPO_VEICULO["accel"]}" '
            f'decel="{TIPO_VEICULO["decel"]}" '
            f'sigma="{TIPO_VEICULO["sigma"]}" '
            f'length="{TIPO_VEICULO["length"]}" '
            f'maxSpeed="{TIPO_VEICULO["maxSpeed"]}"/>'
        ),
        "",
        "    <!-- Rotas do cruzamento -->",
    ]

    # Registrar as quatro rotas
    for rid, edges in ROTAS.items():

        linhas.append(
            f'    <route id="{rid}" edges="{edges}"/>'
        )

    linhas.append("")
    linhas.append("    <!-- Fluxos estocasticos de veiculos -->")

    # Criar um fluxo para cada direcao
    for rid in ROTAS:

        vph = taxas[VIA[rid]]

        # Converter veiculos por hora em probabilidade
        # de chegada por segundo.
        probabilidade = vph / 3600.0

        linhas.append(
            f'    <flow id="f_{rid}" '
            f'type="carro" '
            f'route="{rid}" '
            f'begin="0" '
            f'end="{DURACAO_S}" '
            f'probability="{probabilidade:.6f}" '
            f'departLane="best" '
            f'departSpeed="max"/>'
        )

    linhas.append("")
    linhas.append("</routes>")

    # Salvar arquivo XML
    arquivo = f"rotas_{nome}.rou.xml"

    with open(arquivo, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\n")

    # Calcular a quantidade media esperada por direcao
    esperado = {}

    for rid in ROTAS:

        taxa = taxas[VIA[rid]]

        esperado[rid] = round(
            taxa * DURACAO_S / 3600
        )

    print("\nCenario gerado:", nome)
    print("Arquivo:", arquivo)
    print("Duracao de insercao:", DURACAO_S, "segundos")
    print("Veiculos esperados por direcao (media):")

    for rota, quantidade in esperado.items():
        print(f"  {rota}: aproximadamente {quantidade}")

    print(
        "Total esperado:",
        sum(esperado.values()),
        "veiculos"
    )


# ==========================================
# EXECUCAO PRINCIPAL
# ==========================================

if __name__ == "__main__":

    validar_configuracoes()

    print("======================================")
    print("GERADOR DE FLUXOS ESTOCASTICOS - SUMO")
    print("======================================")

    for nome, taxas in CENARIOS.items():

        gerar(nome, taxas)

    print("\n======================================")
    print("GERACAO CONCLUIDA!")
    print("======================================")
    print("Foram criados 3 arquivos de rotas.")
