from __future__ import annotations

import datetime
import ipaddress
import json
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import deploy_site
import pytest
from lib.common import UserError, load_policy

STATE = ".deploy-state.json"


def build(site: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        target = site / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return site


SITE = {
    "index.html": "<h1>home</h1>",
    "en/index.html": "<h1>home en</h1>",
    "posts/a/index.html": "<p>a</p>",
    "posts/a/feature_hu_1.webp": "image-bytes",
    "css/main.css": "body{}",
    "publication-manifest.json": "{}",
    ".htaccess": "ErrorDocument 404 /404.html\n",
}


class FakeRemote:
    """In-memory remote folder that records every operation in order."""

    def __init__(self, files: dict[str, bytes] | None = None, fail_on_write: int | None = None) -> None:
        self.files = dict(files or {})
        self.log: list[tuple[str, str]] = []
        self.fail_on_write = fail_on_write
        self.closed = False

    def read(self, path: str) -> bytes | None:
        return self.files.get(path)

    def write(self, path: str, data: bytes) -> None:
        if self.fail_on_write is not None and sum(1 for op, _ in self.log if op == "write") >= self.fail_on_write:
            raise deploy_site.DeployError("connection lost")
        self.log.append(("write", path))
        self.files[path] = data

    def delete(self, path: str) -> bool:
        self.log.append(("delete", path))
        return self.files.pop(path, None) is not None

    def remove_empty_dir(self, path: str) -> bool:
        self.log.append(("rmdir", path))
        return not any(name.startswith(path + "/") for name in self.files)

    def close(self) -> None:
        self.closed = True

    def writes(self) -> list[str]:
        return [path for op, path in self.log if op == "write"]


def run(repo: Path, remote: FakeRemote, *extra: str) -> int:
    remote.log.clear()
    return deploy_site.main(["--site", str(repo / "public"), "--commit", "c" * 40, *extra], remote=remote)


def test_first_deploy_sends_assets_before_html_and_the_state_last_then_a_rerun_is_a_noop(repo: Path) -> None:
    build(repo / "public", SITE)
    remote = FakeRemote()
    assert run(repo, remote) == 0
    order = remote.writes()
    assert set(order) == {*SITE, STATE}
    assert order[-1] == STATE, "the state is advanced only after everything else is in place"
    assert order[-2] == "publication-manifest.json"
    assert order.index("css/main.css") < order.index("posts/a/index.html") < order.index("index.html")
    assert order.index("posts/a/feature_hu_1.webp") < order.index("en/index.html")
    state = json.loads(remote.files[STATE])
    assert state["content_commit"] == "c" * 40 and set(state["files"]) == set(SITE)
    assert remote.closed

    assert run(repo, remote) == 0
    assert remote.log == [], "unchanged build: nothing is written, nothing is deleted"


def test_only_changes_are_sent_and_only_own_files_are_deleted(repo: Path) -> None:
    site = build(repo / "public", SITE)
    remote = FakeRemote({"old-site/page.html": b"from the previous site", "webmail-link.txt": b"not ours"})
    assert run(repo, remote) == 0

    (site / "css/main.css").write_text("body{color:red}")
    (site / "posts/a/index.html").unlink()
    (site / "posts/a/feature_hu_1.webp").unlink()
    (site / "posts/b").mkdir(parents=True)
    (site / "posts/b/index.html").write_text("<p>b</p>")
    assert run(repo, remote) == 0
    assert remote.writes() == ["css/main.css", "posts/b/index.html", STATE]
    assert ("delete", "posts/a/index.html") in remote.log and ("delete", "posts/a/feature_hu_1.webp") in remote.log
    assert ("rmdir", "posts/a") in remote.log and ("rmdir", "posts") not in remote.log
    assert remote.files["old-site/page.html"] == b"from the previous site", "files this tool never uploaded stay"
    assert remote.files["webmail-link.txt"] == b"not ours"
    assert not [path for op, path in remote.log if op == "delete" and path.startswith(("old-site", "webmail"))]


def test_an_interrupted_run_keeps_the_old_state_and_the_next_run_repairs(repo: Path, capsys) -> None:
    site = build(repo / "public", SITE)
    remote = FakeRemote()
    assert run(repo, remote) == 0
    before = remote.files[STATE]

    (site / "css/main.css").write_text("v2")
    (site / "index.html").write_text("<h1>v2</h1>")
    remote.fail_on_write = 1
    assert run(repo, remote) == 5
    assert "connection lost" in capsys.readouterr().err
    assert remote.files[STATE] == before, "a failed run must not claim the new build is live"

    remote.fail_on_write = None
    assert run(repo, remote) == 0
    assert remote.files["index.html"] == b"<h1>v2</h1>" and remote.files["css/main.css"] == b"v2"
    assert json.loads(remote.files[STATE])["files"]["index.html"]["bytes"] == len(b"<h1>v2</h1>")


def test_dry_run_changes_nothing(repo: Path, capsys) -> None:
    build(repo / "public", SITE)
    remote = FakeRemote({"keep.txt": b"x"})
    assert run(repo, remote, "--dry-run") == 0
    assert remote.log == [] and set(remote.files) == {"keep.txt"}
    assert "would-upload" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({"about.html": "x"}, "no index.html"),
        ({**SITE, ".well-known/acme": "x"}, "protected path"),
        ({**SITE, "cgi-bin/x.cgi": "x"}, "protected path"),
        ({**SITE, STATE: "{}"}, "reserves"),
        ({**SITE, "a.css.deploy-tmp": "x"}, "reserves"),
        ({**SITE, "bad\nname.html": "x"}, "control character"),
    ],
    ids=["empty-build", "well-known", "cgi-bin", "state-name", "temp-name", "control-char"],
)
def test_unsafe_or_incomplete_builds_are_refused_before_anything_is_sent(
    repo: Path, files: dict[str, str], message: str
) -> None:
    build(repo / "public", files)
    remote = FakeRemote()
    with pytest.raises(UserError, match=message):
        run(repo, remote)
    assert remote.log == []


