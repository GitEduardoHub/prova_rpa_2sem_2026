import csv
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait
from modules.lote import normalizar_valor
from utils.estado import GerenciadorEstado
from utils.logger import obter_logger

logger = obter_logger()

MAPA_CENTRO_CUSTO = {
    "tecnologia": "CC-100",
    "limpeza": "CC-200",
    "logistica": "CC-300",
    "escritorio": "CC-400",
    "marketing": "CC-500",
}


def _normalizar_chave(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return sem_acento.strip().lower()


def _iniciar_navegador() -> webdriver.Remote:
    """Inicia Chrome (ou Edge como alternativa no Windows) gerenciado pelo Selenium 4."""
    try:
        return webdriver.Chrome()
    except WebDriverException:
        logger.warning("Chrome indisponível; iniciando Microsoft Edge.")
        return webdriver.Edge()


def _fazer_login(driver: webdriver.Remote, config: dict[str, Any], wait: WebDriverWait) -> None:
    driver.get(config["PORTAL_URL"])
    campo_user = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "input#usuario")))
    campo_senha = driver.find_element(By.CSS_SELECTOR, "input#senha")

    campo_user.clear()
    campo_user.send_keys(config["PORTAL_USUARIO"])
    campo_senha.clear()
    campo_senha.send_keys(config["PORTAL_SENHA"])

    driver.find_element(By.XPATH, "//button[@id='entrar']").click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "div#conteudo")))
    logger.info("Login no Portal de Fornecedores concluído com sucesso.")


def _extrair_todas_pendencias(driver: webdriver.Remote, wait: WebDriverWait) -> list[dict[str, str]]:
    """Percorre todas as páginas da tabela JavaScript e extrai as faturas pendentes."""
    pendencias: list[dict[str, str]] = []

    while True:
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#tabela-faturas tbody tr")))
        linhas = driver.find_elements(By.CSS_SELECTOR, "#tabela-faturas tbody tr")

        for tr in linhas:
            colunas = tr.find_elements(By.TAG_NAME, "td")
            if len(colunas) < 6:
                continue
            valor_num = normalizar_valor(colunas[4].text)
            pendencias.append(
                {
                    "numero": colunas[0].text.strip(),
                    "fornecedor": colunas[1].text.strip(),
                    "cnpj": colunas[2].text.strip(),
                    "categoria": colunas[3].text.strip(),
                    "valor": f"{valor_num:.2f}" if valor_num is not None else colunas[4].text.strip(),
                    "vencimento": colunas[5].text.strip(),
                }
            )

        btn_proxima = driver.find_element(By.CSS_SELECTOR, "button#proxima")
        if not btn_proxima.is_enabled():
            break

        info_atual = driver.find_element(By.ID, "info-pagina").text
        btn_proxima.click()
        wait.until(lambda d: d.find_element(By.ID, "info-pagina").text != info_atual)

    return pendencias

def _aprovar_fatura_individual(
    driver: webdriver.Remote,
    wait: WebDriverWait,
    portal_url: str,
    fatura: dict[str, str],
    seu_ra: str,
) -> dict[str, str]:
    numero = fatura["numero"]
    cat_norm = _normalizar_chave(fatura["categoria"])
    centro_custo = MAPA_CENTRO_CUSTO.get(cat_norm, "CC-400")

    url_aprovar = urljoin(portal_url, f"aprovar.html?numero={numero}")
    driver.get(url_aprovar)

    # Aguarda o <select> sair de 'disabled' após o carregamento via JS
    select_elem = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "select#centro-custo")))
    Select(select_elem).select_by_value(centro_custo)

    # Preenche a observação dentro do iframe e volta ao contexto principal
    wait.until(EC.frame_to_be_available_and_switch_to_it((By.CSS_SELECTOR, "iframe#frame-observacao")))
    campo_obs = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "textarea#observacao")))
    campo_obs.clear()
    campo_obs.send_keys(f"Aprovado pelo robo - RA {seu_ra}")
    driver.switch_to.default_content()

    # Clica em Aprovar (via XPath) e aceita o confirm do navegador
    driver.find_element(By.XPATH, "//button[@id='aprovar']").click()
    alerta = wait.until(EC.alert_is_present())
    alerta.accept()

    # Abre o comprovante em nova aba, lê o protocolo e fecha a aba
    link_comp = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a#link-comprovante")))
    aba_original = driver.current_window_handle
    abas_antes = set(driver.window_handles)
    link_comp.click()

    wait.until(lambda d: len(d.window_handles) > len(abas_antes))
    nova_aba = next(h for h in driver.window_handles if h not in abas_antes)
    driver.switch_to.window(nova_aba)

    wait.until(lambda d: len(d.find_element(By.TAG_NAME, "body").text.strip()) > 0)
    texto_aba = driver.find_element(By.TAG_NAME, "body").text
    match_prot = re.search(r"\b([A-Z]{2,6}-\d{4,}[A-Z0-9-]*)\b", texto_aba)
    protocolo = match_prot.group(1) if match_prot else ""

    driver.close()
    driver.switch_to.window(aba_original)

    return {
        "numero": numero,
        "centro_custo": centro_custo,
        "status": "APROVADA",
        "protocolo": protocolo,
    }


