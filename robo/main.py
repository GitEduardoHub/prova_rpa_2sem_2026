import sys
from config.settings import carregar_configuracoes, exibir_configuracoes
from modules.catalogo import raspar_catalogo
from modules.desktop import lancar_erp_desktop
from modules.erp import lancar_faturas_erp
from modules.faturas import processar_faturas
from modules.lote import processar_lotes
from modules.notificacao import enviar_resumo_email
from modules.portal import processar_portal
from utils.estado import GerenciadorEstado
from utils.logger import obter_logger

logger = obter_logger()

def executar_comando(cmd: str, config: dict, limpar: bool = False) -> int:
    c = cmd.strip().lower()
    if limpar:
        GerenciadorEstado(config["DIRETORIO_ESTADO"]).limpar()
    acoes = {
        "config": lambda: exibir_configuracoes(config),
        "lote": lambda: processar_lotes(config),
        "desktop": lambda: lancar_erp_desktop(config),
        "catalogo": lambda: raspar_catalogo(config),
        "faturas": lambda: processar_faturas(config),
        "erp": lambda: lancar_faturas_erp(config),
        "portal": lambda: processar_portal(config),
        "email": lambda: enviar_resumo_email(config),
    }
    if c == "tudo":
        for etapa in ("lote", "catalogo", "faturas", "erp", "portal", "desktop", "email"):
            acoes[etapa]()
        return 0
    if c in acoes:
        acoes[c]()
        return 0
    logger.error(f"Comando desconhecido: {cmd}")
    return 1

def main() -> int:
    config = carregar_configuracoes()
    limpar = "--limpar-estado" in sys.argv[1:]
    args = [a for a in sys.argv[1:] if a != "--limpar-estado"]
    if args:
        return executar_comando(args[0], config, limpar)
    while True:
        op = input("\nComando (config/lote/desktop/catalogo/faturas/erp/portal/email/tudo/sair): ").strip().lower()
        if op in ("0", "sair"):
            return 0
        executar_comando(op, config)

if __name__ == "__main__":
    sys.exit(main())