def test_symlinks_in_the_build_are_refused(repo: Path, tmp_path: Path) -> None:
    site = build(repo / "public", SITE)
    secret = tmp_path / "outside.txt"
    secret.write_text("outside the site")
    (site / "leak.txt").symlink_to(secret)
    with pytest.raises(UserError, match="symbolic link"):
        run(repo, FakeRemote())


@pytest.mark.parametrize(
    "state",
    [b"not json", b'{"version": 2, "files": {}}', b'{"version": 1, "files": {"../../etc/passwd": {"sha256": "x"}}}'],
    ids=["garbage", "unknown-version", "path-escape"],
)
def test_a_damaged_or_hostile_state_file_stops_the_run_without_deleting(repo: Path, state: bytes, capsys) -> None:
    build(repo / "public", SITE)
    remote = FakeRemote({STATE: state, "other.html": b"x"})
    assert run(repo, remote) == 5
    assert remote.log == [] and "state file on the server is unreadable" in capsys.readouterr().err


def test_settings_come_from_the_environment_and_never_show_the_password() -> None:
    with pytest.raises(UserError, match="DEPLOY_PASSWORD, DEPLOY_REMOTE_DIR"):
        deploy_site.Settings.from_env({"DEPLOY_HOST": "h", "DEPLOY_USER": "u"})
    with pytest.raises(UserError, match="control character"):
        deploy_site.Settings.from_env(
            {"DEPLOY_HOST": "h", "DEPLOY_USER": "u", "DEPLOY_PASSWORD": "p", "DEPLOY_REMOTE_DIR": "a\r\nDELE x"}
        )
    settings = deploy_site.Settings.from_env(
        {"DEPLOY_HOST": " h ", "DEPLOY_USER": "u", "DEPLOY_PASSWORD": "hunter2", "DEPLOY_REMOTE_DIR": "public_html"}
    )
    assert settings.host == "h" and settings.port == 21 and "hunter2" not in repr(settings)
    windows = deploy_site.Settings.from_env(
        {"DEPLOY_HOST": "h\r", "DEPLOY_USER": "u\r", "DEPLOY_PASSWORD": "p w\r", "DEPLOY_REMOTE_DIR": ".\r"}
    )
    assert (windows.host, windows.user, windows.password, windows.remote_dir) == ("h", "u", "p w", "."), (
        "a .env saved with Windows line endings still works"
    )


def test_policy_requires_tls_by_default(repo: Path) -> None:
    cfg = load_policy().p.deploy
    assert cfg.require_tls is True and cfg.enabled is True
    assert ".well-known" in cfg.protected_paths and "cgi-bin" in cfg.protected_paths


# ---------- against a real FTP server on localhost ----------


def _certificate(folder: Path) -> tuple[Path, Path]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_file, key_file = folder / "cert.pem", folder / "key.pem"
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()
        )
    )
    return cert_file, key_file


def _serve(home: Path, tls: tuple[Path, Path] | None) -> tuple[Any, int]:
    from pyftpdlib.authorizers import DummyAuthorizer
    from pyftpdlib.handlers import FTPHandler, TLS_FTPHandler
    from pyftpdlib.servers import FTPServer

    authorizer = DummyAuthorizer()
    authorizer.add_user("deploy", "correct-password", str(home), perm="elradfmwMT")
    base: Any = TLS_FTPHandler if tls else FTPHandler
    attrs: dict[str, Any] = {"authorizer": authorizer}
    if tls:
        attrs.update(certfile=str(tls[0]), keyfile=str(tls[1]), tls_control_required=True, tls_data_required=True)
    handler = type("Handler", (base,), attrs)
    server = FTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, kwargs={"handle_exit": False}, daemon=True).start()
    return server, server.socket.getsockname()[1]


