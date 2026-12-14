import os
from pathlib import Path
from typing import Any
from dotenv import load_dotenv

DIRETORIO_ROBO = Path(__file__).resolve().parent.parent
DIRETORIO_RAIZ = DIRETORIO_ROBO.parent
DIRETORIO_DADOS = DIRETORIO_RAIZ / "dados"
DIRETORIO_SAIDA = DIRETORIO_ROBO / "saida"
DIRETORIO_ESTADO = DIRETORIO_ROBO / "estado"

load_dotenv(dotenv_path=DIRETORIO_ROBO / ".env", override=False)


def _converter_bool(valor: str | None, padrao: bool = False) -> bool:
    if valor is None:
        return padrao
    texto = valor.strip().lower()
    if texto in {"true", "1", "sim", "yes", "s"}:
        return True
    if texto in {"false", "0", "nao", "não", "no", "n"}:
        return False
    return padrao


def carregar_configuracoes() -> dict[str, Any]:
    return {
        "BOT_NAME": os.getenv("BOT_NAME", "ContaFacilBot").strip(),
        "SEU_RA": os.getenv("SEU_RA", "6326294").strip(),
        "MAX_RETRIES": int(os.getenv("MAX_RETRIES", "4")),
        "TIMEOUT_SEGUNDOS": float(os.getenv("TIMEOUT_SEGUNDOS", "10.0")),
        "MODO_PRODUCAO": _converter_bool(os.getenv("MODO_PRODUCAO"), padrao=False),
        "LIMITE_ALCADA": float(os.getenv("LIMITE_ALCADA", "10000.00")),
        "LIMITE_MARKETING": float(os.getenv("LIMITE_MARKETING", "5000.00")),
        "PORTAL_URL": os.getenv(
            "PORTAL_URL", "http://localhost:8000/portal/login.html"
        ).strip(),
        "PORTAL_USUARIO": os.getenv("PORTAL_USUARIO", "robo.contas").strip(),
        "PORTAL_SENHA": os.getenv("PORTAL_SENHA", "").strip(),
        "CATALOGO_URL": os.getenv(
            "CATALOGO_URL", "http://localhost:8000/catalogo/"
        ).strip(),
        "API_BASE_URL": os.getenv(
            "API_BASE_URL", "http://localhost:8000/api"
        ).strip(),
        "ERP_TOKEN": os.getenv("ERP_TOKEN", "").strip(),
        "SMTP_HOST": os.getenv("SMTP_HOST", "localhost").strip(),
        "SMTP_PORT": int(os.getenv("SMTP_PORT", "1025")),
        "SMTP_USE_TLS": _converter_bool(os.getenv("SMTP_USE_TLS"), padrao=False),
        "SMTP_USUARIO": os.getenv("SMTP_USUARIO", "").strip(),
        "SMTP_SENHA": os.getenv("SMTP_SENHA", "").strip(),
        "EMAIL_REMETENTE": os.getenv(
            "EMAIL_REMETENTE", "robo@contafacil.local"
        ).strip(),
        "EMAIL_DESTINATARIO": os.getenv(
            "EMAIL_DESTINATARIO", "gestor@contafacil.local"
        ).strip(),
        "DIRETORIO_DADOS": str(DIRETORIO_DADOS),
        "DIRETORIO_SAIDA": str(DIRETORIO_SAIDA),
        "DIRETORIO_ESTADO": str(DIRETORIO_ESTADO),
    }


def _eh_segredo(chave: str) -> bool:
    palavras_sensiveis = ("SENHA", "TOKEN", "SECRET", "PASSWORD")
    return any(palavra in chave.upper() for palavra in palavras_sensiveis)


def exibir_configuracoes(config: dict[str, Any]) -> None:
    print("\n=== Configurações Carregadas ===")
    for chave, valor in config.items():
        valor_exibido = "****" if _eh_segredo(chave) else valor
        print(f"{chave}: {valor_exibido} | tipo={type(valor)}")
    print("================================\n")
