"""Render a compact view only after the complete decision has been made."""

import json
import re
import tempfile
from pathlib import Path


def private_folder(root, prefix):
    folder = Path(root) / "artifacts"
    if folder.is_symlink():
        raise ValueError("Refusing symlink report directory")
    folder.mkdir(exist_ok=True)
    return folder / Path(tempfile.mkdtemp(prefix=prefix + "-", dir=folder)).name


def compiler_failure(root, output):
    # The build may print paths, project data and environment values. Never
    # echo source lines or raw stderr in the JSON, even for a failing build.
    folder = private_folder(root, "compiler")
    log = folder / "build.log"
    log.write_bytes(output)
    summary = "Build failed"
    for line in output.decode("utf8", "replace").splitlines():
        marker = re.search(
            r"(?i)\b(?:(fatal)\s+)?error\b(?:\s*#?\s*(\d{1,5})\b)?", line
        )
        if marker:
            location = re.search(r":(\d+)(?::\d+)?:?\s*$", line[: marker.start()])
            summary = "Compiler error"
            if marker[2]:
                summary += " " + marker[2]
            if location:
                summary += " at line " + location[1]
            break
    return {
        "status": "ERROR",
        "code": "BUILD_FAILED",
        "errors": [summary],
        "log": log.relative_to(root).as_posix(),
    }


def classify(cmd, result):
    status = result["status"]
    if status in ("PASS", "CAPTURED"):
        return
    if status == "FAIL" and cmd == "qa":
        if any(c["first_frame"] is not None for c in result.get("comparison", [])):
            result["code"] = "QA_DIFFERENCE"
        elif result["failed"] == 0:
            result["code"] = "QA_COVERAGE"
        else:
            result["code"] = "QA_ASSERTION"
    result.setdefault("code", cmd.upper().replace("-", "_") + "_" + status)


def brief(cmd, r):
    # Keep privacy findings and input errors intact. Omit only redundant fields
    # from commands with a separate evidence file.
    if r["status"] in ("ERROR", "UNSUPPORTED") or cmd not in (
        "qa",
        "budget",
        "cart-check",
        "build",
        "inspect",
        "test",
    ):
        return r
    out = {
        k: r[k]
        for k in ("status", "code", "schema_version", "report", "first_failure")
        if k in r
    }
    if "max_rom_kib" in r:
        out["max_rom_kib"] = r["max_rom_kib"]
        if cmd == "cart-check":
            out["bytes"] = r["bytes"]
    if r.get("warnings"):
        out["warnings"] = r["warnings"]
    if cmd == "qa":
        for k in ("passed", "failed", "captured", "frames"):
            out[k] = r[k]
        if "cadence" in r:
            out["cadence"] = r["cadence"]
        if r.get("separate_saves"):
            out["separate_saves"] = True
        if "selected_routes" in r:
            out["selected_routes"] = r["selected_routes"]
        if r["required_routes"]:
            out["required_routes"] = r["required_routes"]
        if "comparison" in r:
            rows = r["comparison"]
            out["diff_frames"] = {
                k: sum(x[k]["count"] for x in rows) for k in ("rgb", "oam", "memory")
            }
            for i, row in enumerate(rows, 1):
                if row["first_frame"] is not None:
                    out["first_diff"] = {
                        "route_index": i,
                        **{
                            k: {
                                key: value
                                for key, value in row[k]["first"].items()
                                if key != "image"
                            }
                            for k in ("rgb", "oam", "memory")
                            if row[k]["first"]
                        },
                    }
                    break
    elif cmd == "budget":
        out.update(
            {
                k: r[k]
                for k in ("capacity_bytes", "linked_rom_bytes", "highest_used_bank")
            }
        )
        if r["limits"]:
            out["checked_pct"] = {k: r["regions"][k]["percent"] for k in r["limits"]}
        if "delta" in r:
            out["delta"] = {k: v for k, v in r["delta"].items() if k != "regions_used"}
        if r["reserve"]:
            out["reserved_kib"] = r["reserve"]["kib"]
    elif cmd == "cart-check":
        for key in ("release", "readback"):
            item = r[key]
            out[key] = (
                "NOT_RUN"
                if item is None
                else "PASS"
                if item["first_offset"] is None
                else {
                    "first_offset": item["first_offset"],
                    "banks": len(item["different_banks"]),
                }
            )
        out["approved_digest_match"] = r["approved_digest_match"]
        if r["reserve"]:
            out["reserved_kib"] = r["reserve"]["kib"]
    elif cmd == "build":
        out["rom_bytes"] = r["rom_bytes"]
    elif cmd == "test":
        out.update(frames=r["frames"], screenshots=len(r["screenshots"]))
    else:
        out.update(bytes=r["bytes"], mapper=r["mapper"])
    if r.get("errors"):
        out["errors"] = r["errors"]
    return out


def render(cmd, result, compact):
    if not compact:
        return json.dumps(result, indent=2)
    if cmd == "assets" and result.get("source") == "png2asset":
        # Full checksums are saved in the requested output directory.
        return json.dumps(
            {k: v for k, v in result.items() if k not in ("outputs", "input_sha256")},
            separators=(",", ":"),
        )
    view = brief(cmd, result)
    if view is not result and "report" not in view:
        path = private_folder(".", cmd) / "report.json"
        path.write_text(json.dumps(result, indent=2), encoding="utf8")
        view["report"] = str(path)
    return json.dumps(view, separators=(",", ":"))
