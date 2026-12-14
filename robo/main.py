import sys
from typing import Any
from config.settings import carregar_configuracoes, exibir_configuracoes
from modules.catalogo import raspar_catalogo
from modules.erp import lancar_faturas_erp
from modules.faturas import processar_faturas
from modules.lote import processar_lotes
from modules.notificacao import enviar_resumo_email
from modules.portal import processar_portal
from utils.estado import GerenciadorEstado
from utils.logger import obter_logger

logger = obter_logger()


def executar_comando(comando: str, config: dict[str, Any], limpar_estado: bool = False) -> int:
    cmd = comando.strip().lower()
    logger.info(f"Iniciando execução do comando: '{cmd}' (limpar_estado={limpar_estado})")

    if limpar_estado:
        GerenciadorEstado(config["DIRETORIO_ESTADO"]).limpar()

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
    if cmd == "erp":
        lancar_faturas_erp(config)
        return 0
    if cmd == "portal":
        processar_portal(config)
        return 0
    if cmd == "email":
        return 0 if enviar_resumo_email(config) else 1
    if cmd == "tudo":
        processar_lotes(config)
        raspar_catalogo(config)
        processar_faturas(config)
        lancar_faturas_erp(config)
        processar_portal(config)
        return 0 if enviar_resumo_email(config) else 1

    if cmd == "desktop":
        logger.warning("O módulo 'desktop' será implementado na Parte 8.")
        return 0

    logger.error(f"Comando desconhecido: '{comando}'.")
    return 1


def menu_interativo(config: dict[str, Any]) -> int:
    opcoes = {
        "1": "config", "2": "lote", "3": "desktop", "4": "catalogo",
        "5": "faturas", "6": "erp", "7": "portal", "8": "email", "9": "tudo",
    }
    while True:
        print("\n=== Robô Contas a Pagar - ContaFacil BPO ===")
        print("1 - config   | 2 - lote    | 3 - desktop")
        print("4 - catalogo | 5 - faturas | 6 - erp")
        print("7 - portal   | 8 - email   | 9 - tudo | 0 - Sair")
        escolha = input("\nEscolha uma opção: ").strip()
        if escolha == "0":
            return 0
        comando = opcoes.get(escolha)
        if not comando:
            print("Opção inválida.")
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
        logger.exception(f"Falha crítica: {erro}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
