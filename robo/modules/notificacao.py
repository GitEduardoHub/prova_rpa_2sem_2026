import csv
import smtplib
from collections import Counter
from email.message import EmailMessage
from pathlib import Path
from typing import Any
import openpyxl
from utils.logger import mascarar_email, obter_logger

logger = obter_logger()


def _contar_csv_por_coluna(caminho: Path, coluna: str | None = None) -> tuple[int, Counter[str]]:
    contagem: Counter[str] = Counter()
    if not caminho.exists():
        return 0, contagem
    with open(caminho, mode="r", encoding="utf-8", newline="") as arq:
        linhas = list(csv.DictReader(arq))
        for linha in linhas:
            if coluna and coluna in linha:
                contagem[linha[coluna]] += 1
        return len(linhas), contagem


def _contar_abas_excel(caminho_xlsx: Path) -> dict[str, int]:
    totais = {"faturas": 0, "pendencias": 0, "anomalias": 0}
    if not caminho_xlsx.exists():
        return totais
    wb = openpyxl.load_workbook(caminho_xlsx, read_only=True, data_only=True)
    try:
        for aba in totais:
            if aba in wb.sheetnames:
                linhas = list(wb[aba].iter_rows(values_only=True))
                totais[aba] = max(0, len(linhas) - 1)
    finally:
        wb.close()
    return totais


def enviar_resumo_email(config: dict[str, Any]) -> bool:
    """Monta e envia o e-mail de resumo da execução com relatorio_faturas.xlsx em anexo."""
    dir_saida = Path(config["DIRETORIO_SAIDA"])

    _, status_lote = _contar_csv_por_coluna(dir_saida / "lote_resultado.csv", "status")
    _, status_erp = _contar_csv_por_coluna(dir_saida / "lancamentos_erp.csv", "status")
    _, status_portal = _contar_csv_por_coluna(dir_saida / "portal_aprovacoes.csv", "status")
    total_catalogo, _ = _contar_csv_por_coluna(dir_saida / "catalogo.csv")
    totais_excel = _contar_abas_excel(dir_saida / "relatorio_faturas.xlsx")

    corpo = (
        f"Resumo da execucao - {config['BOT_NAME']} (RA {config['SEU_RA']})\n\n"
        f"1. Pagamentos em Lote (por status): {dict(status_lote) if status_lote else 'Nenhum'}\n"
        f"2. Faturas PDF lidas: {totais_excel['faturas']} | Pendentes: {totais_excel['pendencias']} | Anomalias: {totais_excel['anomalias']}\n"
        f"3. Lancamentos na API do ERP: {dict(status_erp) if status_erp else 'Nenhum'}\n"
        f"4. Aprovacoes no Portal: {dict(status_portal) if status_portal else 'Nenhum'}\n"
        f"5. Produtos raspados no Catalogo: {total_catalogo}\n"
    )

    msg = EmailMessage()
    msg["From"] = config["EMAIL_REMETENTE"]
    msg["To"] = config["EMAIL_DESTINATARIO"]
    msg["Subject"] = f"[RPA ContaFacil] Resumo da execucao - {config['BOT_NAME']}"
    msg.set_content(corpo)

    caminho_anexo = dir_saida / "relatorio_faturas.xlsx"
    if caminho_anexo.exists():
        msg.add_attachment(
            caminho_anexo.read_bytes(),
            maintype="application",
            subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename="relatorio_faturas.xlsx",
        )
    else:
        logger.warning("Arquivo relatorio_faturas.xlsx não encontrado para anexar ao e-mail.")

    host = config["SMTP_HOST"]
    port = int(config["SMTP_PORT"])
    timeout = float(config["TIMEOUT_SEGUNDOS"])

    try:
        with smtplib.SMTP(host=host, port=port, timeout=timeout) as servidor:
            if config.get("SMTP_USE_TLS"):
                servidor.starttls()
            if config.get("SMTP_USUARIO") and config.get("SMTP_SENHA"):
                servidor.login(config["SMTP_USUARIO"], config["SMTP_SENHA"])
            servidor.send_message(msg)

        logger.info(
            f"E-mail de resumo enviado com sucesso para {mascarar_email(config['EMAIL_DESTINATARIO'])}."
        )
        return True
    except Exception as erro:
        logger.error(f"Falha ao enviar e-mail via {host}:{port}: {erro}")
        return False
