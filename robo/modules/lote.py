import csv
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any
import openpyxl
from utils.logger import obter_logger

logger = obter_logger()

CABECALHO_SAIDA = ["lote", "id_pagamento", "cnpj", "valor", "vencimento", "status"]


def limpar_digitos(texto: str | None) -> str:
    """Extrai apenas os caracteres numéricos de uma string."""
    if not texto:
        return ""
    return re.sub(r"\D", "", str(texto))


def validar_cnpj(cnpj: str | None) -> bool:
    """Valida um CNPJ de 14 dígitos aplicando o algoritmo oficial dos dígitos verificadores."""
    digitos = limpar_digitos(cnpj)
    if len(digitos) != 14:
        return False

    # Rejeita sequências com todos os dígitos iguais (ex: 00000000000000)
    if digitos == digitos[0] * 14:
        return False

    pesos_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma_1 = sum(int(d) * p for d, p in zip(digitos[:12], pesos_1))
    resto_1 = soma_1 % 11
    dv_1 = 0 if resto_1 < 2 else 11 - resto_1

    if int(digitos[12]) != dv_1:
        return False

    pesos_2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma_2 = sum(int(d) * p for d, p in zip(digitos[:13], pesos_2))
    resto_2 = soma_2 % 11
    dv_2 = 0 if resto_2 < 2 else 11 - resto_2

    return int(digitos[13]) == dv_2


def formatar_cnpj(cnpj: str | None) -> str:
    """Formata um CNPJ válido de 14 dígitos no padrão 00.000.000/0000-00."""
    digitos = limpar_digitos(cnpj)
    if len(digitos) != 14:
        return (cnpj or "").strip()
    return f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}/{digitos[8:12]}-{digitos[12:14]}"


def normalizar_valor(valor_bruto: str | float | int | None) -> float | None:
    """Converte textos monetários sujos para float ou retorna None se inválido."""
    if valor_bruto is None:
        return None
    if isinstance(valor_bruto, (int, float)):
        numero = float(valor_bruto)
        return None if (math.isnan(numero) or math.isinf(numero)) else numero

    texto = str(valor_bruto).strip()
    if not texto:
        return None

    # Remove símbolo R$ (maiúsculo/minúsculo) e espaços comuns ou inseparáveis
    texto = re.sub(r"r\$", "", texto, flags=re.IGNORECASE)
    texto = texto.replace("\xa0", "").replace(" ", "").strip()

    if not texto:
        return None

    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")

    try:
        numero = float(texto)
    except ValueError:
        return None

    if math.isnan(numero) or math.isinf(numero):
        return None
    return numero


def normalizar_vencimento(data_bruta: str | None) -> str | None:
    """Converte datas dd/mm/aaaa ou aaaa-mm-dd para dd/mm/aaaa."""
    if not data_bruta:
        return None
    texto = str(data_bruta).strip()
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(texto, formato)
            return dt.strftime("%d/%m/%Y")
        except ValueError:
            continue
    return None


def carregar_cadastro_fornecedores(caminho_xlsx: Path) -> dict[str, dict[str, str]]:
    """Lê dados/fornecedores.xlsx e indexa os fornecedores pelos 14 dígitos do CNPJ."""
    cadastro: dict[str, dict[str, str]] = {}
    workbook = None
    try:
        workbook = openpyxl.load_workbook(caminho_xlsx, read_only=True, data_only=True)
        planilha = workbook.active
        linhas = planilha.iter_rows(values_only=True)
        cabecalho_bruto = next(linhas, None)
        if not cabecalho_bruto:
            return cadastro

        cabecalho = [str(col).strip().lower() if col is not None else "" for col in cabecalho_bruto]

        idx_doc = next(
            (i for i, col in enumerate(cabecalho) if "cnpj" in col or "documento" in col),
            None,
        )
        idx_razao = next((i for i, col in enumerate(cabecalho) if "razao" in col), None)
        idx_cat = next((i for i, col in enumerate(cabecalho) if "categoria" in col), None)
        idx_moeda = next((i for i, col in enumerate(cabecalho) if "moeda" in col), None)

        if idx_doc is None:
            logger.error("Coluna de CNPJ/documento não encontrada em fornecedores.xlsx.")
            return cadastro

        for linha in linhas:
            if not linha or idx_doc >= len(linha) or linha[idx_doc] is None:
                continue
            doc_limpo = limpar_digitos(str(linha[idx_doc]))
            if len(doc_limpo) == 14:
                cadastro[doc_limpo] = {
                    "razao_social": str(linha[idx_razao]).strip()
                    if idx_razao is not None and idx_razao < len(linha) and linha[idx_razao] is not None
                    else "",
                    "categoria": str(linha[idx_cat]).strip()
                    if idx_cat is not None and idx_cat < len(linha) and linha[idx_cat] is not None
                    else "",
                    "moeda": str(linha[idx_moeda]).strip()
                    if idx_moeda is not None and idx_moeda < len(linha) and linha[idx_moeda] is not None
                    else "BRL",
                }
    except Exception as erro:
        logger.error(f"Erro ao ler cadastro de fornecedores '{caminho_xlsx}': {erro}")
    finally:
        if workbook is not None:
            workbook.close()
        logger.info(f"Finalizada tentativa de leitura de '{caminho_xlsx.name}'.")

    return cadastro


