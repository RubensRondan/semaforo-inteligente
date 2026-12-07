
"""
GERADOR DO CENARIO D - DIA TIPICO
TCC: Semaforo Inteligente com Random Forest e SUMO

Caracteristicas:
- 9 intervalos de 600 segundos.
- Perfil horario hipotetico.
- Fluxos exponenciais (processo de Poisson).
- Quatro direcoes de trafego.
- Taxas variaveis conforme o horario representado.
- IDs de rotas compativeis com as variaveis direcionais
  utilizadas pelo modelo Random Forest.

IMPORTANTE:
O perfil horario e hipotetico e foi definido pelos autores
para demonstrar a adaptacao do controlador.
Nao corresponde a contagens reais de transito.
"""

import xml.etree.ElementTree as ET
from pathlib import Path


# ============================================================
# 1. CONFIGURACOES GERAIS
# ============================================================

PASTA_PROJETO = Path(__file__).resolve().parent

ARQUIVO_SAIDA = PASTA_PROJETO / "rotas_D_dia_tipico.rou.xml"

DURACAO_INTERVALO = 600

TOTAL_INTERVALOS = 9

DURACAO_TOTAL = DURACAO_INTERVALO * TOTAL_INTERVALOS


# ============================================================
# 2. ROTAS E DIRECOES
# ============================================================

# Os IDs das rotas seguem os nomes esperados pelo Random Forest.

ROTAS = {
    "norte_sul": {
        "edges": "norte_centro centro_sul",
        "via": "NS"
    },

    "sul_norte": {
        "edges": "sul_centro centro_norte",
        "via": "NS"
    },

    "leste_oeste": {
        "edges": "leste_centro centro_oeste",
        "via": "LO"
    },

    "oeste_leste": {
        "edges": "oeste_centro centro_leste",
        "via": "LO"
    }
}


# ============================================================
# 3. TIPO DE VEICULO
# ============================================================

TIPO_VEICULO = {
    "accel": 1.0,
    "decel": 4.5,
    "sigma": 0.5,
    "length": 5.0,
    "maxSpeed": 25.0
}


# ============================================================
# 4. PERFIL HORARIO HIPOTETICO
# ============================================================

# Taxas em veiculos por hora, POR DIRECAO.
#
# NS:
#   norte_sul e sul_norte recebem a mesma taxa.
#
# LO:
#   leste_oeste e oeste_leste recebem a mesma taxa.

PERFIL_HORARIO = [
    {
        "hora": "06h-07h",
        "begin": 0,
        "end": 600,
        "NS": 700,
        "LO": 150
    },
    {
        "hora": "07h-08h",
        "begin": 600,
        "end": 1200,
        "NS": 700,
        "LO": 150
    },
    {
        "hora": "08h-09h",
        "begin": 1200,
        "end": 1800,
        "NS": 700,
        "LO": 150
    },
    {
        "hora": "11h-12h",
        "begin": 1800,
        "end": 2400,
        "NS": 400,
        "LO": 200
    },
    {
        "hora": "12h-13h",
        "begin": 2400,
        "end": 3000,
        "NS": 400,
        "LO": 200
    },
    {
        "hora": "13h-14h",
        "begin": 3000,
        "end": 3600,
        "NS": 400,
        "LO": 200
    },
    {
        "hora": "17h-18h",
        "begin": 3600,
        "end": 4200,
        "NS": 150,
        "LO": 250
    },
    {
        "hora": "18h-19h",
        "begin": 4200,
        "end": 4800,
        "NS": 150,
        "LO": 250
    },
    {
        "hora": "19h-20h",
        "begin": 4800,
        "end": 5400,
        "NS": 150,
        "LO": 250
    }
]


# ============================================================
# 5. VALIDAR CONFIGURACAO
# ============================================================

def validar_perfil():

    if len(PERFIL_HORARIO) != TOTAL_INTERVALOS:
        raise ValueError(
            "Quantidade incorreta de intervalos horarios."
        )

    for indice, intervalo in enumerate(PERFIL_HORARIO):

        if intervalo["end"] - intervalo["begin"] != DURACAO_INTERVALO:
            raise ValueError(
                f"Duracao incorreta no intervalo {intervalo['hora']}."
            )

        if indice > 0:

            anterior = PERFIL_HORARIO[indice - 1]

            if intervalo["begin"] != anterior["end"]:
                raise ValueError(
                    "Existem lacunas ou sobreposicoes no tempo simulado."
                )

        for via in ("NS", "LO"):

            if intervalo[via] <= 0:
                raise ValueError(
                    f"Taxa invalida para {via} em {intervalo['hora']}."
                )

    if PERFIL_HORARIO[0]["begin"] != 0:
        raise ValueError("A simulacao precisa comecar em zero.")

    if PERFIL_HORARIO[-1]["end"] != DURACAO_TOTAL:
        raise ValueError("Duracao total inconsistente.")


# ============================================================
# 6. CRIAR ESTRUTURA XML
# ============================================================

