"""Offline Git privacy checks. Also runs standalone from the private hooks directory."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

NOREPLY = re.compile(r"[\w.+-]+@users\.noreply\.github\.com", re.IGNORECASE)
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", re.IGNORECASE)
LOCAL = re.compile(
    r"(?i)/(?:Users|home|workspace|private/var|mnt/data|Volumes|root)/"
    r"|[a-z]:[\\/]+Users[\\/]|(?:thread|page|chatgpt-conversation|sandbox):/"
    r"|chatgpt\.com/(?:space|c|share)/|page_[0-9a-f]{24,}"
)
CREDENTIAL = re.compile(
    r"(?i)(?:gh[pousr]_|github_pat_|sk-|xox[baprs]-|AKIA|ASIA)[a-z0-9_-]{14,}"
    r"|-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
    r"|https?://[^\s/]+:[^\s/]+@"
    r"|\bbearer\s+[\w.=-]{8,}"
    r"""|(?:password|passwd|secret|api[_-]?key|access[_-]?key|token)["']?\s*[:=]\s*["']?[^\s"'$,}]{6,}"""
)
RISK_FILE = re.compile(
    r"(?i)(?:^|/)(?:\.env(?:\..*)?|\.netrc|\.npmrc|id_(?:rsa|ed25519)|"
    r"credentials(?:\.json)?|.*\.(?:pem|key|p12|pfx|gbc?|sav|ram|rtc|state|"
    r"zip|tar|gz|whl|o|rel|map|sym|noi|ihx|cdb|build\.json|wav|mp4|pyc))$"
    r"|(?:^|/)(?:artifacts|build|dist|\.venv|__pycache__|devkit-internal|private)/"
    r"|^(?:PROJECT_STATE|HANDOFF|ROADMAP|DECISIONS)\.md$"
)
OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
MAX_BYTES = 8 * 1024 * 1024


class ScanError(Exception):
    """Never include raw Git output, file names or policy values in the error."""


class Scanner:
    def __init__(self, project):
        self.root = Path(project).resolve()
        if not (self.root / ".git").exists():
            raise ScanError("Choose a Git worktree root.")
        if self.git("rev-parse", "--show-prefix").strip():
            raise ScanError("Run from the repository root.")
        self.terms = [v.casefold() for v in self.config("term") if v]
        self.name = self.config("name")
        self.email = self.config("email")
        self.reviewed = set(self.config("reviewedBlob"))
        self.findings = []
        self.seen = set()
        self.commits = set()

    def git(self, *args, optional=False):
        proc = subprocess.run(
            ["git", "--no-replace-objects", *args],
            cwd=self.root,
            capture_output=True,
            check=False,
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        )
        if proc.returncode and not (optional and proc.returncode == 1):
            raise ScanError(
                "Git inspection incomplete. Check repository, objects and revisions."
            )
        return proc.stdout

    def config(self, key):
        values = self.git(
            "config", "--local", "-z", "--get-all", "gbcPrivacy." + key, optional=True
        )
        return values.decode().split("\0")[:-1]

    def flag(self, rule, where):
        self.findings.append({"rule": rule, "location": where})

    def text(self, text, where):
        for i, line in enumerate(text.splitlines(), 1):
            at = f"{where}:{i}"
            if any(t in line.casefold() for t in self.terms):
                self.flag("private-term", at)
            if LOCAL.search(line):
                self.flag("personal-path-or-link", at)
            if CREDENTIAL.search(line):
                self.flag("possible-credential", at)
            if "@" in line and any(
                not NOREPLY.fullmatch(m[0]) and m[0] != "noreply@github.com"
                for m in EMAIL.finditer(line)
            ):
                self.flag("email", at)

    def identity(self, raw, where):
        match = re.fullmatch(r"(.+) <([^<>]+)> -?\d+ [+-]\d{4}", raw)
        if not match:
            raise ScanError("Invalid Git identity.")
        name, email = match.groups()
        self.text(name, where)
        if any(term in email.casefold() for term in self.terms):
            self.flag("private-term", where)
        if (name, email) == ("GitHub", "noreply@github.com") and where.endswith(
            "/committer"
        ):
            return
        if not NOREPLY.fullmatch(email) or (self.email and email not in self.email):
            self.flag("unapproved-email", where)
        if self.name and name not in self.name:
            self.flag("unapproved-name", where)

    def effective(self):
        for role in ("AUTHOR", "COMMITTER"):
            self.identity(
                self.git("var", f"GIT_{role}_IDENT").decode().rstrip("\n"), role
            )

    def files(self, entries, where):
        for row in entries.split(b"\0"):
            if not row:
                continue
            meta, raw = row.split(b"\t", 1)
            mode, typ, oid = meta.decode().split()
            if typ != "blob" or mode not in ("100644", "100755", "120000"):
                self.flag("unsupported-entry", where)
                continue
            # Object IDs locate blobs without echoing a sensitive path or value.
            loc = f"{where}/{oid[:12]}"
            path = raw.decode("utf8")
            self.text(path, loc + "/name")
            reviewed = oid in self.reviewed
            if (
                not reviewed
                and RISK_FILE.search(path)
                and path.split("/")[-1] != ".env.example"
            ):
                self.flag("private-file-or-artifact", loc)
            if oid in self.seen:
                continue
            self.seen.add(oid)
            if int(self.git("cat-file", "-s", oid)) > MAX_BYTES:
                if not reviewed:
                    self.flag("oversize-review", loc)
                continue
            data = self.git("cat-file", "blob", oid)
            if b"\0" in data:
                if not reviewed:
                    self.flag("binary-review", loc)
                continue
            try:
                self.text(data.decode("utf8"), loc)
            except UnicodeDecodeError:
                if not reviewed:
                    self.flag("encoding-review", loc)

    def tree(self, rev):
        self.files(self.git("ls-tree", "-rz", "--full-tree", rev), rev[:12])

    def staged(self):
        self.effective()
        # Read the actual index (including a temporary index used by git commit).
        entries = self.git("ls-files", "--stage", "-z")
        rows = []
        for row in entries.split(b"\0"):
            if row:
                meta, path = row.split(b"\t", 1)
                mode, oid, stage = meta.split()
                if stage != b"0":
                    raise ScanError("Resolve index conflicts before scanning.")
                rows.append(mode + b" blob " + oid + b"\t" + path)
        self.files(b"\0".join(rows), "index")

    def revision(self, ref):
        return (
            self.git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
            .decode()
            .strip()
        )

    def history(self, tip, base=None):
        if self.git("rev-parse", "--is-shallow-repository").strip() != b"false":
            raise ScanError("History incomplete. Fetch full history before scanning.")
        end = self.revision(tip)
        rev = self.revision(base) + ".." + end if base else end
        for oid in self.git("rev-list", rev).decode().splitlines():
            if oid in self.commits:
                continue
            self.commits.add(oid)
            raw = self.git("cat-file", "commit", oid).decode()
            headers, _, message = raw.partition("\n\n")
            for role in ("author", "committer"):
                matches = [l for l in headers.splitlines() if l.startswith(role + " ")]
                if len(matches) != 1:
                    raise ScanError("Missing or ambiguous commit identity.")
                self.identity(matches[0][len(role) + 1 :], oid[:12] + "/" + role)
            self.text(message, oid[:12] + "/message")
            self.tree(oid)

    def push(self, lines):
        for line in lines:
            _, tip, remote_ref, old = line.split()
            if not OID.fullmatch(tip) or not OID.fullmatch(old):
                raise ScanError("Invalid ref update.")
            if not tip.strip("0"):
                continue
            self.text(remote_ref, "destination")
            if self.git("cat-file", "-t", tip).strip() != b"commit":
                raise ScanError(
                    "Only commit targets are supported. Review annotated tags separately."
                )
            self.history(tip, old if old.strip("0") else None)

    def report(self):
        return {
            "ok": not self.findings,
            "commits": len(self.commits),
            "blobs": len(self.seen),
            "findings": self.findings[:50],
            "total": len(self.findings),
        }


def install(scanner):
    if scanner.git("config", "--get", "core.hooksPath", optional=True):
        raise ScanError("Custom hooksPath detected. Integrate manually.")
    folder = (
        Path(
            scanner.git("rev-parse", "--path-format=absolute", "--git-common-dir")
            .decode()
            .strip()
        )
        / "hooks"
    )
    if folder.is_symlink():
        raise ScanError("Refusing a symlink hook directory.")
    folder.mkdir(exist_ok=True)
    files = {folder / "gbc-privacy.py": Path(__file__).read_bytes()}
    for hook in ("pre-commit", "commit-msg", "pre-push"):
        script = (
            '#!/bin/sh\nexec python3 -I "$(dirname "$0")/gbc-privacy.py" '
            + hook
            + ' "$@"\n'
        )
        files[folder / hook] = script.encode()
    for path, data in files.items():
        if path.is_symlink() or (path.exists() and path.read_bytes() != data):
            raise ScanError("Existing hooks preserved. Review them before installing.")
    for path, data in files.items():
        if not path.exists():
            with path.open("xb") as f:
                f.write(data)
        path.chmod(0o700)


def check(project=".", *, staged=False, base=None, hooks=False):
    scan = Scanner(project)
    scan.staged()
    if not staged and (
        base is not None
        or scan.git("rev-parse", "--verify", "--quiet", "HEAD", optional=True)
    ):
        scan.history("HEAD", base)
    report = scan.report()
    if hooks:
        install(scan)
        report["hooks_installed"] = True
    return report


def hook_main():
    try:
        scan = Scanner(".")
        action = sys.argv[1]
        if action == "pre-commit":
            scan.staged()
        elif action == "commit-msg":
            scan.text(Path(sys.argv[2]).read_text(encoding="utf8"), "message")
        elif action == "pre-push":
            scan.push(sys.stdin)
        else:
            return 2
        if scan.findings:
            print(json.dumps(scan.report()), file=sys.stderr)
            return 1
        return 0
    except (ScanError, OSError, ValueError, IndexError):
        print("Privacy inspection incomplete. Git operation blocked.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(hook_main())
