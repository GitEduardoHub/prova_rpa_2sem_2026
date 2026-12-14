import sys
from typing import Any
from config.settings import carregar_configuracoes, exibir_configuracoes
from modules.catalogo import raspar_catalogo
from modules.faturas import processar_faturas
from modules.lote import processar_lotes
from utils.estado import GerenciadorEstado
from utils.logger import obter_logger

logger = obter_logger()


def executar_comando(comando: str, config: dict[str, Any], limpar_estado: bool = False) -> int:
    cmd = comando.strip().lower()
    logger.info(f"Iniciando execução do comando: '{cmd}' (limpar_estado={limpar_estado})")

    if limpar_estado:
        estado = GerenciadorEstado(config["DIRETORIO_ESTADO"])
        estado.limpar()

    if cmd == "config":
        exibir_configuracoes(config)
        return 0

    if cmd == "lote":
        processar_lotes(config)
        return 0

    if cmd == "catalogo":
        raspar_catalogo(config)
        return 0

    if cmd == "faturas":
        processar_faturas(config)
        return 0

    comandos_futuros = {
        "desktop",
        "erp",
        "portal",
        "email",
        "tudo",
    }
    if cmd in comandos_futuros:
        logger.warning(f"O módulo '{cmd}' será implementado nas próximas etapas.")
        return 0

    logger.error(f"Comando desconhecido: '{comando}'.")
    return 1


def menu_interativo(config: dict[str, Any]) -> int:
    opcoes = {
        "1": "config",
        "2": "lote",
        "3": "desktop",
        "4": "catalogo",
        "5": "faturas",
        "6": "erp",
        "7": "portal",
        "8": "email",
        "9": "tudo",
    }

    while True:
        print("\n=== Robô Contas a Pagar - ContaFacil BPO ===")
        print("1 - config   (Exibir configurações)")
        print("2 - lote     (Processar lotes de pagamento)")
        print("3 - desktop  (Lançar aprovados no ERP Desktop)")
        print("4 - catalogo (Raspar catálogo de preços)")
        print("5 - faturas  (Ler PDFs e gerar relatório Excel)")
        print("6 - erp      (Lançar faturas na API do ERP)")
        print("7 - portal   (Extrair e aprovar faturas no Portal)")
        print("8 - email    (Enviar resumo por e-mail)")
        print("9 - tudo     (Executar fluxo completo)")
        print("0 - Sair")

        escolha = input("\nEscolha uma opção: ").strip()
        if escolha == "0":
            logger.info("Encerrando o robô pelo menu interativo.")
            return 0

        comando = opcoes.get(escolha)
        if not comando:
            print("Opção inválida. Digite um número de 0 a 9.")
            continue

        executar_comando(comando, config)


def main() -> int:
    try:
        config = carregar_configuracoes()
        args = [arg for arg in sys.argv[1:] if arg != "--limpar-estado"]
        limpar_estado = "--limpar-estado" in sys.argv[1:]

        if not args:
            return menu_interativo(config)

        return executar_comando(args[0], config, limpar_estado=limpar_estado)
    except Exception as erro:
        logger.exception(f"Falha crítica não prevista na execução: {erro}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
