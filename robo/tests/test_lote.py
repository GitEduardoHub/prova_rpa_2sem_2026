import sys
from pathlib import Path

# Garante que a pasta robo/ esteja no sys.path ao rodar pytest
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.lote import (
    avaliar_registros_lote,
    formatar_cnpj,
    normalizar_valor,
    normalizar_vencimento,
    validar_cnpj,
)


def test_validar_cnpj_validos_e_invalidos():
    assert validar_cnpj("11.222.333/0001-81") is True
    assert validar_cnpj("11222333000181") is True
    assert formatar_cnpj("11222333000181") == "11.222.333/0001-81"

    # Inválidos: dígito verificador errado, tamanho incorreto, repetidos e vazio
    assert validar_cnpj("11.222.333/0001-82") is False
    assert validar_cnpj("123456") is False
    assert validar_cnpj("00.000.000/0000-00") is False
    assert validar_cnpj("") is False


def test_normalizar_valor():
    assert normalizar_valor("1.250,00") == 1250.00
    assert normalizar_valor("R$ 12.500,00") == 12500.00
    assert normalizar_valor("830.40") == 830.40
    assert normalizar_valor("450,9") == 450.90
    assert normalizar_valor("0") == 0.0
    assert normalizar_valor("-10,50") == -10.50

    # Inválidos
    assert normalizar_valor("") is None
    assert normalizar_valor("abc") is None
    assert normalizar_valor(None) is None


def test_normalizar_vencimento():
    assert normalizar_vencimento("25/12/2026") == "25/12/2026"
    assert normalizar_vencimento("2026-12-25") == "25/12/2026"
    assert normalizar_vencimento("31/02/2026") is None
    assert normalizar_vencimento("invalido") is None


def test_avaliar_registros_lote_regras_e_break():
    fornecedores = {
        "11222333000181": {"razao_social": "Agencia Alpha", "categoria": "Marketing"},
        "11444777000161": {"razao_social": "Tech Beta", "categoria": "Tecnologia"},
    }

    registros = [
        # 1. Aprovado normal
        {
            "id_pagamento": "PAG-01",
            "cnpj_fornecedor": "11444777000161",
            "valor": "R$ 2.500,00",
            "vencimento": "2026-12-20",
        },
        # 2. Marketing acima de 5000 -> AUDITORIA
        {
            "id_pagamento": "PAG-02",
            "cnpj_fornecedor": "11.222.333/0001-81",
            "valor": "6.000,00",
            "vencimento": "21/12/2026",
        },
        # 3. CNPJ inválido -> REJEITADO_CADASTRO (mantém CNPJ original sem espaços)
        {
            "id_pagamento": "PAG-03",
            "cnpj_fornecedor": " 99.999.999/0001-00 ",
            "valor": "500,00",
            "vencimento": "22/12/2026",
        },
        # 4. Valor zero/inválido -> ERRO_CRITICO e interrompe o lote
        {
            "id_pagamento": "PAG-04",
            "cnpj_fornecedor": "11444777000161",
            "valor": "0,00",
            "vencimento": "23/12/2026",
        },
        # 5. Linha após ERRO_CRITICO -> NAO_PROCESSADO
        {
            "id_pagamento": "PAG-05",
            "cnpj_fornecedor": "11444777000161",
            "valor": "100,00",
            "vencimento": "24/12/2026",
        },
    ]

    saida = avaliar_registros_lote(
        nome_lote="lote_teste",
        registros=registros,
        fornecedores=fornecedores,
        limite_alcada=10000.00,
        limite_marketing=5000.00,
    )

    assert len(saida) == 5
    assert saida[0]["status"] == "APROVADO"
    assert saida[0]["cnpj"] == "11.444.777/0001-61"
    assert saida[0]["vencimento"] == "20/12/2026"

    assert saida[1]["status"] == "AUDITORIA"
    assert saida[2]["status"] == "REJEITADO_CADASTRO"
    assert saida[2]["cnpj"] == "99.999.999/0001-00"

    assert saida[3]["status"] == "ERRO_CRITICO"
    assert saida[3]["cnpj"] == ""

    assert saida[4]["status"] == "NAO_PROCESSADO"
    assert saida[4]["valor"] == ""


def test_mudanca_limite_alcada():
    registros = [
        {
            "id_pagamento": "PAG-10",
            "cnpj_fornecedor": "11444777000161",
            "valor": "8000.00",
            "vencimento": "15/12/2026",
        }
    ]
    # Com alçada de 7000, 8000 vai para AUDITORIA
    saida_auditoria = avaliar_registros_lote("lote_x", registros, {}, 7000.0, 5000.0)
    assert saida_auditoria[0]["status"] == "AUDITORIA"

    # Com alçada de 9000, 8000 é APROVADO
    saida_aprovado = avaliar_registros_lote("lote_x", registros, {}, 9000.0, 5000.0)
    assert saida_aprovado[0]["status"] == "APROVADO"
