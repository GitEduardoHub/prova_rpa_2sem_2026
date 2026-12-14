import asyncio
import math
import re
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any
import httpx
import openpyxl
from pypdf import PdfReader
from modules.lote import formatar_cnpj, limpar_digitos, normalizar_vencimento, validar_cnpj
from utils.logger import mascarar_email, obter_logger

logger = obter_logger()

CAMPOS_OBRIGATORIOS = [
    "numero",
    "documento",
    "emissao",
    "vencimento",
    "valor_original",
    "email_contato",
]


def normalizar_valor_internacional(valor_bruto: str | float | int | None) -> float | None:
    """Converte valores nos padrões BR (1.500,00), US (1,200.00) ou simples (1500.00)."""
    if valor_bruto is None:
        return None
    if isinstance(valor_bruto, (int, float)):
        num = float(valor_bruto)
        return None if (math.isnan(num) or math.isinf(num)) else num

    texto = str(valor_bruto).strip()
    if not texto:
        return None

    texto = re.sub(r"(r\$|usd|eur|brl|\$)", "", texto, flags=re.IGNORECASE)
    texto = texto.replace("\xa0", "").replace(" ", "").strip()
    if not texto:
        return None

    tem_virgula = "," in texto
    tem_ponto = "." in texto

    if tem_virgula and tem_ponto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif tem_virgula:
        texto = texto.replace(",", ".")

    try:
        num = float(texto)
    except ValueError:
        return None

    return None if (math.isnan(num) or math.isinf(num)) else num


def formatar_documento(doc_bruto: str | None) -> str:
    """Retorna CNPJ com máscara (14 dígitos) ou NIF limpo (9 dígitos)."""
    digitos = limpar_digitos(doc_bruto)
    if len(digitos) == 14:
        return formatar_cnpj(digitos)
    if len(digitos) == 9:
        return digitos
    return (doc_bruto or "").strip()


