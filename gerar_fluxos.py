DURACAO_S = 600

ARQUIVO_SAIDA = {
    "A_baixo": "rotas_A_baixo.rou.xml",
    "B_medio": "rotas_B_medio.rou.xml",
    "C_alto": "rotas_C_alto.rou.xml"
}

ROTAS = {
    "N_S": ("norte_centro", "centro_sul"),
    "S_N": ("sul_centro", "centro_norte"),
    "L_O": ("leste_centro", "centro_oeste"),
    "O_L": ("oeste_centro", "centro_leste")
}

VIA = {
    "N_S": "NS",
    "S_N": "NS",
    "L_O": "LO",
    "O_L": "LO"
}

CENARIOS = {
    "A_baixo": {"NS": 150, "LO": 150},
    "B_medio": {"NS": 400, "LO": 200},
    "C_alto": {"NS": 700, "LO": 250}
}

TIPO_VEICULO = {
    "accel": 1.0,
    "decel": 4.5,
    "sigma": 0.5,
    "length": 5.0,
    "maxSpeed": 25.0
}


def gerar(nome_cenario, taxas):
    arquivo = ARQUIVO_SAIDA[nome_cenario]

    linhas = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<routes>',
        (
            '<vType id="carro" '
            f'accel="{TIPO_VEICULO["accel"]}" '
            f'decel="{TIPO_VEICULO["decel"]}" '
            f'sigma="{TIPO_VEICULO["sigma"]}" '
            f'length="{TIPO_VEICULO["length"]}" '
            f'maxSpeed="{TIPO_VEICULO["maxSpeed"]}"/>'
        )
    ]

    total_esperado = 0

    for rid, (origem, destino) in ROTAS.items():
        grupo = VIA[rid]
        veiculos_hora = taxas[grupo]

        # SUMO espera a taxa de veículos por segundo em exp(X).
        taxa_veiculos_segundo = veiculos_hora / 3600.0

        esperado = veiculos_hora * DURACAO_S / 3600.0
        total_esperado += esperado

        linhas.append(
            f'<route id="{rid}" edges="{origem} {destino}"/>'
        )

        linhas.append(
            f'<flow id="f_{rid}" '
            f'type="carro" '
            f'route="{rid}" '
            f'begin="0" '
            f'end="{DURACAO_S}" '
            f'period="exp({taxa_veiculos_segundo:.8f})"/>'
        )

        print(
            f"{rid}: {veiculos_hora} veículos/h "
            f"| taxa: {taxa_veiculos_segundo:.8f} veículos/s "
            f"| esperado em {DURACAO_S}s: {esperado:.2f}"
        )

    linhas.append("</routes>")

    with open(arquivo, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas))

    print(f"\nArquivo gerado: {arquivo}")
    print(f"Total esperado no cenário: {total_esperado:.2f} veículos")
    print("-" * 60)


def main():
    print("GERAÇÃO DOS FLUXOS DE VEÍCULOS")
    print(f"Duração da inserção: {DURACAO_S} segundos")
    print("=" * 60)

    for nome_cenario, taxas in CENARIOS.items():
        print(f"\nCenário: {nome_cenario}")
        gerar(nome_cenario, taxas)

    print("\nTodos os arquivos foram gerados.")


if __name__ == "__main__":
    main()