def processar_portal(config: dict[str, Any]) -> list[dict[str, str]]:
    """Extrai pendências e aprova faturas até LIMITE_ALCADA usando Selenium."""
    dir_saida = Path(config["DIRETORIO_SAIDA"])
    dir_saida.mkdir(parents=True, exist_ok=True)
    limite_alcada = float(config["LIMITE_ALCADA"])
    timeout = float(config["TIMEOUT_SEGUNDOS"])
    estado = GerenciadorEstado(config["DIRETORIO_ESTADO"])

    pendencias: list[dict[str, str]] = []
    aprovacoes: list[dict[str, str]] = []
    driver = _iniciar_navegador()

    try:
        wait = WebDriverWait(driver, timeout)
        _fazer_login(driver, config, wait)
        pendencias = _extrair_todas_pendencias(driver, wait)

        with open(dir_saida / "portal_pendencias.csv", mode="w", encoding="utf-8", newline="") as arq:
            escritor = csv.DictWriter(
                arq, fieldnames=["numero", "fornecedor", "cnpj", "categoria", "valor", "vencimento"]
            )
            escritor.writeheader()
            escritor.writerows(pendencias)
        logger.info(f"Extraídas {len(pendencias)} pendência(s) do Portal.")

        for fat in pendencias:
            numero = fat["numero"]
            salvo = estado.obter_item("portal", numero)
            if salvo and salvo.get("status") == "APROVADA":
                aprovacoes.append(salvo)
                logger.info(f"[{numero}] Já aprovada no estado.json (protocolo={salvo.get('protocolo')}).")
                continue

            valor_num = float(fat["valor"])
            if valor_num > limite_alcada:
                reg = {"numero": numero, "centro_custo": "", "status": "AGUARDANDO_HUMANO", "protocolo": ""}
                aprovacoes.append(reg)
                logger.warning(f"[{numero}] Valor {valor_num:.2f} acima da alçada -> AGUARDANDO_HUMANO.")
                continue

            try:
                reg = _aprovar_fatura_individual(
                    driver, wait, config["PORTAL_URL"], fat, config["SEU_RA"]
                )
                aprovacoes.append(reg)
                estado.registrar_item("portal", numero, reg)
                logger.info(f"[{numero}] APROVADA no {reg['centro_custo']} (protocolo={reg['protocolo']}).")
            except Exception as erro:
                logger.error(f"[{numero}] Falha ao aprovar fatura no portal: {erro}")
                aprovacoes.append(
                    {"numero": numero, "centro_custo": "", "status": "AGUARDANDO_HUMANO", "protocolo": ""}
                )
    finally:
        driver.quit()
        logger.info("Navegador Selenium encerrado com driver.quit().")

    with open(dir_saida / "portal_aprovacoes.csv", mode="w", encoding="utf-8", newline="") as arq:
        escritor = csv.DictWriter(arq, fieldnames=["numero", "centro_custo", "status", "protocolo"])
        escritor.writeheader()
        escritor.writerows(aprovacoes)

    return aprovacoes