def criar_estrutura_xml():

    raiz = ET.Element("routes")

    # Tipo de veiculo utilizado nos experimentos anteriores.

    ET.SubElement(
        raiz,
        "vType",
        {
            "id": "carro",
            "accel": str(TIPO_VEICULO["accel"]),
            "decel": str(TIPO_VEICULO["decel"]),
            "sigma": str(TIPO_VEICULO["sigma"]),
            "length": str(TIPO_VEICULO["length"]),
            "maxSpeed": str(TIPO_VEICULO["maxSpeed"])
        }
    )

    # Declaracao das quatro rotas.

    for identificador, dados in ROTAS.items():

        ET.SubElement(
            raiz,
            "route",
            {
                "id": identificador,
                "edges": dados["edges"]
            }
        )

    return raiz


# ============================================================
# 7. GERAR FLUXOS VARIAVEIS
# ============================================================

def adicionar_fluxos(raiz):

    total_esperado = 0.0

    resumo = []

    # Os fluxos sao inseridos em ordem cronologica,
    # conforme a exigencia de ordenacao do SUMO.

    for numero, intervalo in enumerate(PERFIL_HORARIO, start=1):

        print("\n" + "=" * 65)

        print(
            f"INTERVALO {numero}: {intervalo['hora']}"
        )

        print(
            f"Tempo SUMO: {intervalo['begin']}s "
            f"ate {intervalo['end']}s"
        )

        total_intervalo = 0.0

        for identificador, dados_rota in ROTAS.items():

            via = dados_rota["via"]

            veiculos_hora = intervalo[via]

            # Conversao de veiculos/hora para veiculos/segundo.

            taxa_segundo = veiculos_hora / 3600.0

            # Quantidade teoricamente esperada no intervalo.

            esperado = (
                veiculos_hora
                * DURACAO_INTERVALO
                / 3600.0
            )

            total_intervalo += esperado

            # ID unico para cada fluxo e intervalo.

            identificador_fluxo = (
                f"D_{identificador}_intervalo_{numero:02d}"
            )

            ET.SubElement(
                raiz,
                "flow",
                {
                    "id": identificador_fluxo,
                    "type": "carro",
                    "route": identificador,
                    "begin": str(intervalo["begin"]),
                    "end": str(intervalo["end"]),
                    "period": f"exp({taxa_segundo:.10f})"
                }
            )

            print(
                f"{identificador:15} | "
                f"{veiculos_hora:4} veiculos/h | "
                f"esperado: {esperado:6.2f}"
            )

        total_esperado += total_intervalo

        resumo.append({
            "hora": intervalo["hora"],
            "total_esperado": total_intervalo,
            "NS": intervalo["NS"],
            "LO": intervalo["LO"]
        })

        print(
            f"Total esperado no intervalo: "
            f"{total_intervalo:.2f} veiculos"
        )

    return total_esperado, resumo


# ============================================================
# 8. SALVAR ARQUIVO XML
# ============================================================

def salvar_xml(raiz):

    arvore = ET.ElementTree(raiz)

    ET.indent(
        arvore,
        space="    "
    )

    arvore.write(
        ARQUIVO_SAIDA,
        encoding="UTF-8",
        xml_declaration=True
    )

    print("\nArquivo XML criado com sucesso:")
    print(ARQUIVO_SAIDA.resolve())


# ============================================================
# 9. APRESENTAR RESUMO
# ============================================================

def apresentar_resumo(total_esperado, resumo):

    print("\n")
    print("=" * 65)
    print("RESUMO DO CENARIO D - DIA TIPICO")
    print("=" * 65)

    print("Intervalos:", TOTAL_INTERVALOS)

    print("Duracao por intervalo:", DURACAO_INTERVALO, "segundos")

    print("Duracao total:", DURACAO_TOTAL, "segundos")

    print("\nDEMANDA ESPERADA POR PERIODO")

    for item in resumo:

        print(
            f"{item['hora']:10} | "
            f"NS: {item['NS']:3} veh/h | "
            f"LO: {item['LO']:3} veh/h | "
            f"Total esperado: {item['total_esperado']:.2f}"
        )

    print("\nTOTAL TEORICO ESPERADO:")

    print(f"{total_esperado:.2f} veiculos")

    print("\nAVISO METODOLOGICO:")

    print(
        "O perfil horario e hipotetico, definido pelos "
        "autores para demonstrar a adaptacao; "
        "nao corresponde a contagens reais."
    )

    print("\n" + "=" * 65)


# ============================================================
# 10. EXECUCAO PRINCIPAL
# ============================================================

def main():

    print("=" * 65)
    print("GERADOR DE FLUXOS - CENARIO D")
    print("PERFIL HORARIO HIPOTETICO")
    print("=" * 65)

    validar_perfil()

    raiz = criar_estrutura_xml()

    total_esperado, resumo = adicionar_fluxos(raiz)

    salvar_xml(raiz)

    apresentar_resumo(
        total_esperado,
        resumo
    )


if __name__ == "__main__":

    main()
