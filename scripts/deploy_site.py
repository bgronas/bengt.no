#!/usr/bin/env python3
"""Upload the built site to the web host over FTPS. Used by the Publish workflow.

  deploy_site.py --site public --commit <sha>   upload what changed, remove what this tool uploaded earlier
  deploy_site.py --site public --dry-run        connect, show the plan, change nothing
  deploy_site.py --check                        connect, log in, enter the remote folder; change nothing

Connection settings come from the environment, never from the repository:
DEPLOY_HOST, DEPLOY_USER, DEPLOY_PASSWORD, DEPLOY_REMOTE_DIR, optional DEPLOY_PORT.

What it guarantees:
- Only changed files are sent. A state file on the server records what this tool uploaded.
- It deletes only files listed in that state file. Files it did not upload are never touched.
- Each file is written under a temporary name and renamed, so no half-written file is served.
- Assets go first and HTML last, so a page never refers to an asset that is not there yet.
- The state file is written last. An interrupted run leaves the old state; the next run repairs.
- The connection is encrypted (explicit TLS) unless the policy explicitly allows plain FTP.
"""

from __future__ import annotations

import argparse
import contextlib
import ftplib
import io
import json
import os
import ssl
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from lib.common import LoadedPolicy, Report, UserError, load_policy, now_local, rfc3339, run_cli, sha256_file

STATE_VERSION = 1
TMP_SUFFIX = ".deploy-tmp"
LAST_FILES = ("publication-manifest.json",)
HTML_SUFFIXES = (".html", ".xml", ".json")
# Worth another attempt on a fresh connection. A permanent refusal (ftplib.error_perm) is not.
TRANSIENT = (ftplib.error_temp, ftplib.error_reply, EOFError, OSError)


class DeployError(Exception):
    """The upload did not complete. The remote state file was not advanced."""


class Remote(Protocol):
    def read(self, path: str) -> bytes | None: ...

    def write(self, path: str, data: bytes) -> None: ...

    def delete(self, path: str) -> bool: ...

    def remove_empty_dir(self, path: str) -> bool: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class Settings:
    host: str
    user: str
    password: str = field(repr=False)
    remote_dir: str
    port: int

    @staticmethod
    def from_env(env: dict[str, str] | None = None) -> Settings:
        env = dict(os.environ) if env is None else env
        missing = [
            k for k in ("DEPLOY_HOST", "DEPLOY_USER", "DEPLOY_PASSWORD", "DEPLOY_REMOTE_DIR") if not env.get(k, "")
        ]
        if missing:
            raise UserError(
                "missing deployment settings: "
                + ", ".join(missing)
                + ". In GitHub: Settings > Secrets and variables > Actions. Locally: a .env file (see .env.example)"
            )
        port = env.get("DEPLOY_PORT", "").strip() or "21"
        if not port.isdigit() or not 0 < int(port) < 65536:
            raise UserError("DEPLOY_PORT must be a port number")
        # A .env file saved with Windows line endings leaves a carriage return on each value.
        host, user, folder = (env[k].strip() for k in ("DEPLOY_HOST", "DEPLOY_USER", "DEPLOY_REMOTE_DIR"))
        password = env["DEPLOY_PASSWORD"].rstrip("\r\n")
        for key, value in (("DEPLOY_HOST", host), ("DEPLOY_USER", user), ("DEPLOY_REMOTE_DIR", folder)):
            if not value or any(ord(c) < 32 for c in value):
                raise UserError(f"{key} is empty or contains a control character")
        return Settings(host, user, password, folder, int(port))


# ---------- FTP transport ----------


class _SessionReusingFTPS(ftplib.FTP_TLS):
    """FTP_TLS whose data connections reuse the control connection's TLS session.

    Several FTP servers refuse a protected data connection that starts a new TLS session.
    """

    def ntransfercmd(self, cmd: str, rest: int | str | None = None) -> tuple[Any, int | None]:
        conn, size = ftplib.FTP.ntransfercmd(self, cmd, rest)  # noqa: S321 - wrapped in TLS below
        if self._prot_p:  # type: ignore[attr-defined]
            session = self.sock.session if isinstance(self.sock, ssl.SSLSocket) else None
            conn = self.context.wrap_socket(conn, server_hostname=self.host, session=session)
        return conn, size


