import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from config.settings import DIRETORIO_SAIDA


def mascarar_email(email: str) -> str:
    if not email or "@" not in email:
        return "***"
    usuario, dominio = email.split("@", 1)
    prefixo = usuario[:2] if len(usuario) > 2 else usuario[:1]
    return f"{prefixo}***@{dominio}"


def obter_logger(nome: str = "ContaFacilRPA") -> logging.Logger:
    logger = logging.getLogger(nome)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)

    pasta_logs = Path(DIRETORIO_SAIDA) / "logs"
    pasta_logs.mkdir(parents=True, exist_ok=True)
    arquivo_log = pasta_logs / "robo.log"

    formato = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(threadName)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    handler_arquivo = RotatingFileHandler(
        filename=arquivo_log,
        maxBytes=1_048_576,
        backupCount=3,
        encoding="utf-8",
    )
    handler_arquivo.setFormatter(formato)

    handler_console = logging.StreamHandler()
    handler_console.setFormatter(formato)

    logger.addHandler(handler_arquivo)
    logger.addHandler(handler_console)
    return logger
