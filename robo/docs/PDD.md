# PDD - Processo de Contas a Pagar (ContaFacil BPO)

## 1. Matriz de Viabilidade
| Etapa | Regras | Dados | Volume | Estabilidade | Decisão |
|---|---|---|---|---|---|
| Validação de Lotes CSV | Claras | Semi-estruturados | Alto | Alta | Automatizar |
| ERP Desktop (Tkinter) | Claras | Estruturados | Médio | Média | Automatizar |
| Catálogo Web | Claras | Estruturados | Médio | Alta | Automatizar |
| PDFs e Câmbio | Claras | Não estruturados (3 leiautes) | Alto | Alta | Automatizar |
| API ERP e Portal Web | Claras | Estruturados | Alto | Média (503) | Automatizar |

## 2. AS-IS vs. TO-BE e Regras de Negócio
- **AS-IS:** Conferência manual de CSVs, digitação item a item no ERP legado, leitura manual de PDFs com conversão de moeda, lançamento na API, aprovação fatura por fatura no portal e envio manual de e-mail.
- **TO-BE:** Execução automatizada via CLI/menu (`main.py`) com validação de CNPJ, conversão cambial paralela, fila com retentativas na API, aprovação web via Selenium, digitação via PyAutoGUI e resumo por e-mail.
- **Escalonamento humano:** Itens acima de `LIMITE_ALCADA` ou `LIMITE_MARKETING` viram `AUDITORIA` / `AGUARDANDO_HUMANO`; CNPJs inválidos ou valores `<= 0` geram `REJEITADO_CADASTRO` / `ERRO_CRITICO`; PDFs com falha ou anomalias vão para o Excel.

## 3. Sistemas, Controles e Riscos
- **Sistemas:** CSV/Excel locais, ERP Desktop (`"ERP Legado - Contas a Pagar"`), Catálogo Web, API REST (`/cotacao` e `/erp/lancamentos` com `Bearer`), Portal Web e SMTP.
- **Alçada e segregação:** Os limites ficam no `.env` (definidos pela gestão). Como o mesmo robô lança e aprova até a alçada, há risco de aprovar valor extraído errado; recomenda-se exigir pedido de compra conciliado e manter revisão humana acima do limite.
- **Retomada e divergência:** O `estado.json` evita reenvios (`JA_LANCADO`). Se o servidor for resetado (`--reset`), o `estado.json` fica dessincronizado e precisa ser limpo com `--limpar-estado`.
