import csv
import queue
import threading
import time
from pathlib import Path
from typing import Any
import openpyxl
import requests
from modules.faturas import processar_faturas
from utils.estado import GerenciadorEstado
from utils.logger import obter_logger

logger = obter_logger()

CABECALHO_ERP = ["numero", "status", "id_erp", "tentativas"]


def _ler_faturas_excel(caminho_xlsx: Path) -> list[dict[str, Any]]:
    """Lê as linhas da aba 'faturas' do relatório Excel."""
    wb = openpyxl.load_workbook(caminho_xlsx, read_only=True, data_only=True)
    try:
        ws = wb["faturas"]
        linhas = ws.iter_rows(values_only=True)
        cabecalho = [str(c).strip() for c in next(linhas, ())]
        faturas: list[dict[str, Any]] = []
        for linha in linhas:
            if not linha or not linha[0]:
                continue
            faturas.append({cabecalho[i]: linha[i] for i in range(len(cabecalho))})
        return faturas
    finally:
        wb.close()


def enviar_fatura_com_retry(
    fatura: dict[str, Any],
    api_base_url: str,
    token: str,
    max_retries: int,
    timeout: float,
) -> dict[str, Any]:
    """Envia uma fatura via POST para a API do ERP com backoff exponencial em 503."""
    url = f"{api_base_url.rstrip('/')}/erp/lancamentos"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {
        "numero": str(fatura["numero"]),
        "documento": str(fatura["documento"]),
        "vencimento": str(fatura["vencimento"]),
        "valor_brl": round(float(fatura["valor_brl"]), 2),
    }

    tentativas = 0
    for tentativa in range(1, max_retries + 1):
        tentativas = tentativa
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=timeout)

            if resp.status_code == 201:
                dados = resp.json() if resp.content else {}
                id_erp = str(
                    dados.get("id_erp") or dados.get("id") or dados.get("lancamento_id") or ""
                )
                return {"numero": payload["numero"], "status": "LANCADO", "id_erp": id_erp, "tentativas": tentativas}

            if resp.status_code == 409:
                dados = resp.json() if resp.content else {}
                id_erp = str(
                    dados.get("id_erp") or dados.get("id") or dados.get("lancamento_id") or ""
                )
                return {"numero": payload["numero"], "status": "JA_LANCADO", "id_erp": id_erp, "tentativas": tentativas}

            if resp.status_code in (400, 401):
                logger.error(f"[{payload['numero']}] Erro definitivo HTTP {resp.status_code} no ERP.")
                return {"numero": payload["numero"], "status": "FALHA", "id_erp": "", "tentativas": tentativas}

            if resp.status_code == 503:
                logger.warning(f"[{payload['numero']}] HTTP 503 (tentativa {tentativa}/{max_retries}).")
            else:
                logger.error(f"[{payload['numero']}] HTTP inesperado {resp.status_code}.")
                return {"numero": payload["numero"], "status": "FALHA", "id_erp": "", "tentativas": tentativas}

        except requests.RequestException as erro:
            logger.warning(f"[{payload['numero']}] Falha de rede (tentativa {tentativa}/{max_retries}): {erro}")

        if tentativa < max_retries:
            espera = 0.5 * (2 ** (tentativa - 1))
            time.sleep(espera)

    return {"numero": payload["numero"], "status": "FALHA", "id_erp": "", "tentativas": tentativas}


def lancar_faturas_erp(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Processa os lançamentos no ERP usando fila produtor-consumidor e estado.json."""
    dir_saida = Path(config["DIRETORIO_SAIDA"])
    dir_saida.mkdir(parents=True, exist_ok=True)
    caminho_excel = dir_saida / "relatorio_faturas.xlsx"

    if not caminho_excel.exists():
        processar_faturas(config)

    faturas = _ler_faturas_excel(caminho_excel)
    estado = GerenciadorEstado(config["DIRETORIO_ESTADO"])

    fila: queue.Queue[dict[str, Any] | None] = queue.Queue()
    resultados_por_num: dict[str, dict[str, Any]] = {}
    trava_resultados = threading.Lock()

    for fatura in faturas:
        numero = str(fatura["numero"])
        salvo = estado.obter_item("erp", numero)
        if salvo and salvo.get("status") in ("LANCADO", "JA_LANCADO"):
            resultados_por_num[numero] = {
                "numero": numero,
                "status": "JA_LANCADO",
                "id_erp": salvo.get("id_erp", ""),
                "tentativas": 0,
            }
            logger.info(f"[{numero}] Já constava no estado.json -> JA_LANCADO (0 tentativas).")
        else:
            fila.put(fatura)

    def worker() -> None:
        while True:
            item = fila.get()
            if item is None:
                fila.task_done()
                break
            try:
                res = enviar_fatura_com_retry(
                    fatura=item,
                    api_base_url=config["API_BASE_URL"],
                    token=config["ERP_TOKEN"],
                    max_retries=int(config["MAX_RETRIES"]),
                    timeout=float(config["TIMEOUT_SEGUNDOS"]),
                )
                with trava_resultados:
                    resultados_por_num[res["numero"]] = res

                if res["status"] in ("LANCADO", "JA_LANCADO"):
                    estado.registrar_item("erp", res["numero"], res)
                logger.info(
                    f"[{res['numero']}] Finalizado: status={res['status']}, id={res['id_erp']}, tentativas={res['tentativas']}"
                )
            finally:
                fila.task_done()

    num_workers = 2
    threads: list[threading.Thread] = []
    for i in range(num_workers):
        t = threading.Thread(target=worker, name=f"ERPWorker-{i + 1}")
        t.start()
        threads.append(t)

    fila.join()

    for _ in range(num_workers):
        fila.put(None)
    for t in threads:
        t.join()

    saida_ordenada = [
        resultados_por_num[str(f["numero"])]
        for f in faturas
        if str(f["numero"]) in resultados_por_num
    ]

    caminho_csv = dir_saida / "lancamentos_erp.csv"
    with open(caminho_csv, mode="w", encoding="utf-8", newline="") as arq:
        escritor = csv.DictWriter(arq, fieldnames=CABECALHO_ERP)
        escritor.writeheader()
        escritor.writerows(saida_ordenada)

    logger.info(f"Arquivo '{caminho_csv}' salvo com {len(saida_ordenada)} lançamento(s).")
    return saida_ordenada
