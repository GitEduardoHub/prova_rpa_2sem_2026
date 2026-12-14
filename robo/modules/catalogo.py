import csv
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup, Tag
from modules.lote import normalizar_valor
from utils.logger import obter_logger

logger = obter_logger()

CABECALHO_CATALOGO = ["sku", "nome", "fornecedor", "preco", "em_promocao"]


def limpar_espacos(texto: str | None) -> str:
    """Remove quebras de linha e espaços extras internos ou nas pontas."""
    if not texto:
        return ""
    return " ".join(str(texto).split())


def carregar_robot_parser(
    url_base: str, user_agent: str, timeout: float
) -> tuple[RobotFileParser, float]:
    """Lê e interpreta o robots.txt do servidor, retornando o parser e o Crawl-delay."""
    rp = RobotFileParser()
    robots_url = urljoin(url_base, "/robots.txt")
    rp.set_url(robots_url)

    try:
        resposta = requests.get(
            robots_url,
            headers={"User-Agent": user_agent},
            timeout=timeout,
        )
        if resposta.status_code == 200:
            rp.parse(resposta.text.splitlines())
            logger.info(f"robots.txt carregado com sucesso de '{robots_url}'.")
        else:
            logger.warning(
                f"robots.txt retornou status {resposta.status_code}; assumindo acesso permitido."
            )
            rp.allow_all = True
    except requests.RequestException as erro:
        logger.error(f"Erro ao consultar robots.txt em '{robots_url}': {erro}")
        rp.allow_all = True

    delay = rp.crawl_delay(user_agent)
    crawl_delay = float(delay) if delay is not None else 0.0
    if crawl_delay > 0:
        logger.info(f"Respeitando Crawl-delay de {crawl_delay}s definido no robots.txt.")

    return rp, crawl_delay


def _extrair_preco_e_promocao(card: Tag) -> tuple[float | None, str]:
    """Determina o preço efetivo (promocional se existir; senão regular) e 'sim'/'nao'."""
    elem_promo = card.select_one(".preco--promocional, .preco-promo, ins")
    if elem_promo:
        val_promo = normalizar_valor(elem_promo.get_text(" ", strip=True))
        if val_promo is not None and val_promo > 0:
            return val_promo, "sim"

    elem_regular = card.select_one(".preco--regular:not(.preco--riscado), .preco:not(.preco--riscado)")
    if elem_regular:
        val_reg = normalizar_valor(elem_regular.get_text(" ", strip=True))
        if val_reg is not None and val_reg > 0:
            return val_reg, "nao"

    return None, "nao"


def extrair_produtos_html(html: str) -> tuple[list[dict[str, str]], str | None]:
    """Extrai os produtos de uma página HTML do catálogo e o href do link 'Próxima'."""
    soup = BeautifulSoup(html, "html.parser")
    produtos: list[dict[str, str]] = []

    cards = soup.select("article.produto-card, [data-sku]")
    for card in cards:
        sku = (card.get("data-sku") or "").strip()
        if not sku:
            elem_sku = card.select_one(".sku")
            sku = limpar_espacos(elem_sku.get_text()) if elem_sku else ""
        if not sku:
            continue

        elem_nome = card.select_one(".produto-nome, .nome, h3, h2")
        nome = limpar_espacos(elem_nome.get_text()) if elem_nome else ""

        elem_forn = card.select_one(".fornecedor")
        fornecedor = limpar_espacos(elem_forn.get_text()) if elem_forn else ""

        preco_num, em_promocao = _extrair_preco_e_promocao(card)
        if preco_num is None:
            logger.warning(f"Produto SKU '{sku}' ignorado por não possuir preço válido.")
            continue

        produtos.append(
            {
                "sku": sku,
                "nome": nome,
                "fornecedor": fornecedor,
                "preco": f"{preco_num:.2f}",
                "em_promocao": em_promocao,
            }
        )

    proximo_href: str | None = None
    for link in soup.find_all("a", href=True):
        texto_link = limpar_espacos(link.get_text()).lower()
        classes_link = " ".join(link.get("class") or []).lower()
        if (
            "próxima" in texto_link
            or "proxima" in texto_link
            or link.get("rel") == ["next"]
            or "next" in classes_link
        ):
            if "disabled" in classes_link or link.has_attr("disabled"):
                continue
            href = str(link["href"]).strip()
            if href and href != "#":
                proximo_href = href
                break

    return produtos, proximo_href


def raspar_catalogo(config: dict[str, Any]) -> list[dict[str, str]]:
    """Percorre todas as páginas permitidas do catálogo e grava robo/saida/catalogo.csv."""
    url_inicial = config["CATALOGO_URL"]
    timeout = float(config["TIMEOUT_SEGUNDOS"])
    user_agent = f"{config['BOT_NAME']}/1.0 (RA {config['SEU_RA']})"
    dir_saida = Path(config["DIRETORIO_SAIDA"])
    dir_saida.mkdir(parents=True, exist_ok=True)

    rp, crawl_delay = carregar_robot_parser(url_inicial, user_agent, timeout)

    url_atual: str | None = url_inicial
    visitadas: set[str] = set()
    produtos_por_sku: dict[str, dict[str, str]] = {}

    while url_atual and url_atual not in visitadas:
        visitadas.add(url_atual)

        if not rp.can_fetch(user_agent, url_atual):
            logger.warning(f"Acesso bloqueado pelo robots.txt: '{url_atual}'.")
            break

        try:
            resposta = requests.get(
                url_atual,
                headers={"User-Agent": user_agent},
                timeout=timeout,
            )
        except requests.RequestException as erro:
            logger.error(f"Erro de conexão ao acessar '{url_atual}': {erro}")
            break

        if resposta.status_code != 200:
            logger.error(
                f"Status HTTP inesperado ({resposta.status_code}) ao acessar '{url_atual}'."
            )
            break

        logger.info(f"Página do catálogo raspada com sucesso: '{url_atual}'.")
        produtos_pagina, proximo_href = extrair_produtos_html(resposta.text)

        for prod in produtos_pagina:
            produtos_por_sku[prod["sku"]] = prod

        if proximo_href:
            url_atual = urljoin(url_atual, proximo_href)
            if crawl_delay > 0 and url_atual not in visitadas:
                time.sleep(crawl_delay)
        else:
            url_atual = None

    lista_ordenada = sorted(produtos_por_sku.values(), key=lambda item: item["sku"])

    caminho_saida = dir_saida / "catalogo.csv"
    try:
        with open(caminho_saida, mode="w", encoding="utf-8", newline="") as arquivo_csv:
            escritor = csv.DictWriter(arquivo_csv, fieldnames=CABECALHO_CATALOGO)
            escritor.writeheader()
            escritor.writerows(lista_ordenada)
        logger.info(
            f"Catálogo salvo em '{caminho_saida}' com {len(lista_ordenada)} produto(s)."
        )
    except OSError as erro:
        logger.error(f"Erro ao gravar '{caminho_saida}': {erro}")

    return lista_ordenada
