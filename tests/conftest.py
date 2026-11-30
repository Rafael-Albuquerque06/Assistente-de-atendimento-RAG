import pytest

from scripts.seed import popular


@pytest.fixture
def banco(tmp_path, monkeypatch):
    caminho = tmp_path / "loja.db"
    popular(caminho, n_clientes=3, n_pedidos=6, sobrescrever=True)
    monkeypatch.setattr("app.db.CAMINHO_BANCO", caminho)
    monkeypatch.setattr("app.tools.CAMINHO_BANCO", caminho)
    return caminho