def avaliar_registros_lote(
    nome_lote: str,
    registros: list[dict[str, str]],
    fornecedores: dict[str, dict[str, str]],
    limite_alcada: float,
    limite_marketing: float,
) -> list[dict[str, str]]:
    """Aplica as 5 regras de negócio linha a linha em um lote de pagamento."""
    resultados: list[dict[str, str]] = []
    lote_interrompido = False

    for linha in registros:
        id_pagamento = (linha.get("id_pagamento") or "").strip()

        if lote_interrompido:
            resultados.append(
                {
                    "lote": nome_lote,
                    "id_pagamento": id_pagamento,
                    "cnpj": "",
                    "valor": "",
                    "vencimento": "",
                    "status": "NAO_PROCESSADO",
                }
            )
            logger.info(f"[{nome_lote}] Pagamento {id_pagamento}: status=NAO_PROCESSADO")
            continue

        cnpj_bruto = (linha.get("cnpj_fornecedor") or linha.get("cnpj") or "").strip()
        valor_bruto = (linha.get("valor") or "").strip()
        vencimento_bruto = (linha.get("vencimento") or "").strip()

        valor_num = normalizar_valor(valor_bruto)
        vencimento_norm = normalizar_vencimento(vencimento_bruto)

        # Regra 1: Valor inválido ou <= 0 -> ERRO_CRITICO e break no lote
        if valor_num is None or valor_num <= 0:
            resultados.append(
                {
                    "lote": nome_lote,
                    "id_pagamento": id_pagamento,
                    "cnpj": "",
                    "valor": "",
                    "vencimento": "",
                    "status": "ERRO_CRITICO",
                }
            )
            logger.error(
                f"[{nome_lote}] Pagamento {id_pagamento}: ERRO_CRITICO (valor inválido '{valor_bruto}'). Interrompendo lote."
            )
            lote_interrompido = True
            # Marca as linhas restantes do laço sem perder a ordem
            indice_atual = registros.index(linha)
            for restante in registros[indice_atual + 1 :]:
                id_rest = (restante.get("id_pagamento") or "").strip()
                resultados.append(
                    {
                        "lote": nome_lote,
                        "id_pagamento": id_rest,
                        "cnpj": "",
                        "valor": "",
                        "vencimento": "",
                        "status": "NAO_PROCESSADO",
                    }
                )
                logger.info(f"[{nome_lote}] Pagamento {id_rest}: status=NAO_PROCESSADO")
            break

        valor_formatado = f"{valor_num:.2f}"
        venc_saida = vencimento_norm if vencimento_norm else vencimento_bruto

        # Regra 2: CNPJ inválido -> REJEITADO_CADASTRO
        if not validar_cnpj(cnpj_bruto):
            resultados.append(
                {
                    "lote": nome_lote,
                    "id_pagamento": id_pagamento,
                    "cnpj": cnpj_bruto,
                    "valor": valor_formatado,
                    "vencimento": venc_saida,
                    "status": "REJEITADO_CADASTRO",
                }
            )
            logger.warning(
                f"[{nome_lote}] Pagamento {id_pagamento}: REJEITADO_CADASTRO (CNPJ inválido '{cnpj_bruto}')."
            )
            continue

        cnpj_formatado = formatar_cnpj(cnpj_bruto)
        cnpj_limpo = limpar_digitos(cnpj_bruto)

        # Regra 3: Valor > LIMITE_ALCADA -> AUDITORIA
        if valor_num > limite_alcada:
            resultados.append(
                {
                    "lote": nome_lote,
                    "id_pagamento": id_pagamento,
                    "cnpj": cnpj_formatado,
                    "valor": valor_formatado,
                    "vencimento": venc_saida,
                    "status": "AUDITORIA",
                }
            )
            logger.warning(
                f"[{nome_lote}] Pagamento {id_pagamento}: AUDITORIA (valor {valor_formatado} acima da alçada {limite_alcada:.2f})."
            )
            continue

        # Regra 4: Categoria Marketing e valor > LIMITE_MARKETING -> AUDITORIA
        dados_fornecedor = fornecedores.get(cnpj_limpo)
        if dados_fornecedor:
            categoria = dados_fornecedor.get("categoria", "").strip().lower()
            if categoria == "marketing" and valor_num > limite_marketing:
                resultados.append(
                    {
                        "lote": nome_lote,
                        "id_pagamento": id_pagamento,
                        "cnpj": cnpj_formatado,
                        "valor": valor_formatado,
                        "vencimento": venc_saida,
                        "status": "AUDITORIA",
                    }
                )
                logger.warning(
                    f"[{nome_lote}] Pagamento {id_pagamento}: AUDITORIA (Marketing acima de {limite_marketing:.2f})."
                )
                continue

        # Regra 5: Demais casos -> APROVADO
        resultados.append(
            {
                "lote": nome_lote,
                "id_pagamento": id_pagamento,
                "cnpj": cnpj_formatado,
                "valor": valor_formatado,
                "vencimento": venc_saida,
                "status": "APROVADO",
            }
        )
        logger.info(
            f"[{nome_lote}] Pagamento {id_pagamento}: APROVADO (valor={valor_formatado})."
        )

    return resultados


