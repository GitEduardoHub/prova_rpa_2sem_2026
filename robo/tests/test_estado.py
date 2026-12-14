import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils.estado import GerenciadorEstado


def test_persistencia_e_retomada(tmp_path: Path):
    # Primeira execução: salva 2 itens
    estado_1 = GerenciadorEstado(tmp_path)
    estado_1.registrar_item("erp", "NF-2026-0001", {"status": "LANCADO", "id_erp": "ERP-1"})
    estado_1.registrar_item("portal", "NF-2026-0002", {"status": "APROVADA", "protocolo": "PRT-99"})

    assert estado_1.ja_concluido("erp", "NF-2026-0001") is True
    assert estado_1.ja_concluido("erp", "NF-2026-9999") is False

    # Segunda instância (simula reinício após interrupção): deve recuperar os dados do disco
    estado_2 = GerenciadorEstado(tmp_path)
    item_erp = estado_2.obter_item("erp", "NF-2026-0001")
    assert item_erp is not None
    assert item_erp["id_erp"] == "ERP-1"

    item_portal = estado_2.obter_item("portal", "NF-2026-0002")
    assert item_portal is not None
    assert item_portal["protocolo"] == "PRT-99"

    # Limpar estado deve apagar o arquivo e zerar a memória
    estado_2.limpar()
    assert estado_2.ja_concluido("erp", "NF-2026-0001") is False
    assert not (tmp_path / "estado.json").exists()


def test_concorrencia_threads(tmp_path: Path):
    estado = GerenciadorEstado(tmp_path)

    def gravar(indice: int) -> None:
        estado.registrar_item("erp", f"NF-{indice}", {"indice": indice})

    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(gravar, range(20)))

    estado_recarregado = GerenciadorEstado(tmp_path)
    for i in range(20):
        assert estado_recarregado.ja_concluido("erp", f"NF-{i}") is True
