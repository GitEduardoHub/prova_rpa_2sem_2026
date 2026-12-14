# Robô Contas a Pagar - ContaFacil BPO

Automação em Python do fluxo de Contas a Pagar (`main.py` -> `lote`, `catalogo`, `faturas`, `erp`, `portal`, `desktop`, `email` e `tudo`).

## Como rodar
1. Ative o ambiente virtual (`.venv\Scripts\Activate.ps1`) e instale `pip install -r robo\requirements.txt`.
2. Copie `robo/.env.example` para `robo/.env` e preencha suas variáveis.
3. Inicie `python sistema/servidor.py --reset` e execute `python main.py` dentro de `robo/`.

## Decisões e Limitações
- **`httpx` + `asyncio` no câmbio:** Escolhido no lugar de `requests` sequencial para buscar USD e EUR em paralelo (~1s total em vez de ~2s).
- **`queue.Queue` + 2 *threads* no ERP:** Evita travar o lote inteiro durante as retentativas exponenciais de HTTP `503`.
- **Estado atômico (`estado.json`):** Gravação via arquivo temporário + `os.replace` com `Lock` para permitir retomada sem duplicidade.
- **Regex por campo nos PDFs:** Suporta os 3 leiautes (`Supplier ID`, `Tax ID`, `Due`, `Date`) sem depender de posição fixa de linha.
- **Limitações:** `PyAutoGUI` depende do foco e visibilidade da janela do ERP Desktop (melhoria: usar `pywinauto`); PDFs puramente imagem sem texto caem em `ARQUIVO_ILEGIVEL` (melhoria: adicionar OCR com Tesseract).
