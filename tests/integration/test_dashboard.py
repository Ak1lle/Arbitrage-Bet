"""Ogni pagina della dashboard si apre senza eccezioni su un database popolato dal simulatore."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from football_quant.core.clock import ManualClock
from football_quant.core.settings import Settings
from football_quant.db.session import init_db, make_engine, session_factory
from football_quant.pipeline import Pipeline
from football_quant.providers.registry import build_providers
from tests.conftest import NOW

PAGES = ["overview", "live", "prematch", "matches", "bookmakers", "history", "performance", "settings"]


def _page(name):
    from football_quant.dashboard.views import bookmakers, history, matches, opportunities, overview, performance, settings_view

    {
        "overview": overview.render, "live": opportunities.render_live, "prematch": opportunities.render_prematch,
        "matches": matches.render, "bookmakers": bookmakers.render, "history": history.render,
        "performance": performance.render, "settings": settings_view.render,
    }[name]()


@pytest.fixture(scope="module")
def db_url(tmp_path_factory):
    url = f"sqlite:///{tmp_path_factory.mktemp('dash') / 'd.db'}"
    settings = Settings(_env_file=None, database_url=url, sim_base_time=NOW, sim_matches_per_competition=2)
    engine = make_engine(url)
    init_db(engine)
    clock = ManualClock(NOW)
    pipe = Pipeline(settings, session_factory(engine), build_providers(settings), clock)
    for _ in range(4):
        pipe.run_cycle()
        clock.advance(20)
    return url


@pytest.mark.parametrize("name", PAGES)
def test_page_renders(name, db_url, monkeypatch):
    monkeypatch.setenv("FQ_DATABASE_URL", db_url)
    at = AppTest.from_function(_page, args=(name,), default_timeout=120).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("SIMULATI" in e.value for e in at.error)  # il banner dei dati simulati è sempre visibile


def test_navigation_app(db_url, monkeypatch):
    monkeypatch.setenv("FQ_DATABASE_URL", db_url)
    app = Path(__file__).resolve().parents[2] / "src" / "football_quant" / "dashboard" / "app.py"
    at = AppTest.from_file(str(app), default_timeout=120).run()
    assert not at.exception
    assert at.title[0].value == "Overview"