def ler_arquivo_lote(caminho_arquivo: Path) -> list[dict[str, str]]:
    """Lê um CSV de lote separado por ';' com tratamento de exceções e finally."""
    registros: list[dict[str, str]] = []
    try:
        with open(caminho_arquivo, mode="r", encoding="utf-8-sig", newline="") as arquivo:
            leitor = csv.reader(arquivo, delimiter=";")
            cabecalho_bruto = next(leitor, None)
            if not cabecalho_bruto:
                logger.warning(f"Arquivo de lote vazio: '{caminho_arquivo}'.")
                return registros

            cabecalho = [col.strip().lower() for col in cabecalho_bruto]
            for linha in leitor:
                if not linha or all(not celula.strip() for celula in linha):
                    continue
                registro = {
                    cabecalho[i]: (linha[i].strip() if i < len(linha) else "")
                    for i in range(len(cabecalho))
                }
                registros.append(registro)
    except (OSError, UnicodeDecodeError) as erro:
        logger.error(f"Falha ao abrir ou ler o lote '{caminho_arquivo}': {erro}")
    finally:
        logger.info(f"Encerrada tentativa de leitura do arquivo '{caminho_arquivo.name}'.")

    return registros


def processar_lotes(config: dict[str, Any]) -> list[dict[str, str]]:
    """Orquestra a leitura dos lotes CSV e grava robo/saida/lote_resultado.csv."""
    dir_dados = Path(config["DIRETORIO_DADOS"])
    dir_saida = Path(config["DIRETORIO_SAIDA"])
    dir_saida.mkdir(parents=True, exist_ok=True)

    fornecedores = carregar_cadastro_fornecedores(dir_dados / "fornecedores.xlsx")
    pasta_lotes = dir_dados / "lotes"

    arquivos_lote = sorted(pasta_lotes.glob("lote_*.csv")) if pasta_lotes.exists() else []
    if not arquivos_lote:
        logger.error(f"Nenhum arquivo 'lote_*.csv' encontrado em '{pasta_lotes}'.")

    todos_resultados: list[dict[str, str]] = []
    for arquivo_lote in arquivos_lote:
        registros = ler_arquivo_lote(arquivo_lote)
        resultados_lote = avaliar_registros_lote(
            nome_lote=arquivo_lote.stem,
            registros=registros,
            fornecedores=fornecedores,
            limite_alcada=float(config["LIMITE_ALCADA"]),
            limite_marketing=float(config["LIMITE_MARKETING"]),
        )
        todos_resultados.extend(resultados_lote)

    caminho_saida = dir_saida / "lote_resultado.csv"
    try:
        with open(caminho_saida, mode="w", encoding="utf-8", newline="") as arquivo_csv:
            escritor = csv.DictWriter(arquivo_csv, fieldnames=CABECALHO_SAIDA)
            escritor.writeheader()
            escritor.writerows(todos_resultados)
        logger.info(
            f"Arquivo '{caminho_saida}' gerado com {len(todos_resultados)} registro(s)."
        )
    except OSError as erro:
        logger.error(f"Erro ao gravar '{caminho_saida}': {erro}")
    finally:
        logger.info("Finalizada etapa de geração de lote_resultado.csv.")

    return todos_resultados
