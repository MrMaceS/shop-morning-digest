"""Секреты не должны попадать в консоль и output/, LLM не должна ломать сводку."""
import json
import shutil
import sys

import pytest
import requests

from src import main
from src.generate_data import write_csv

TOKEN, KEY = "FAKE-TG-SECRET", "FAKE-LLM-SECRET"


@pytest.fixture
def project(tmp_path, monkeypatch):
    """main() во временной папке: настоящие .env и output/ не трогаются."""
    write_csv(tmp_path / "data" / "sales.csv", days=3)
    shutil.copytree(main.ROOT / "prompts", tmp_path / "prompts")
    monkeypatch.setattr(main, "ROOT", tmp_path)
    for name, value in {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHAT_ID": "1",
                        "LLM_API_KEY": KEY, "LLM_MODEL": "m"}.items():
        monkeypatch.setenv(name, value)
    return tmp_path


def run(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["main", *args])
    try:
        main.main()
    except SystemExit as exit_:
        return exit_.code
    return 0


def response(status, content=None):
    r = requests.Response()
    r.status_code = status
    r.url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    r._content = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
    return r


def everything(capsys, project):
    captured = capsys.readouterr()
    files = "".join(p.read_text(encoding="utf-8") for p in (project / "output").glob("*"))
    return captured.out + captured.err + files


def saved(project):
    return json.loads(next((project / "output").glob("*.json")).read_text(encoding="utf-8"))


@pytest.mark.parametrize("failure", [400, requests.ConnectionError, UnicodeError])
def test_telegram_failure_hides_token_and_exits_nonzero(project, monkeypatch, capsys, failure):
    def post(url, **kwargs):
        if failure == 400:
            return response(400)
        raise failure(f"failed: {url}")

    monkeypatch.setattr(requests, "post", post)
    assert run(monkeypatch, "--no-llm") == 1
    assert TOKEN not in everything(capsys, project)


@pytest.mark.parametrize("failure", [401, requests.exceptions.InvalidHeader, "bad answer"])
def test_llm_failure_falls_back_with_reason_and_hides_key(project, monkeypatch, capsys, failure):
    def post(url, headers=None, **kwargs):
        if failure == 401:
            return response(401)
        if failure == "bad answer":
            return response(200, "выдуманная строка 999")
        raise failure(f"bad header {headers}")

    monkeypatch.setattr(requests, "post", post)
    assert run(monkeypatch, "--dry-run") == 0
    result = saved(project)
    assert result["llm"] is False and result["llm_reason"]
    assert "MUG-02" in result["summary"]
    assert KEY not in everything(capsys, project)
    assert run(monkeypatch, "--check-llm") == 1
    assert KEY not in capsys.readouterr().out


def test_without_key_everything_works(project, monkeypatch, capsys):
    monkeypatch.delenv("LLM_API_KEY")
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("сеть не нужна"))
    assert run(monkeypatch, "--dry-run") == 0
    assert saved(project)["llm"] is False
    assert "MUG-02" in capsys.readouterr().out
