"""Tests of the staff Python box: the start guard, file collection, and the sandbox run.

    python -m pytest mcp_server/staff/test_pybox.py -q
"""
import os
import tempfile

import pytest

from mcp_server.staff import pybox


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("KB_MCP_PY_FILES_DIR", str(tmp_path / "store"))
    monkeypatch.setenv("KB_MCP_PY_DATA_URL", "https://example.invalid/staff/api")
    monkeypatch.setenv("KB_MCP_PY_DATA_TOKEN", "x" * 40)
    for k in list(os.environ):
        if k.startswith(("DSCI_AZ_", "AZURE_", "KB_USAGE_DB")):
            monkeypatch.delenv(k)
    pybox.init_store()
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


def test_store_is_made_private_and_checked(tmp_path, monkeypatch):
    import stat as st
    assert st.S_IMODE(os.lstat(pybox.FILES_DIR).st_mode) == 0o700
    target = tmp_path / "elsewhere"
    target.mkdir(mode=0o700)
    link = tmp_path / "linked-store"
    os.symlink(target, link)
    monkeypatch.setenv("KB_MCP_PY_FILES_DIR", str(link))
    with pytest.raises(SystemExit):
        pybox.init_store()
    loose = tmp_path / "loose"
    loose.mkdir(mode=0o777)
    os.chmod(loose, 0o777)
    monkeypatch.setenv("KB_MCP_PY_FILES_DIR", str(loose))
    with pytest.raises(SystemExit):
        pybox.init_store()
    monkeypatch.delenv("KB_MCP_PY_FILES_DIR")
    fresh = pybox.init_store()                       # default: a fresh private temp directory
    assert st.S_IMODE(os.lstat(fresh).st_mode) == 0o700 and fresh.name.startswith("staff-files-")


def test_file_response_does_not_follow_links_in_the_store(store, tmp_path):
    secret = tmp_path / "server-env.txt"
    secret.write_text("TOKEN=abc")
    name = "0123456789abcdef0123456789abcdef.txt"
    os.symlink(secret, store / name)
    assert pybox.file_response(name) is None
    assert pybox.file_response("0123456789abcdef0123456789abcdef.png\n") is None


def test_collect_reports_every_file_not_kept(store):
    w = _workdir()
    for i in range(45):
        with open(os.path.join(w, "out", f"f{i:02d}.csv"), "w") as f:
            f.write("a\n1\n")
    text = pybox._collect(w)
    assert len(list(store.iterdir())) == 10 and "Not kept (35:" in text, text


def test_files_saved_before_a_timeout_come_back(store):
    out = pybox.run("open('out/partial.csv', 'w').write('a\\n1\\n')\nimport time\nwhile True: pass\n", timeout_s=2)
    assert "Timed out" in out and "[partial.csv](/staff/out/" in out, out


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


def test_python_box_serves_run_python_only(tmp_path):
    import json
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), "KB_ROOT": str(root),
           "KB_MCP_ENABLE_PYTHON": "1", "KB_MCP_AUTH": "token", "KB_MCP_STATIC_TOKEN": "t" * 40,
           "KB_MCP_PY_STAFF": "1", "KB_MCP_PY_DATA_URL": "https://example.invalid/staff/api",
           "KB_MCP_PY_DATA_TOKEN": "d" * 40, "KB_MCP_PY_FILES_DIR": str(tmp_path / "store"),
           "KB_SELF_REFRESH": "0", "KB_MCP_PY_ALLOW_NONROOT": "1"}
    code = ("import asyncio, json; from mcp_server import server; "
            "print(json.dumps(sorted(t.name for t in asyncio.run(server.mcp.list_tools()))))")
    r = subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    assert json.loads(r.stdout.strip().splitlines()[-1]) == ["run_python"], r.stdout
    env["DSCI_AZ_DB_PROD_PW"] = "x"
    r = subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode != 0 and "refuses to start" in r.stderr, r.stderr[-500:]
