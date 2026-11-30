"""Tests of the staff Python box: the start guard, file collection, and the sandbox run.

    python -m pytest mcp_server/staff/test_pybox.py -q
"""
import os
import tempfile

import pytest

from mcp_server.staff import pybox


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(pybox, "FILES_DIR", tmp_path / "store")
    monkeypatch.setenv("KB_MCP_PY_DATA_URL", "https://example.invalid/staff/api")
    monkeypatch.setenv("KB_MCP_PY_DATA_TOKEN", "x" * 40)
    for k in list(os.environ):
        if k.startswith(("DSCI_AZ_", "AZURE_", "KB_USAGE_DB")):
            monkeypatch.delenv(k)
    yield tmp_path / "store"


def test_start_guard_refuses_credentials(monkeypatch):
    pybox.check_environment()
    monkeypatch.setenv("DSCI_AZ_DB_PROD_PW", "secret")
    with pytest.raises(SystemExit):
        pybox.check_environment()
    monkeypatch.delenv("DSCI_AZ_DB_PROD_PW")
    monkeypatch.setenv("KB_MCP_PY_DATA_URL", "http://plain.example/api")
    with pytest.raises(SystemExit):
        pybox.check_environment()


def _workdir():
    w = tempfile.mkdtemp()
    os.mkdir(os.path.join(w, "out"))
    return w


def test_collect_keeps_plain_files_and_skips_tricks(store, tmp_path):
    w = _workdir()
    out = os.path.join(w, "out")
    secret = tmp_path / "server-secret.txt"
    secret.write_text("TOKEN=abc")
    with open(os.path.join(out, "chart.png"), "wb") as f:
        f.write(b"\x89PNG fake")
    with open(os.path.join(out, "table.csv"), "w") as f:
        f.write("a,b\n1,2\n")
    os.symlink(secret, os.path.join(out, "leak.txt"))          # symlink to a server file
    os.link(secret, os.path.join(out, "hard.txt"))              # hard link to a server file
    os.mkfifo(os.path.join(out, "hang.csv"))                    # a FIFO must not hang the read
    with open(os.path.join(out, "page.html"), "w") as f:        # type not allowed
        f.write("<script>")
    text = pybox._collect(w)
    kept = sorted(p.name.split(".")[1] for p in store.iterdir())
    assert kept == ["csv", "png"], (kept, text)
    assert "TOKEN" not in "".join(p.read_text(errors="ignore") for p in store.iterdir())
    for name in ("leak.txt", "hard.txt", "hang.csv", "page.html"):
        assert name in text
    assert "![chart.png](/staff/out/" in text and "[table.csv](/staff/out/" in text


def test_collect_refuses_out_as_symlink(store, tmp_path):
    w = tempfile.mkdtemp()
    target = tmp_path / "elsewhere"
    target.mkdir()
    (target / "x.csv").write_text("secret")
    os.symlink(target, os.path.join(w, "out"))
    assert pybox._collect(w) == ""
    assert not store.exists() or not any(store.iterdir())


def test_file_response_only_serves_stored_names(store):
    w = _workdir()
    with open(os.path.join(w, "out", "c.svg"), "w") as f:
        f.write("<svg/>")
    pybox._collect(w)
    (stored,) = [p.name for p in store.iterdir()]
    assert pybox.file_response(stored) == (b"<svg/>", "image/svg+xml")
    for bad in ("../etc/passwd", stored.upper(), stored + "x", "a" * 32 + ".html", ""):
        assert pybox.file_response(bad) is None


def test_run_end_to_end_saves_a_chart(store):
    pytest.importorskip("matplotlib")
    out = pybox.run(
        "import matplotlib.pyplot as plt\n"
        "plt.plot([1, 2, 3], [2, 1, 3])\n"
        "plt.savefig('out/line.png')\n"
        "import os; print('env token present:', bool(os.environ.get('OCHA_DATA_TOKEN')))\n",
        timeout_s=60)
    assert "env token present: True" in out and "![line.png](/staff/out/" in out, out
    assert any(p.suffix == ".png" for p in store.iterdir())


def test_run_reports_errors_with_user_line_numbers(store):
    out = pybox.run("x = 1\nraise ValueError('boom')\n")
    assert "ValueError: boom" in out and 'line 3' in out, out   # preamble is line 1