def extrair_campos_texto_fatura(texto: str) -> dict[str, Any]:
    """Aplica Regex nos 3 leiautes possíveis de fatura para extrair os campos."""
    resultado: dict[str, Any] = {
        "numero": None,
        "documento": None,
        "emissao": None,
        "vencimento": None,
        "valor_original": None,
        "email_contato": None,
    }

    match_num = re.search(r"\b(NF-\d{4}-\d{4})\b", texto, flags=re.IGNORECASE)
    if match_num:
        resultado["numero"] = match_num.group(1).upper()

    match_cnpj_mask = re.search(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b", texto)
    if match_cnpj_mask:
        doc_candidato = match_cnpj_mask.group(0)
        resultado["documento"] = (
            formatar_cnpj(doc_candidato)
            if validar_cnpj(doc_candidato)
            else limpar_digitos(doc_candidato)
        )
    else:
        match_doc_rotulo = re.search(
            r"(?:CNPJ|NIF|Tax\s*ID|Supplier\s*ID|Documento|Registro\s*Fiscal)\s*:?\s*([\d.\-/]{9,18})",
            texto,
            flags=re.IGNORECASE,
        )
        if match_doc_rotulo:
            digitos = limpar_digitos(match_doc_rotulo.group(1))
            if len(digitos) in (9, 14):
                resultado["documento"] = formatar_documento(digitos)
        else:
            match_cnpj_raw = re.search(r"(?<!\d)\d{14}(?!\d)", texto)
            if match_cnpj_raw:
                resultado["documento"] = formatar_documento(match_cnpj_raw.group(0))
            else:
                match_nif_raw = re.search(r"(?<![\d-])\d{9}(?![\d-])", texto)
                if match_nif_raw:
                    resultado["documento"] = match_nif_raw.group(0)

    match_emissao = re.search(
        r"(?:emiss[aã]o|issue\s*date|issued|invoice\s*date|data\s*fatura|(?<!due\s)\bdate)\s*:?\s*(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})",
        texto,
        flags=re.IGNORECASE,
    )
    if match_emissao:
        resultado["emissao"] = normalizar_vencimento(match_emissao.group(1))

    match_venc = re.search(
        r"(?:vencimento|vencto\.?|due(?:\s*date)?|payment\s*due)\s*:?\s*(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})",
        texto,
        flags=re.IGNORECASE,
    )
    if match_venc:
        resultado["vencimento"] = normalizar_vencimento(match_venc.group(1))

    matches_total = re.findall(
        r"(?:valor\s*total|total\s*geral|total\s*a\s*pagar|amount\s*due|grand\s*total|total)\s*:?\s*(?:R\$|USD|EUR|\$)?\s*([\d.,]+)",
        texto,
        flags=re.IGNORECASE,
    )
    for candidato in reversed(matches_total):
        val = normalizar_valor_internacional(candidato)
        if val is not None and val > 0:
            resultado["valor_original"] = val
            break

    if resultado["valor_original"] is None:
        matches_moeda = re.findall(r"(?:R\$|USD|EUR)\s*([\d.,]+)", texto, flags=re.IGNORECASE)
        for candidato in reversed(matches_moeda):
            val = normalizar_valor_internacional(candidato)
            if val is not None and val > 0:
                resultado["valor_original"] = val
                break

    match_email = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", texto)
    if match_email:
        resultado["email_contato"] = match_email.group(0).strip().lower()

    return resultado

def _carregar_fornecedores(caminho_xlsx: Path) -> dict[str, dict[str, str]]:
    cadastro: dict[str, dict[str, str]] = {}
    wb = openpyxl.load_workbook(caminho_xlsx, read_only=True, data_only=True)
    try:
        linhas = wb.active.iter_rows(values_only=True)
        cabecalho = [str(c).strip().lower() if c else "" for c in next(linhas, ())]
        idx_doc = next((i for i, c in enumerate(cabecalho) if "cnpj" in c or "doc" in c or "nif" in c), 0)
        idx_razao = next((i for i, c in enumerate(cabecalho) if "razao" in c), 1)
        idx_cat = next((i for i, c in enumerate(cabecalho) if "categoria" in c), 2)
        idx_moeda = next((i for i, c in enumerate(cabecalho) if "moeda" in c), 3)

        for linha in linhas:
            if not linha or linha[idx_doc] is None:
                continue
            doc = limpar_digitos(str(linha[idx_doc]))
            if len(doc) in (9, 14):
                cadastro[doc] = {
                    "razao_social": str(linha[idx_razao]).strip() if linha[idx_razao] else "",
                    "categoria": str(linha[idx_cat]).strip() if linha[idx_cat] else "",
                    "moeda": str(linha[idx_moeda]).strip().upper() if linha[idx_moeda] else "BRL",
                }
    finally:
        wb.close()
    return cadastro


async def _buscar_moeda(client: httpx.AsyncClient, base_url: str, moeda: str) -> tuple[str, float]:
    resp = await client.get(f"{base_url.rstrip('/')}/cotacao/{moeda}-BRL")
    resp.raise_for_status()
    dados = resp.json()
    par = f"{moeda}BRL"
    bid = float(dados[par]["bid"]) if par in dados else float(dados["bid"])
    return moeda, bid


async def obter_cotacoes_paralelo(base_url: str, timeout: float) -> dict[str, float]:
    inicio = time.perf_counter()
    cotacoes = {"BRL": 1.0}
    async with httpx.AsyncClient(timeout=timeout) as client:
        resultados = await asyncio.gather(
            _buscar_moeda(client, base_url, "USD"),
            _buscar_moeda(client, base_url, "EUR"),
            return_exceptions=True,
        )
    for res in resultados:
        if isinstance(res, Exception):
            logger.error(f"Erro ao buscar cotação: {res}")
        else:
            cotacoes[res[0]] = res[1]
    logger.info(f"Cotações obtidas em paralelo em {time.perf_counter() - inicio:.2f}s.")
    return cotacoes


def detectar_anomalias(faturas: list[dict[str, Any]], limite_alcada: float) -> list[dict[str, str]]:
    anomalias: list[dict[str, str]] = []
    contagem = Counter(f["numero"] for f in faturas)
    for f in faturas:
        if contagem[f["numero"]] > 1:
            anomalias.append({"arquivo": f["arquivo"], "tipo": "NUMERO_DUPLICADO", "detalhe": f"Número {f['numero']} duplicado."})
        dt_em = datetime.strptime(f["emissao"], "%d/%m/%Y")
        dt_vc = datetime.strptime(f["vencimento"], "%d/%m/%Y")
        if dt_vc < dt_em:
            anomalias.append({"arquivo": f["arquivo"], "tipo": "VENCIMENTO_ANTES_EMISSAO", "detalhe": "Vencimento anterior à emissão."})
        if float(f["valor_brl"]) > limite_alcada:
            anomalias.append({"arquivo": f["arquivo"], "tipo": "VALOR_ACIMA_ALCADA", "detalhe": f"Valor R$ {f['valor_brl']:.2f} acima da alçada."})
    return sorted(anomalias, key=lambda x: (x["arquivo"], x["tipo"]))


def processar_faturas(config: dict[str, Any]) -> dict[str, Any]:
    dir_dados = Path(config["DIRETORIO_DADOS"])
    dir_saida = Path(config["DIRETORIO_SAIDA"])
    dir_saida.mkdir(parents=True, exist_ok=True)

    fornecedores = _carregar_fornecedores(dir_dados / "fornecedores.xlsx")
    cotacoes = asyncio.run(obter_cotacoes_paralelo(config["API_BASE_URL"], float(config["TIMEOUT_SEGUNDOS"])))

    faturas_ok: list[dict[str, Any]] = []
    pendencias: list[dict[str, str]] = []

    for pdf_path in sorted((dir_dados / "faturas").glob("*.pdf")):
        nome = pdf_path.name
        try:
            leitor = PdfReader(str(pdf_path))
            texto = "\n".join((p.extract_text() or "") for p in leitor.pages).strip()
            if not texto:
                raise ValueError("PDF vazio")
        except Exception:
            pendencias.append({"arquivo": nome, "motivo": "ARQUIVO_ILEGIVEL"})
            continue

        campos = extrair_campos_texto_fatura(texto)
        faltando = next((c for c in CAMPOS_OBRIGATORIOS if not campos.get(c)), None)
        if faltando:
            pendencias.append({"arquivo": nome, "motivo": f"CAMPO_AUSENTE:{faltando}"})
            continue

        doc_limpo = limpar_digitos(campos["documento"])
        forn = fornecedores.get(doc_limpo)
        if not forn:
            pendencias.append({"arquivo": nome, "motivo": "FORNECEDOR_NAO_CADASTRADO"})
            continue

        moeda = forn["moeda"] or "BRL"
        cotacao = cotacoes.get(moeda, 1.0)
        valor_orig = round(float(campos["valor_original"]), 2)
        valor_brl = round(valor_orig * cotacao, 2)

        faturas_ok.append({
            "arquivo": nome, "numero": campos["numero"], "documento": formatar_documento(doc_limpo),
            "razao_social": forn["razao_social"], "categoria": forn["categoria"],
            "emissao": campos["emissao"], "vencimento": campos["vencimento"],
            "moeda": moeda, "valor_original": valor_orig, "cotacao": cotacao,
            "valor_brl": valor_brl, "email_contato": campos["email_contato"],
        })
        logger.info(f"[{nome}] {campos['numero']} ok ({mascarar_email(campos['email_contato'])})")

    faturas_ok.sort(key=lambda x: x["numero"])
    pendencias.sort(key=lambda x: x["arquivo"])
    anomalias = detectar_anomalias(faturas_ok, float(config["LIMITE_ALCADA"]))

    resumo_map: dict[str, dict[str, Any]] = {}
    for f in faturas_ok:
        r = resumo_map.setdefault(f["razao_social"], {"razao_social": f["razao_social"], "qtd_faturas": 0, "total_brl": 0.0})
        r["qtd_faturas"] += 1
        r["total_brl"] = round(r["total_brl"] + f["valor_brl"], 2)
    resumo = sorted(resumo_map.values(), key=lambda x: -x["total_brl"])

    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "faturas"
    cols1 = ["arquivo", "numero", "documento", "razao_social", "categoria", "emissao", "vencimento", "moeda", "valor_original", "cotacao", "valor_brl", "email_contato"]
    ws1.append(cols1)
    for f in faturas_ok:
        ws1.append([f[c] for c in cols1])

    ws2 = wb.create_sheet("pendencias")
    ws2.append(["arquivo", "motivo"])
    for p in pendencias:
        ws2.append([p["arquivo"], p["motivo"]])

    ws3 = wb.create_sheet("resumo_fornecedor")
    ws3.append(["razao_social", "qtd_faturas", "total_brl"])
    for r in resumo:
        ws3.append([r["razao_social"], r["qtd_faturas"], r["total_brl"]])

    ws4 = wb.create_sheet("anomalias")
    ws4.append(["arquivo", "tipo", "detalhe"])
    for a in anomalias:
        ws4.append([a["arquivo"], a["tipo"], a["detalhe"]])

    wb.save(dir_saida / "relatorio_faturas.xlsx")
    return {"faturas": faturas_ok, "pendencias": pendencias, "resumo_fornecedor": resumo, "anomalias": anomalias}
