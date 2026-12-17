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

Hardening around the sandbox (it runs as `nobody`, the server as root; on Linux the start refuses
a server that isn't root, because the sandbox would then run as the server's own user):
* one run at a time, and every process left by `nobody` is killed after each run (repeated until a
  pass finds none), so nothing a run starts can watch the next user's run;
* the file store is made at start, before any code runs: a fresh 0700 directory of the server's
  user (or KB_MCP_PY_FILES_DIR, refused unless it is exactly that), so the sandbox can't reach it;
* files are read with O_NOFOLLOW from a directory opened with O_NOFOLLOW, must be regular files
  with one link, and are size-capped: a symlink or hard link to a server file, or a FIFO, is skipped;
  the store is served the same way, so nothing in it can point elsewhere.
"""
from __future__ import annotations

import os
import re
import secrets
import signal
import stat
import sys
import tempfile
import threading
import time
from pathlib import Path

from .. import exec_tools

HELPERS_DIR = str(Path(__file__).resolve().parent / "pyhelpers")
FILES_DIR: Path | None = None       # set by init_store() at start
FILES_PREFIX = os.environ.get("KB_MCP_PY_FILES_PREFIX", "/staff/out/")   # as the chatbot serves them
_KEEP_S = 24 * 3600
_STORE_MAX_BYTES = 500 * 1024**2
_FILE_MAX_BYTES = 20 * 1024**2
_MAX_FILES = 10
_EXT = {"png": "image/png", "svg": "image/svg+xml", "jpg": "image/jpeg", "jpeg": "image/jpeg",
        "csv": "text/csv", "json": "application/json", "geojson": "application/geo+json",
        "txt": "text/plain", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
NAME_RE = re.compile(r"[0-9a-f]{32}\.(" + "|".join(_EXT) + r")")   # used with fullmatch
_SANDBOX_UID = 65534
_SCAN = _MAX_FILES * 3
_dirty = False      # set when sandbox processes survived the clean-up: no further run until clean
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
    if sys.platform.startswith("linux") and os.geteuid() != 0 \
            and os.environ.get("KB_MCP_PY_ALLOW_NONROOT", "") != "1":
        raise SystemExit("KB_MCP_PY_STAFF=1 must run as root on Linux, so the sandbox runs as another user")
    init_store()


def init_store() -> Path:
    """Make (or check) the file store before any code runs: a 0700 directory of this process's user."""
    global FILES_DIR
    want = os.environ.get("KB_MCP_PY_FILES_DIR", "").strip()
    if want:
        try:
            st = os.lstat(want)
        except FileNotFoundError:
            os.mkdir(want, 0o700)
            st = os.lstat(want)
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid() or stat.S_IMODE(st.st_mode) != 0o700:
            raise SystemExit(f"KB_MCP_PY_FILES_DIR={want} must be a real directory of this user, mode 0700")
        FILES_DIR = Path(want)
    else:
        FILES_DIR = Path(tempfile.mkdtemp(prefix="staff-files-"))   # 0700, unpredictable name
    return FILES_DIR


def _kill_sandbox_leftovers() -> None:
    global _dirty
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        return   # no privilege drop happened, so there is no separate sandbox user to clean up after
    me = os.getpid()
    for _ in range(20):        # again until a pass finds none: a process may fork while we look
        found = 0
        for pid in os.listdir("/proc") if os.path.isdir("/proc") else []:
            if not pid.isdigit() or int(pid) == me:
                continue
            try:
                with open(f"/proc/{pid}/status") as f:
                    uid = next((line.split()[1] for line in f if line.startswith("Uid:")), None)
                if uid == str(_SANDBOX_UID):
                    os.kill(int(pid), signal.SIGKILL)
                    found += 1
            except (OSError, StopIteration, ValueError):
                pass
        if not found:
            _dirty = False
            return
        time.sleep(0.05)
    _dirty = True
    print("[staff pybox] sandbox processes survived 20 kill passes; runs refused until they are gone",
          file=sys.stderr, flush=True)


def _prune() -> None:
    if FILES_DIR is None:
        return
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
    if FILES_DIR is None:
        raise RuntimeError("the file store was not set up")
    try:
        dfd = os.open(os.path.join(workdir, "out"), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return ""
    kept, skipped = [], []
    try:
        names = sorted(os.listdir(dfd))
        skipped.extend(names[_SCAN:])
        for name in names[:_SCAN]:
            ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
            if ext not in _EXT or len(kept) >= _MAX_FILES:
                skipped.append(name)
                continue
            data = _read_regular(dfd, name)
            if data is None:
                skipped.append(name)
                continue
            stored = f"{secrets.token_hex(16)}.{ext}"
            fd = os.open(FILES_DIR / stored, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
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
        lines.append(f"Not kept ({len(skipped)}: type not allowed, too large, more than {_MAX_FILES}, or not a "
                     "plain file): " + ", ".join(skipped[:10]) + (" …" if len(skipped) > 10 else ""))
    return "\n".join(lines)


def run(code: str, timeout_s: int = 60) -> str:
    env = {"OCHA_DATA_URL": os.environ["KB_MCP_PY_DATA_URL"].rstrip("/"),
           "OCHA_DATA_TOKEN": os.environ["KB_MCP_PY_DATA_TOKEN"]}
    preamble = (f"import sys, os; sys.path.insert(0, {HELPERS_DIR!r}); "
                "os.makedirs('out', exist_ok=True); os.environ['MPLCONFIGDIR'] = os.getcwd()")
    with _run_lock:
        if _dirty:
            _kill_sandbox_leftovers()
            if _dirty:
                return "The Python sandbox is busy cleaning up after an earlier run; try again in a minute."
        try:
            return exec_tools.run_python(code, timeout_s=timeout_s, extra_env=env, preamble=preamble,
                                         max_timeout_s=120, collect=_collect)
        finally:
            _kill_sandbox_leftovers()
            _prune()


def file_response(name: str):
    """(bytes, media type) for a stored file, or None. Read like the sandbox's files: no links."""
    if FILES_DIR is None or not NAME_RE.fullmatch(name or ""):
        return None
    try:
        dfd = os.open(FILES_DIR, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        data = _read_regular(dfd, name)
    finally:
        os.close(dfd)
    return None if data is None else (data, _EXT[name.rsplit(".", 1)[1]])
