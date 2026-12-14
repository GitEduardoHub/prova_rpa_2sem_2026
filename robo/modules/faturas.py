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
