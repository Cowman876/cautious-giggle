import pytest


@pytest.fixture(autouse=True)
def isolate_teeon_cooldown(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "golf_dashboard.teeon.COOLDOWN_FILE",
        tmp_path / "teeon_last_refresh.json",
    )