class FtpRemote:
    """Remote folder reached over FTPS (or plain FTP when the policy allows it)."""

    def __init__(
        self,
        settings: Settings,
        *,
        require_tls: bool,
        timeout: float,
        retries: int,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings
        self.require_tls = require_tls
        self.timeout = timeout
        self.retries = retries
        self._sleep = sleep
        self._ftp: ftplib.FTP | None = None
        self._dirs: set[str] = set()
        self.encrypted = False

    def _connect(self) -> ftplib.FTP:
        s = self.settings
        try:
            if self.require_tls:
                ftps = _SessionReusingFTPS(context=ssl.create_default_context(), timeout=self.timeout)
                ftps.connect(s.host, s.port)
                ftps.auth()
                ftps.login(s.user, s.password)
                ftps.prot_p()
                ftp: ftplib.FTP = ftps
                self.encrypted = True
            else:
                # Reached only when the policy sets deploy.require_tls: false.
                ftp = ftplib.FTP(timeout=self.timeout)  # noqa: S321
                ftp.connect(s.host, s.port)
                ftp.login(s.user, s.password)
        except ssl.SSLCertVerificationError as exc:
            raise UserError(
                f"the TLS certificate of {s.host} could not be verified ({exc.verify_message}). Use the server's own "
                "host name as DEPLOY_HOST (the host shown with the FTP details in the hosting control panel), "
                "not an alias such as ftp.<your domain>"
            ) from exc
        except ftplib.error_perm as exc:
            text = str(exc)
            if text.startswith("530"):
                raise UserError("the server rejected the user name or password (530)") from exc
            if self.require_tls:
                raise UserError(
                    f"{s.host} did not accept an encrypted FTP session ({text[:80]}). The policy requires TLS; "
                    "see docs/hosting.md, 'When the host has no FTPS'"
                ) from exc
            raise UserError(f"login failed: {text[:120]}") from exc
        ftp.set_pasv(True)
        ftp.voidcmd("TYPE I")
        try:
            ftp.cwd(s.remote_dir)
        except ftplib.error_perm as exc:
            raise UserError(
                f"the remote folder {s.remote_dir!r} does not exist or is not accessible. DEPLOY_REMOTE_DIR must be "
                "the folder the web server serves for the domain, as seen by this FTP account"
            ) from exc
        self._dirs = set()
        return ftp

    def _session(self) -> ftplib.FTP:
        if self._ftp is None:
            self._ftp = self._connect()
        return self._ftp

    def _retry(self, action: Callable[[ftplib.FTP], Any], what: str) -> Any:
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                return action(self._session())
            except TRANSIENT as exc:
                last = exc
                self._drop()
                if attempt < self.retries:
                    self._sleep(min(2.0 * (2**attempt), 20.0))
        raise DeployError(f"{what} failed after {self.retries + 1} attempts: {type(last).__name__}: {last}")

    def _drop(self) -> None:
        if self._ftp is not None:
            with contextlib.suppress(OSError):
                self._ftp.close()
        self._ftp = None

    def connect(self) -> None:
        self._retry(lambda ftp: ftp.voidcmd("NOOP"), "connecting")

    def read(self, path: str) -> bytes | None:
        def action(ftp: ftplib.FTP) -> bytes | None:
            buf = io.BytesIO()
            try:
                ftp.retrbinary(f"RETR {path}", buf.write)
            except ftplib.error_perm:
                return None
            return buf.getvalue()

        result: bytes | None = self._retry(action, f"reading {path}")
        return result

    def _ensure_dir(self, ftp: ftplib.FTP, directory: str) -> None:
        current = ""
        for part in PurePosixPath(directory).parts:
            current = f"{current}/{part}" if current else part
            if current in self._dirs:
                continue
            # An existing folder answers with an error; a real problem surfaces at STOR.
            with contextlib.suppress(ftplib.error_perm):
                ftp.mkd(current)
            self._dirs.add(current)

    def write(self, path: str, data: bytes) -> None:
        directory = PurePosixPath(path).parent.as_posix()
        tmp = f"{path}{TMP_SUFFIX}"

        def action(ftp: ftplib.FTP) -> None:
            if directory != ".":
                self._ensure_dir(ftp, directory)
            with ftp.transfercmd(f"STOR {tmp}") as conn:
                conn.sendall(data)
                if isinstance(conn, ssl.SSLSocket):
                    # Some servers close the data connection without a TLS shutdown.
                    with contextlib.suppress(OSError):
                        conn.unwrap()
            ftp.voidresp()
            ftp.rename(tmp, path)

        try:
            self._retry(action, f"uploading {path}")
        except ftplib.error_perm as exc:
            raise DeployError(f"the server refused {path}: {str(exc)[:120]}") from exc

    def delete(self, path: str) -> bool:
        def action(ftp: ftplib.FTP) -> bool:
            try:
                ftp.delete(path)
            except ftplib.error_perm:
                return False
            return True

        return bool(self._retry(action, f"deleting {path}"))

    def remove_empty_dir(self, path: str) -> bool:
        def action(ftp: ftplib.FTP) -> bool:
            try:
                ftp.rmd(path)
            except ftplib.error_perm:
                return False  # not empty, or not ours to remove
            return True

        return bool(self._retry(action, f"removing folder {path}"))

    def close(self) -> None:
        if self._ftp is not None:
            try:
                self._ftp.quit()
            except (OSError, EOFError, ftplib.Error):
                self._drop()
        self._ftp = None


# ---------- planning ----------


@dataclass
class Plan:
    upload: list[str]
    delete: list[str]
    unchanged: int
    files: dict[str, dict[str, Any]]
    first_deploy: bool


def _is_protected(path: str, protected: tuple[str, ...]) -> bool:
    return PurePosixPath(path).parts[0] in protected


def local_files(site: Path, policy: LoadedPolicy) -> dict[str, dict[str, Any]]:
    cfg = policy.p.deploy
    if not site.is_dir():
        raise UserError(f"{site} is not a folder. Build the site first")
    files: dict[str, dict[str, Any]] = {}
    for p in sorted(site.rglob("*")):
        if p.is_symlink():
            raise UserError(f"{p} is a symbolic link; the site folder must contain regular files only")
        if not p.is_file():
            continue
        rel = p.relative_to(site).as_posix()
        if any(ord(c) < 32 or c == "\x7f" for c in rel):
            raise UserError(f"file name with a control character in the build: {rel!r}")
        if rel.endswith(TMP_SUFFIX) or rel == cfg.state_file:
            raise UserError(f"{rel} in the build collides with a name this tool reserves")
        if _is_protected(rel, cfg.protected_paths):
            raise UserError(
                f"{rel} is inside a protected path ({', '.join(cfg.protected_paths)}) and is never uploaded"
            )
        files[rel] = {"sha256": sha256_file(p), "bytes": p.stat().st_size}
    if not files or "index.html" not in files:
        raise UserError(f"{site} holds no index.html; refusing to deploy an empty or partial build")
    if len(files) > cfg.max_files:
        raise UserError(f"the build has {len(files)} files; the policy allows {cfg.max_files}")
    return files


def parse_state(raw: bytes | None) -> dict[str, dict[str, Any]] | None:
    if raw is None:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
        files = data["files"]
        if data.get("version") != STATE_VERSION or not isinstance(files, dict):
            raise ValueError("unknown layout")
        for name, entry in files.items():
            if not isinstance(name, str) or not isinstance(entry.get("sha256"), str):
                raise ValueError("malformed entry")
            parts = PurePosixPath(name).parts
            if name.startswith("/") or ".." in parts or any(ord(c) < 32 for c in name):
                raise ValueError("unsafe path")
    except (ValueError, KeyError, AttributeError, UnicodeDecodeError) as exc:
        raise DeployError(
            f"the state file on the server is unreadable ({exc}). Nothing was changed. "
            "See docs/operations.md, 'Failed deployment'"
        ) from exc
    return dict(files)


def _order(path: str) -> tuple[int, str]:
    if path in LAST_FILES:
        return (3, path)
    if path == "index.html":
        return (2, path)
    return (1 if path.endswith(HTML_SUFFIXES) else 0, path)


def make_plan(files: dict[str, dict[str, Any]], old: dict[str, dict[str, Any]] | None, policy: LoadedPolicy) -> Plan:
    previous = old or {}
    upload = [p for p, meta in files.items() if previous.get(p, {}).get("sha256") != meta["sha256"]]
    delete = [p for p in previous if p not in files and not _is_protected(p, policy.p.deploy.protected_paths)]
    return Plan(
        upload=sorted(upload, key=_order),
        delete=sorted(delete),
        unchanged=len(files) - len(upload),
        files=files,
        first_deploy=old is None,
    )


def apply_plan(remote: Remote, site: Path, plan: Plan, policy: LoadedPolicy, commit: str, report: Report) -> None:
    for path in plan.upload:
        remote.write(path, (site / path).read_bytes())
        report.add(path, "uploaded", bytes=plan.files[path]["bytes"])
    removed_dirs: set[str] = set()
    for path in plan.delete:
        report.add(path, "deleted" if remote.delete(path) else "already-gone")
        removed_dirs.update(p.as_posix() for p in PurePosixPath(path).parents if p.as_posix() != ".")
    still_used = {p.as_posix() for f in plan.files for p in PurePosixPath(f).parents}
    for directory in sorted(removed_dirs - still_used, key=lambda d: -d.count("/")):
        if not _is_protected(directory, policy.p.deploy.protected_paths):
            remote.remove_empty_dir(directory)
    state = {
        "version": STATE_VERSION,
        "content_commit": commit,
        "deployed_at": rfc3339(now_local(policy.tz())),
        "files": {k: plan.files[k] for k in sorted(plan.files)},
    }
    remote.write(policy.p.deploy.state_file, (json.dumps(state, indent=1, sort_keys=True) + "\n").encode("utf-8"))


def deploy(policy: LoadedPolicy, site: Path, remote: Remote, *, commit: str, dry_run: bool, report: Report) -> Plan:
    files = local_files(site, policy)
    plan = make_plan(files, parse_state(remote.read(policy.p.deploy.state_file)), policy)
    report.totals = {
        "content_commit": commit,
        "first_deploy": plan.first_deploy,
        "to_upload": len(plan.upload),
        "to_delete": len(plan.delete),
        "unchanged": plan.unchanged,
        "upload_bytes": sum(files[p]["bytes"] for p in plan.upload),
        "dry_run": dry_run,
    }
    if dry_run:
        for path in plan.upload:
            report.add(path, "would-upload", bytes=files[path]["bytes"])
        for path in plan.delete:
            report.add(path, "would-delete")
        return plan
    if plan.upload or plan.delete or plan.first_deploy:
        apply_plan(remote, site, plan, policy, commit, report)
    return plan


def write_summary(path: str, policy: LoadedPolicy, report: Report, host: str, encrypted: bool) -> None:
    t = report.totals
    lines = [
        "### Deployment to the web host",
        "",
        f"- Host: `{host}` ({'encrypted, TLS' if encrypted else 'NOT encrypted'})",
        f"- Content commit: `{t.get('content_commit') or 'not given'}`",
        f"- Uploaded: {report.count('uploaded')} file(s), {t.get('upload_bytes', 0)} bytes",
        f"- Deleted: {report.count('deleted')} file(s) that an earlier deployment had uploaded",
        f"- Unchanged: {t.get('unchanged', 0)} file(s)",
        f"- Site: {policy.p.site_origin}/",
        "",
    ]
    with open(path, "a", encoding="utf-8") as fh:  # noqa: PTH123
        fh.write("\n".join(lines))


def main(argv: list[str] | None = None, *, remote: Remote | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Exit codes: 0 success; 2 usage, policy or settings error; 5 the deployment did not complete.",
    )
    parser.add_argument("--site", metavar="DIR", help="Hugo's output folder, for example public")
    parser.add_argument("--commit", default="", help="content commit this build was made from (recorded in the state)")
    parser.add_argument("--dry-run", action="store_true", help="connect and show the plan; change nothing")
    parser.add_argument("--check", action="store_true", help="connect, log in, enter the remote folder; change nothing")
    parser.add_argument("--summary", metavar="FILE", help="append a Markdown summary to FILE")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    policy = load_policy()
    cfg = policy.p.deploy
    if not cfg.enabled:
        raise UserError("deployment is disabled in data/automation-policy.yaml (deploy.enabled)")
    if not args.check and not args.site:
        parser.error("--site is required unless --check is given")

    report = Report("deploy")
    host = "(injected)"
    ftp_remote: FtpRemote | None = None
    if remote is None:
        settings = Settings.from_env()
        host = settings.host
        ftp_remote = FtpRemote(
            settings, require_tls=cfg.require_tls, timeout=cfg.timeout_seconds, retries=cfg.max_retries
        )
        remote = ftp_remote
    try:
        if ftp_remote is not None:
            ftp_remote.connect()
        if args.check:
            state = parse_state(remote.read(cfg.state_file))
            encrypted = ftp_remote.encrypted if ftp_remote else False
            print(
                f"deploy check: connected to {host}, {'encrypted (TLS)' if encrypted else 'NOT encrypted'}; "
                f"remote folder entered; "
                + (
                    f"{len(state)} file(s) recorded from an earlier deployment"
                    if state is not None
                    else "no earlier deployment recorded"
                )
            )
            return 0
        site = Path(args.site) if Path(args.site).is_absolute() else policy.root / args.site
        deploy(policy, site, remote, commit=args.commit, dry_run=args.dry_run, report=report)
    except DeployError as exc:
        report.emit(policy.root, json_out=args.json)
        print(f"error: {exc}", file=sys.stderr)
        return 5
    finally:
        remote.close()
    report.emit(policy.root, json_out=args.json)
    if args.summary and not args.dry_run:
        write_summary(args.summary, policy, report, host, ftp_remote.encrypted if ftp_remote else False)
    return 0


if __name__ == "__main__":
    sys.exit(run_cli(main))
