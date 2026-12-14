import sys
from pathlib import Path
from urllib.robotparser import RobotFileParser

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.catalogo import extrair_produtos_html


def test_extrair_produtos_html_promocao_e_paginacao():
    html_exemplo = """
    <html>
      <body>
        <article class="produto-card produto-card--promo" data-sku="SKU-1001">
          <h3 class="produto-nome">
            Cadeira   ergonomica   Pro
          </h3>
          <p class="produto-meta">SKU: <span class="sku">SKU-1001</span> | Fornecedor: <span class="fornecedor">Brilho Servicos de Limpeza ME</span></p>
          <div class="precos">
            <span class="preco preco--regular preco--riscado">R$ 1.249,90</span>
            <span class="preco preco--promocional">R$ 999,90</span>
          </div>
        </article>
        <article class="produto-card" data-sku="SKU-1002">
          <h3 class="produto-nome">Mesa de escritorio 1,40m</h3>
          <p class="produto-meta">SKU: <span class="sku">SKU-1002</span> | Fornecedor: <span class="fornecedor">Delta Papelaria e Escritorio Ltda</span></p>
          <div class="precos">
            <span class="preco preco--regular">R$ 879,00</span>
          </div>
        </article>
        <a href="/catalogo/pagina-2.html">Próxima</a>
      </body>
    </html>
    """
    produtos, proximo = extrair_produtos_html(html_exemplo)

    assert len(produtos) == 2
    assert proximo == "/catalogo/pagina-2.html"

    assert produtos[0]["sku"] == "SKU-1001"
    assert produtos[0]["nome"] == "Cadeira ergonomica Pro"
    assert produtos[0]["fornecedor"] == "Brilho Servicos de Limpeza ME"
    assert produtos[0]["preco"] == "999.90"
    assert produtos[0]["em_promocao"] == "sim"

    assert produtos[1]["sku"] == "SKU-1002"
    assert produtos[1]["preco"] == "879.00"
    assert produtos[1]["em_promocao"] == "nao"


def test_robots_txt_bloqueio_e_crawl_delay():
    rp = RobotFileParser()
    rp.parse(
        [
            "User-agent: *",
            "Disallow: /catalogo/interno/",
            "Crawl-delay: 1",
        ]
    )
    assert rp.can_fetch("ContaFacilBot/1.0", "http://localhost:8000/catalogo/") is True
    assert rp.can_fetch("ContaFacilBot/1.0", "http://localhost:8000/catalogo/interno/") is False
    assert rp.crawl_delay("ContaFacilBot/1.0") == 1
