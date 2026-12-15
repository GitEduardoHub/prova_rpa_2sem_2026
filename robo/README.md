# Robô Contas a Pagar - ContaFacil BPO

Automação em Python do processo de Contas a Pagar (`main.py`).

## Estrutura e Execução
- `config/`: leitura tipada do `.env` (`settings.py`).
- `modules/`: `lote.py`, `catalogo.py`, `faturas.py`, `erp.py`, `portal.py`, `desktop.py` e `notificacao.py`.
- `utils/`: logs rotativos com máscara de e-mail (`logger.py`) e controle de estado (`estado.py`).

1. Ative a `.venv` e instale `pip install -r robo\requirements.txt`.
2. Copie `robo/.env.example` para `robo/.env` e configure as variáveis.
3. Com `python sistema/servidor.py --reset` rodando, execute dentro de `robo/`:
   `python main.py` (menu) ou `python main.py tudo --limpar-estado` (e `python main.py desktop` com o ERP aberto).

## Decisões e Limitações
- **`httpx` + `asyncio`:** Busca USD e EUR em paralelo (~1s no total em vez de ~2s sequencial).
- **`queue.Queue` + 2 *threads*:** Evita travar os lançamentos do ERP durante retentativas exponenciais em HTTP `503`.
- **Estado atômico (`estado.json`):** Gravação temporária + `os.replace` com `Lock` para retomada segura.
- **Regex por campo:** Extrai os 3 leiautes de PDF (`Supplier ID`, `Tax ID`, `Due`, `Date`) sem depender de linha fixa.
- **Limitações:** `PyAutoGUI` depende do foco da janela do ERP Desktop (melhoria: usar `pywinauto`); PDFs sem camada de texto caem em `ARQUIVO_ILEGIVEL` (melhoria: adicionar OCR/Tesseract).
