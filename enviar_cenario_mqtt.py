
import json
import paho.mqtt.client as mqtt

BROKER = "127.0.0.1"
PORTA = 1883
TOPICO = "tcc/semaforo/cenario"

CENARIOS = {
    "1": {
        "nome": "Baixo equilibrado",
        "veiculos_norte_sul": 5,
        "veiculos_sul_norte": 5,
        "veiculos_leste_oeste": 5,
        "veiculos_oeste_leste": 5,
    },
    "2": {
        "nome": "Moderado equilibrado",
        "veiculos_norte_sul": 10,
        "veiculos_sul_norte": 10,
        "veiculos_leste_oeste": 10,
        "veiculos_oeste_leste": 10,
    },
    "3": {
        "nome": "Alto equilibrado",
        "veiculos_norte_sul": 15,
        "veiculos_sul_norte": 15,
        "veiculos_leste_oeste": 15,
        "veiculos_oeste_leste": 15,
    },
    "4": {
        "nome": "Alto Norte/Leste prioritario",
        "veiculos_norte_sul": 21,
        "veiculos_sul_norte": 9,
        "veiculos_leste_oeste": 21,
        "veiculos_oeste_leste": 9,
    },
    "5": {
        "nome": "Alto Norte prioritario",
        "veiculos_norte_sul": 33,
        "veiculos_sul_norte": 9,
        "veiculos_leste_oeste": 9,
        "veiculos_oeste_leste": 9,
    },
    "6": {
        "nome": "Moderado Norte prioritario",
        "veiculos_norte_sul": 22,
        "veiculos_sul_norte": 6,
        "veiculos_leste_oeste": 6,
        "veiculos_oeste_leste": 6,
    },
}


def main():
    cliente = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="seletor_cenarios_tcc"
    )

    try:
        cliente.connect(BROKER, PORTA, 60)
        cliente.loop_start()

        while True:
            print("\n" + "=" * 50)
            print("SELECAO DE CENARIO DE TRAFEGO")
            print("=" * 50)

            for codigo, cenario in CENARIOS.items():
                total = sum(
                    valor for chave, valor in cenario.items()
                    if chave.startswith("veiculos_")
                )
                print(f"{codigo} - {cenario['nome']} ({total} veiculos)")

            print("0 - Sair")

            escolha = input("\nEscolha um cenario: ").strip()

            if escolha == "0":
                break

            if escolha not in CENARIOS:
                print("Opcao invalida.")
                continue

            selecionado = CENARIOS[escolha]

            mensagem = {
                "cenario": selecionado["nome"],
                "origem_dados": "simulado",
                "veiculos_norte_sul": selecionado["veiculos_norte_sul"],
                "veiculos_sul_norte": selecionado["veiculos_sul_norte"],
                "veiculos_leste_oeste": selecionado["veiculos_leste_oeste"],
                "veiculos_oeste_leste": selecionado["veiculos_oeste_leste"],
            }

            resultado = cliente.publish(
                TOPICO,
                json.dumps(mensagem),
                qos=1
            )

            resultado.wait_for_publish()

            if resultado.rc == mqtt.MQTT_ERR_SUCCESS:
                print("\nCenario enviado com sucesso!")
                print(json.dumps(mensagem, indent=4, ensure_ascii=False))
                print("Aguardando a decisao da IA no controlador...")
            else:
                print("Falha ao enviar o cenario.")

    except Exception as erro:
        print("\nErro MQTT:", erro)

    finally:
        cliente.loop_stop()
        cliente.disconnect()
        print("\nSeletor encerrado.")


if __name__ == "__main__":
    main()
