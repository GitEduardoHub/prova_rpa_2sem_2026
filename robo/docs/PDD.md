# PDD - Contas a Pagar (ContaFacil BPO)

## 1. Matriz de Viabilidade
| Etapa | Regras | Dados | Volume | Estabilidade | Decisão | Justificativa |
|---|---|---|---|---|---|---|
| Lotes CSV | Claras | Semi-estruturados | Alto | Alta | Automatizar | Validação repetitiva de CNPJ e alçada. |
| ERP Desktop | Claras | Estruturados | Médio | Média | Automatizar | Digitação repetitiva via PyAutoGUI. |
| Catálogo Web | Claras | Estruturados | Médio | Alta | Automatizar | Coleta periódica respeitando `robots.txt`. |
| PDFs e Câmbio | Claras | 3 leiautes | Alto | Alta | Automatizar | Regex e câmbio paralelo reduzem erro manual. |
| API ERP e Portal | Claras | Estruturados | Alto | Média | Automatizar | Fila com retry e Selenium agilizam lançamentos. |

## 2. AS-IS, TO-BE e Regras de Negócio
- **AS-IS:** Conferência manual de CSVs, digitação item a item no ERP legado, leitura de PDFs com conversão manual de moeda, lançamento na API, aprovação manual no portal e envio de e-mail.
- **TO-BE:** Execução via `main.py` automatizando validação de lotes, raspagem do catálogo, extração de PDFs com câmbio paralelo, envio com retry na API, aprovação no portal, digitação no ERP desktop e resumo por e-mail.
- **Escalonamento humano:** Acima de `LIMITE_ALCADA` ou `LIMITE_MARKETING` vai para `AUDITORIA` / `AGUARDANDO_HUMANO`; CNPJ inválido ou valor `<= 0` vira `REJEITADO_CADASTRO` / `ERRO_CRITICO`; PDFs com falha ou anomalias vão para o Excel.

## 3. Sistemas, Controles e Riscos
- **Sistemas e saídas:** CSV/Excel (`lote_resultado.csv`, `relatorio_faturas.xlsx`), ERP Desktop (`erp_desktop.csv` + prints), Catálogo (`catalogo.csv`), API ERP com token Bearer (`lancamentos_erp.csv`), Portal Web (`portal_*.csv`) e SMTP.
- **Alçada e segregação de funções:** Os limites são definidos pela gestão no `.env`. Como o mesmo robô lança e aprova até a alçada, há risco de aprovar valor extraído errado; recomenda-se exigir pedido de compra conciliado e manter revisão humana acima do limite.
- **Retomada:** O `estado.json` evita duplicidade (`JA_LANCADO`). Se o servidor for resetado (`--reset`), é preciso limpar o estado com `--limpar-estado`.