@pytest.fixture
def ftp_home(tmp_path: Path) -> Path:
    home = tmp_path / "account"
    (home / "public_html").mkdir(parents=True)
    (home / "public_html" / "old-page.html").write_text("previous site")
    return home


def _env(monkeypatch: pytest.MonkeyPatch, port: int, password: str = "correct-password") -> None:
    monkeypatch.setenv("DEPLOY_HOST", "127.0.0.1")
    monkeypatch.setenv("DEPLOY_PORT", str(port))
    monkeypatch.setenv("DEPLOY_USER", "deploy")
    monkeypatch.setenv("DEPLOY_PASSWORD", password)
    monkeypatch.setenv("DEPLOY_REMOTE_DIR", "public_html")


@pytest.fixture
def ftps(ftp_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    cert, key = _certificate(tmp_path)
    server, port = _serve(ftp_home, (cert, key))
    _env(monkeypatch, port)
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))  # trust exactly this test certificate
    yield ftp_home / "public_html"
    server.close_all()


@pytest.fixture
def plain_ftp(ftp_home: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    server, port = _serve(ftp_home, None)
    _env(monkeypatch, port)
    yield ftp_home / "public_html"
    server.close_all()


def served(webroot: Path) -> dict[str, str]:
    return {p.relative_to(webroot).as_posix(): p.read_text() for p in sorted(webroot.rglob("*")) if p.is_file()}


def test_encrypted_deploy_to_a_real_server_is_exact_and_idempotent(repo: Path, ftps: Path, capsys) -> None:
    site = build(repo / "public", SITE)
    assert deploy_site.main(["--site", str(site), "--commit", "d" * 40]) == 0
    live = served(ftps)
    assert {k: live[k] for k in SITE} == SITE
    assert live["old-page.html"] == "previous site", "the previous site's files are not touched"
    assert not [name for name in live if name.endswith(".deploy-tmp")], "no temporary files are left behind"
    assert json.loads(live[STATE])["content_commit"] == "d" * 40
    assert "uploaded=7" in capsys.readouterr().out

    assert deploy_site.main(["--site", str(site), "--commit", "d" * 40]) == 0
    assert "nothing to do" in capsys.readouterr().out

    (site / "posts/a/index.html").unlink()
    (site / "posts/a/feature_hu_1.webp").unlink()
    (site / "index.html").write_text("<h1>second</h1>")
    assert deploy_site.main(["--site", str(site), "--commit", "e" * 40]) == 0
    live = served(ftps)
    assert live["index.html"] == "<h1>second</h1>" and "posts/a/index.html" not in live
    assert not (ftps / "posts").exists(), "folders emptied by the deployment are removed"
    assert live["old-page.html"] == "previous site"

    assert deploy_site.main(["--check"]) == 0
    assert "encrypted (TLS)" in capsys.readouterr().out


def test_a_server_without_tls_is_refused_while_the_policy_requires_it(repo: Path, plain_ftp: Path) -> None:
    site = build(repo / "public", SITE)
    with pytest.raises(UserError, match="did not accept an encrypted FTP session"):
        deploy_site.main(["--site", str(site)])
    assert served(plain_ftp) == {"old-page.html": "previous site"}, "nothing is sent, not even the password"


def test_an_unverifiable_certificate_is_refused(repo: Path, ftps: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    site = build(repo / "public", SITE)
    monkeypatch.delenv("SSL_CERT_FILE")
    monkeypatch.setenv("SSL_CERT_DIR", str(repo))  # an empty trust store
    with pytest.raises(UserError, match="could not be verified"):
        deploy_site.main(["--site", str(site)])
    assert served(ftps) == {"old-page.html": "previous site"}


def test_wrong_password_and_wrong_folder_give_actionable_errors(
    repo: Path, ftps: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = build(repo / "public", SITE)
    monkeypatch.setenv("DEPLOY_PASSWORD", "wrong")
    with pytest.raises(UserError, match="rejected the user name or password"):
        deploy_site.main(["--site", str(site)])
    monkeypatch.setenv("DEPLOY_PASSWORD", "correct-password")
    monkeypatch.setenv("DEPLOY_REMOTE_DIR", "does-not-exist")
    with pytest.raises(UserError, match="DEPLOY_REMOTE_DIR"):
        deploy_site.main(["--site", str(site)])


def test_plain_ftp_works_only_when_the_policy_explicitly_allows_it(repo: Path, plain_ftp: Path, capsys) -> None:
    policy_file = repo / "data/automation-policy.yaml"
    policy_file.write_text(policy_file.read_text().replace("require_tls: true", "require_tls: false"))
    site = build(repo / "public", SITE)
    summary = repo / "summary.md"
    assert deploy_site.main(["--site", str(site), "--commit", "f" * 40, "--summary", str(summary)]) == 0
    assert {k: v for k, v in served(plain_ftp).items() if k in SITE} == SITE
    assert "NOT encrypted" in summary.read_text(), "an unencrypted deployment is stated in the run summary"
