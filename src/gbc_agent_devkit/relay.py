"""Shared CLI and MCP handoff. Keep the machine record and prose in one file."""

import datetime as dt
import hashlib
import json
from pathlib import Path

MARK = "<!-- gbc-handoff-v1 -->"


def fingerprint(root):
    digest = hashlib.sha256()
    paths = [root / "Makefile", root / "PROJECT_STATE.md"]
    for name in ("src", "art", "include", "assets"):
        folder = root / name
        if folder.is_symlink():
            raise ValueError("Use local input directories")
        paths.extend(sorted(folder.rglob("*")))
    for p in paths:
        if p.is_symlink():
            raise ValueError("Symlinks in handoff inputs are unsupported")
        if not p.is_file() or p.suffix in (".o", ".rel", ".pyc"):
            continue
        digest.update(p.relative_to(root).as_posix().encode() + b"\0")
        with p.open("rb") as data:
            digest.update(hashlib.sha256(data.read()).digest())
    return digest.hexdigest()


def record(root, agent, summary, next_task="", acceptance="", validation="NOT RUN"):
    path = root / "HANDOFF.md"
    if path.is_symlink() or not (root / "PROJECT_STATE.md").is_file():
        raise ValueError("Expected local project state and handoff files")
    fields = dict(
        agent=agent,
        summary=summary,
        next_task=next_task,
        acceptance=acceptance,
        validation=validation,
    )
    if (
        not agent.strip()
        or not summary.strip()
        or any(MARK in x or "```" in x for x in fields.values())
    ):
        raise ValueError(
            "Provide an agent and summary without fenced blocks or markers"
        )
    data = dict(
        schema=1,
        utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        inputs=fingerprint(root),
        **fields,
    )
    old = path.read_text(encoding="utf8") if path.exists() else "# Agent Handoff"
    block = (
        MARK
        + "\n```json\n"
        + json.dumps(data, indent=2, ensure_ascii=False)
        + "\n```\n"
    )
    path.write_text(old.rstrip() + "\n\n" + block, encoding="utf8")
    return dict(updated=path.name, handoff=data)


def latest(root):
    path = root / "HANDOFF.md"
    if path.is_symlink():
        raise ValueError("Expected local handoff file")
    raw = path.read_text(encoding="utf8") if path.exists() else ""
    if MARK not in raw:
        return {"status": "legacy_or_missing"}
    try:
        data = json.loads(
            raw.rsplit(MARK, 1)[1].split("```json\n", 1)[1].split("\n```", 1)[0]
        )
        if data["schema"] != 1 or not all(
            isinstance(data[k], str)
            for k in (
                "inputs",
                "agent",
                "summary",
                "next_task",
                "acceptance",
                "validation",
            )
        ):
            raise ValueError()
    except (KeyError, IndexError, ValueError, TypeError):
        return {"status": "invalid"}
    status = "changed" if data["inputs"] != fingerprint(root) else "ready"
    if status == "ready" and not all(
        data[k].strip() for k in ("next_task", "acceptance")
    ):
        status = "incomplete"
    return {"status": status, "handoff": data}
