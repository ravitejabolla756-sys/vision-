from __future__ import annotations

import json

from _pytest.monkeypatch import MonkeyPatch
from pytest import CaptureFixture

from visionguard_edge import __version__
from visionguard_edge.cli import main


def test_version_command(capsys: CaptureFixture[str], monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["visionguard-edge", "version"])

    exit_code = main()

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.strip() == __version__


def test_health_command(capsys: CaptureFixture[str], monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["visionguard-edge", "health"])

    exit_code = main()

    payload = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert payload["status"] == "ok"
    assert payload["service"] == "visionguard-edge"
