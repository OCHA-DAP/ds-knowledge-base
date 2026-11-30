"""The staff Python box: run_python for the staff chatbot, on a box that holds nothing of ours.

Enabled by KB_MCP_PY_STAFF=1 (with KB_MCP_ENABLE_PYTHON=1 and KB_MCP_AUTH=token). The model's code
runs in exec_tools' sandbox with two additions:

* `from ocha_data import query` — reads catalogued tables through the staff data API
  (KB_MCP_PY_DATA_URL + KB_MCP_PY_DATA_TOKEN, passed into the sandbox). Every limit is enforced by
  the data service, never here, because the code running here can read anything this box holds;
* files the code saves in `out/` (charts, tables) are kept 24 h under a random name and served at
  GET /files/<name> (same bearer as the MCP endpoint); the chatbot fetches them from there and
  shows them to the user behind its own login.

So this box must hold no credentials but those two tokens and its own MCP bearer: the start refuses
when DB, blob or usage credentials are in the environment. Assume all three tokens are known to
every chatbot user; each one reaches only what the chatbot already offers.

Hardening around the sandbox (it runs as `nobody`, the server as root):
* one run at a time, and every process left by `nobody` is killed after each run, so nothing a run
  starts can watch the next user's run;
* files are read with O_NOFOLLOW from a directory opened with O_NOFOLLOW, must be regular files
  with one link, and are size-capped: a symlink or hard link to a server file, or a FIFO, is skipped.
"""
from __future__ import annotations

import os
import re
import secrets
import signal
import stat
import threading
import time
from pathlib import Path

from .. import exec_tools

