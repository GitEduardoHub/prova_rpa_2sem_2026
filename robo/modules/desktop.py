import csv
import time
from pathlib import Path
from typing import Any
import pyautogui
from modules.lote import processar_lotes
from utils.estado import GerenciadorEstado
from utils.logger import obter_logger

logger = obter_logger()
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.15


def _ler_aprovados_lote(caminho_csv: Path) -> list[dict[str, str]]:
    with open(caminho_csv, mode="r", encoding="utf-8", newline="") as arq:
        return [linha for linha in csv.DictReader(arq) if linha.get("status") == "APROVADO"]

def lancar_erp_desktop(config: dict[str, Any]) -> list[str]:
    dir_saida = Path(config["DIRETORIO_SAIDA"])
    dir_evid = dir_saida / "evidencias"
    dir_evid.mkdir(parents=True, exist_ok=True)
    csv_lote = dir_saida / "lote_resultado.csv"
    if not csv_lote.exists():
        processar_lotes(config)

    janelas = pyautogui.getWindowsWithTitle("ERP Legado")
    if not janelas:
        logger.warning("Janela 'ERP Legado - Contas a Pagar' nao encontrada.")
        return []

    janelas[0].activate()
    time.sleep(0.5)
    estado = GerenciadorEstado(config["DIRETORIO_ESTADO"])
    enviados: list[str] = []

    for item in _ler_aprovados_lote(csv_lote):
        pg_id = item["id_pagamento"]
        if estado.obter_item("desktop", pg_id):
            continue
        valor_br = f"{float(item['valor']):.2f}".replace(".", ",")
        pyautogui.write(pg_id, interval=0.02)
        pyautogui.press("tab")
        pyautogui.write(item["cnpj"], interval=0.02)
        pyautogui.press("tab")
        pyautogui.write(valor_br, interval=0.02)
        pyautogui.press("tab")
        pyautogui.write(item["vencimento"], interval=0.02)
        pyautogui.press("enter")
        time.sleep(0.3)
        pyautogui.screenshot(str(dir_evid / f"{pg_id}.png"))
        estado.registrar_item("desktop", pg_id, {"status": "LANCADO"})
        enviados.append(pg_id)
        logger.info(f"[{pg_id}] Lancado no ERP Desktop.")
    return enviados
