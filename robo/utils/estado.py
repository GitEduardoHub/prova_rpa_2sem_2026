import json
import os
import threading
from pathlib import Path
from typing import Any
from utils.logger import obter_logger

logger = obter_logger()


class GerenciadorEstado:
    """Gerencia a persistência atômica e thread-safe do progresso em estado.json."""

    def __init__(self, diretorio_estado: str | Path) -> None:
        self.diretorio = Path(diretorio_estado)
        self.diretorio.mkdir(parents=True, exist_ok=True)
        self.arquivo_estado = self.diretorio / "estado.json"
        self._trava = threading.Lock()
        self._dados: dict[str, dict[str, Any]] = self._carregar()

    def _carregar(self) -> dict[str, dict[str, Any]]:
        """Carrega o estado salvo em disco ou inicia uma estrutura vazia."""
        if not self.arquivo_estado.exists():
            return {"erp": {}, "portal": {}, "desktop": {}}

        try:
            with open(self.arquivo_estado, mode="r", encoding="utf-8") as arquivo:
                conteudo = json.load(arquivo)
                if isinstance(conteudo, dict):
                    conteudo.setdefault("erp", {})
                    conteudo.setdefault("portal", {})
                    conteudo.setdefault("desktop", {})
                    return conteudo
        except (OSError, json.JSONDecodeError) as erro:
            logger.error(f"Falha ao ler '{self.arquivo_estado}': {erro}. Iniciando estado limpo.")

        return {"erp": {}, "portal": {}, "desktop": {}}

    def _salvar_atomico(self) -> None:
        """Grava o estado em arquivo temporário e substitui estado.json atomicamente."""
        self.diretorio.mkdir(parents=True, exist_ok=True)
        arquivo_temp = self.diretorio / f"estado_{threading.get_ident()}.tmp"
        try:
            with open(arquivo_temp, mode="w", encoding="utf-8") as arquivo:
                json.dump(self._dados, arquivo, ensure_ascii=False, indent=2)
            os.replace(arquivo_temp, self.arquivo_estado)
        except OSError as erro:
            logger.error(f"Erro ao persistir estado em '{self.arquivo_estado}': {erro}")
            if arquivo_temp.exists():
                arquivo_temp.unlink(missing_ok=True)

    def registrar_item(self, etapa: str, chave_item: str, dados_item: dict[str, Any]) -> None:
        """Registra um item concluído e salva imediatamente no disco."""
        with self._trava:
            self._dados.setdefault(etapa, {})
            self._dados[etapa][str(chave_item)] = dados_item
            self._salvar_atomico()

    def obter_item(self, etapa: str, chave_item: str) -> dict[str, Any] | None:
        """Retorna os dados salvos de um item já processado, ou None se inédito."""
        with self._trava:
            return self._dados.get(etapa, {}).get(str(chave_item))

    def ja_concluido(self, etapa: str, chave_item: str) -> bool:
        """Verifica se o item já possui registro concluído na etapa informada."""
        return self.obter_item(etapa, chave_item) is not None

    def limpar(self) -> None:
        """Apaga o arquivo estado.json e zera o progresso em memória."""
        with self._trava:
            self._dados = {"erp": {}, "portal": {}, "desktop": {}}
            if self.arquivo_estado.exists():
                try:
                    self.arquivo_estado.unlink()
                    logger.info(f"Arquivo de estado removido: '{self.arquivo_estado}'.")
                except OSError as erro:
                    logger.error(f"Não foi possível remover '{self.arquivo_estado}': {erro}")
            else:
                logger.info("Nenhum arquivo de estado anterior encontrado para limpar.")