HELPERS_DIR = str(Path(__file__).resolve().parent / "pyhelpers")
FILES_DIR = Path(os.environ.get("KB_MCP_PY_FILES_DIR", "/tmp/staff-files"))
FILES_PREFIX = os.environ.get("KB_MCP_PY_FILES_PREFIX", "/staff/out/")   # as the chatbot serves them
_KEEP_S = 24 * 3600
_STORE_MAX_BYTES = 500 * 1024**2
_FILE_MAX_BYTES = 20 * 1024**2
_MAX_FILES = 10
_EXT = {"png": "image/png", "svg": "image/svg+xml", "jpg": "image/jpeg", "jpeg": "image/jpeg",
        "csv": "text/csv", "json": "application/json", "geojson": "application/geo+json",
        "txt": "text/plain", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
NAME_RE = re.compile(r"^[0-9a-f]{32}\.(" + "|".join(_EXT) + r")$")
_SANDBOX_UID = 65534
_run_lock = threading.Lock()

DOC = """Run Python for data analysis and charts; returns what it prints, and links to the files it saves.

`from ocha_data import query` reads the team's endorsed tables: `df = query(sql, stage="prod")`
returns a pandas DataFrame (one SELECT, every table as schema.table, the same catalogue as the
data tools; up to 250,000 rows). pandas, numpy, scipy, matplotlib, pyarrow and openpyxl are
installed. Save charts and tables in `out/` (e.g. `plt.savefig("out/rainfall.png", dpi=150)`,
`df.to_csv("out/table.csv")`): each saved file comes back as a link to show the user. Each call
starts fresh (no variables or files persist), with a time limit; print() what you need to see."""


def check_environment() -> None:
    """Refuse to start when this box holds anything it must not."""
    bad = sorted(k for k in os.environ if k.startswith(("DSCI_AZ_", "AZURE_", "KB_USAGE_DB")))
    if os.environ.get("KB_MCP_ENABLE_INFRA", "").strip().lower() in ("1", "true", "yes"):
        bad.append("KB_MCP_ENABLE_INFRA")
    if bad:
        raise SystemExit("KB_MCP_PY_STAFF=1 refuses to start with credentials in the environment: " + ", ".join(bad))
    for k in ("KB_MCP_PY_DATA_URL", "KB_MCP_PY_DATA_TOKEN"):
        if not os.environ.get(k, "").strip():
            raise SystemExit(f"KB_MCP_PY_STAFF=1 needs {k}")
    if not os.environ["KB_MCP_PY_DATA_URL"].startswith(("https://", "http://127.0.0.1", "http://localhost")):
        raise SystemExit("KB_MCP_PY_DATA_URL must be https")


def _kill_sandbox_leftovers() -> None:
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        return   # no privilege drop happened, so there is no separate sandbox user to clean up after
    me = os.getpid()
    for pid in os.listdir("/proc") if os.path.isdir("/proc") else []:
        if not pid.isdigit() or int(pid) == me:
            continue
        try:
            with open(f"/proc/{pid}/status") as f:
                uid = next((line.split()[1] for line in f if line.startswith("Uid:")), None)
            if uid == str(_SANDBOX_UID):
                os.kill(int(pid), signal.SIGKILL)
        except (OSError, StopIteration, ValueError):
            pass


def _prune() -> None:
    try:
        files = sorted((p.stat().st_mtime, p.stat().st_size, p) for p in FILES_DIR.iterdir() if p.is_file())
    except OSError:
        return
    now, total = time.time(), sum(s for _, s, _ in files)
    for mtime, size, p in files:            # oldest first
        if now - mtime > _KEEP_S or total > _STORE_MAX_BYTES:
            try:
                p.unlink()
                total -= size
            except OSError:
                pass


def _read_regular(dir_fd: int, name: str) -> bytes | None:
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > _FILE_MAX_BYTES:
            return None
        chunks, left = [], _FILE_MAX_BYTES + 1
        while left > 0:
            b = os.read(fd, min(1 << 20, left))
            if not b:
                break
            chunks.append(b)
            left -= len(b)
        data = b"".join(chunks)
        return data if len(data) <= _FILE_MAX_BYTES else None
    finally:
        os.close(fd)


def _collect(workdir: str) -> str:
    try:
        dfd = os.open(os.path.join(workdir, "out"), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return ""
    kept, skipped = [], []
    try:
        FILES_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name in sorted(os.listdir(dfd))[: _MAX_FILES * 3]:
            ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
            if ext not in _EXT or len(kept) >= _MAX_FILES:
                skipped.append(name)
                continue
            data = _read_regular(dfd, name)
            if data is None:
                skipped.append(name)
                continue
            stored = f"{secrets.token_hex(16)}.{ext}"
            (FILES_DIR / stored).write_bytes(data)
            kept.append((name, stored))
    finally:
        os.close(dfd)
    lines = []
    if kept:
        lines.append("Files saved (show them to the user with these links; kept 24 hours):")
        for name, stored in kept:
            url = FILES_PREFIX + stored
            lines.append(f"- {name}: ![{name}]({url})" if stored.endswith((".png", ".svg", ".jpg", ".jpeg"))
                         else f"- {name}: [{name}]({url})")
    if skipped:
        lines.append(f"Not kept (type not allowed, too large, more than {_MAX_FILES}, or not a plain file): "
                     + ", ".join(skipped[:10]))
    return "\n".join(lines)


def run(code: str, timeout_s: int = 60) -> str:
    env = {"OCHA_DATA_URL": os.environ["KB_MCP_PY_DATA_URL"].rstrip("/"),
           "OCHA_DATA_TOKEN": os.environ["KB_MCP_PY_DATA_TOKEN"]}
    preamble = (f"import sys, os; sys.path.insert(0, {HELPERS_DIR!r}); "
                "os.makedirs('out', exist_ok=True); os.environ['MPLCONFIGDIR'] = os.getcwd()")
    with _run_lock:
        try:
            return exec_tools.run_python(code, timeout_s=timeout_s, extra_env=env, preamble=preamble,
                                         max_timeout_s=120, collect=_collect)
        finally:
            _kill_sandbox_leftovers()
            _prune()


def file_response(name: str):
    """(bytes, media type) for a stored file, or None."""
    if not NAME_RE.match(name or ""):
        return None
    p = FILES_DIR / name
    try:
        data = p.read_bytes()
    except OSError:
        return None
    return data, _EXT[name.rsplit(".", 1)[1]]
