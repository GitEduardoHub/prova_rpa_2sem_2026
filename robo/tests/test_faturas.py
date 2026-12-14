import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.faturas import (
    detectar_anomalias,
    extrair_campos_texto_fatura,
    normalizar_valor_internacional,
)


def test_normalizar_valor_internacional():
    assert normalizar_valor_internacional("R$ 1.500,00") == 1500.00
    assert normalizar_valor_internacional("Total: USD 1,200.00") == 1200.00
    assert normalizar_valor_internacional("Total: 1500.00") == 1500.00
    assert normalizar_valor_internacional("") is None


def test_extrair_campos_leiaute_brasileiro_e_estrangeiro():
    texto_br = """
    NOTA FISCAL DE SERVIÇO
    Número: NF-2026-0010
    CNPJ: 11.222.333/0001-81
    Emissão: 10/12/2026
    Vencimento: 25/12/2026
    Contato: financeiro@empresa.com.br
    Valor Total: R$ 3.450,80
    """
    campos_br = extrair_campos_texto_fatura(texto_br)
    assert campos_br["numero"] == "NF-2026-0010"
    assert campos_br["documento"] == "11.222.333/0001-81"
    assert campos_br["emissao"] == "10/12/2026"
    assert campos_br["vencimento"] == "25/12/2026"
    assert campos_br["valor_original"] == 3450.80
    assert campos_br["email_contato"] == "financeiro@empresa.com.br"

    texto_us = """
    INVOICE NF-2026-0020
    NIF: 987654321
    Issue Date: 2026-12-01
    Due Date: 2026-12-15
    Billing email: billing@globalcloud.com
    Total: USD 1,200.00
    """
    campos_us = extrair_campos_texto_fatura(texto_us)
    assert campos_us["numero"] == "NF-2026-0020"
    assert campos_us["documento"] == "987654321"
    assert campos_us["emissao"] == "01/12/2026"
    assert campos_us["vencimento"] == "15/12/2026"
    assert campos_us["valor_original"] == 1200.00
    assert campos_us["email_contato"] == "billing@globalcloud.com"


def test_detectar_anomalias():
    faturas = [
        {
            "arquivo": "f1.pdf",
            "numero": "NF-2026-0001",
            "emissao": "10/12/2026",
            "vencimento": "05/12/2026",
            "valor_brl": 15000.00,
        },
        {
            "arquivo": "f2.pdf",
            "numero": "NF-2026-0001",
            "emissao": "10/12/2026",
            "vencimento": "20/12/2026",
            "valor_brl": 500.00,
        },
    ]
    anomalias = detectar_anomalias(faturas, limite_alcada=10000.00)
    tipos_f1 = [a["tipo"] for a in anomalias if a["arquivo"] == "f1.pdf"]
    tipos_f2 = [a["tipo"] for a in anomalias if a["arquivo"] == "f2.pdf"]

    assert tipos_f1 == ["NUMERO_DUPLICADO", "VALOR_ACIMA_ALCADA", "VENCIMENTO_ANTES_EMISSAO"]
    assert tipos_f2 == ["NUMERO_DUPLICADO"]
