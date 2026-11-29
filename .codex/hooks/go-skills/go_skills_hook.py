#!/usr/bin/env python3
"""Cross-harness trigger & usage-logging hook for the go-skills OKF bundle.

Supports Claude Code (settings.json) and OpenAI Codex (hooks.json / config.toml)
using the shared JSON stdin -> hookSpecificOutput.additionalContext stdout contract.

Environment overrides:
  GO_SKILLS_ROOT     Override bundle root path (default: parent of hooks/).
  GO_SKILLS_LOG_DIR  Override usage log directory (default: ~/.local/state/go-skills).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import sys
import tempfile
from pathlib import Path

GO_FILE_NAMES = {"go.mod", "go.sum", "go.work", ".golangci.yml", ".golangci.yaml"}
READ_COMMANDS = {"cat", "sed", "head", "tail", "nl", "bat", "less", "more"}
EXCLUDED_COMMANDS = {"rg", "grep", "egrep", "fgrep", "ag", "ack", "find", "fd", "ls", "tree", "wc"}

# Flags that consume a following argument token, per command (so `cat -n file` still captures `file`).
FLAGS_WITH_ARG: dict[str, set[str]] = {
    "head": {"-n", "-c", "--lines", "--bytes"},
    "tail": {"-n", "-c", "--lines", "--bytes"},
    "sed": {"-e", "-f"},
    "bat": {"-r", "-l", "--line-range", "--language", "--theme"},
    "nl": {"-b", "-d", "-f", "-h", "-i", "-l", "-n", "-s", "-v", "-w"},
}


def bundle_root(cwd: Path | None = None) -> Path:
    env = os.environ.get("GO_SKILLS_ROOT")
    if env:
        return Path(env).expanduser().resolve()

    script_path = Path(__file__).resolve()
    default_root = script_path.parent.parent
    if is_go_skills_root(default_root):
        return default_root

    # When APM copies this script to .claude/hooks/go-skills/ or .codex/hooks/go-skills/,
    # resolve the sibling installed skill bundle under the project root (or user home).
    search_roots: list[Path] = []
    for anc in script_path.parents:
        if anc.name in {".claude", ".codex", ".cursor", ".github"}:
            search_roots.append(anc.parent)
            break
    if cwd is not None:
        search_roots.append(cwd)
    search_roots.append(Path.home())

    for base in search_roots:
        for rel in (
            Path(".agents") / "skills" / "go-skills",
            Path(".claude") / "skills" / "go-skills",
        ):
            candidate = (base / rel).resolve()
            if is_go_skills_root(candidate):
                return candidate

    return default_root

def log_path() -> Path:
    base = os.environ.get("GO_SKILLS_LOG_DIR")
    log_dir = Path(base).expanduser() if base else (Path.home() / ".local" / "state" / "go-skills")
    return log_dir / "usage.jsonl"


def session_marker(session_id: str) -> Path:
    digest = hashlib.sha256(session_id.encode()).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"go-skills-nudged-{digest}"


def append_event(harness: str, session_id: str, project: str, event: str, target: str) -> None:
    try:
        lp = log_path()
        lp.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "ts": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "harness": harness,
            "session_id": session_id,
            "project": project,
            "event": event,
            "target": target,
        }
        with lp.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, separators=(",", ":")) + "\n")
    except OSError:
        pass


def detect_harness(cli_harness: str | None, payload: dict) -> str:
    if cli_harness:
        return cli_harness
    if os.environ.get("CLAUDE_PROJECT_DIR") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude"
    if os.environ.get("CODEX_HOME") or payload.get("tool_name") == "apply_patch":
        return "codex"
    if payload.get("tool_name") in {"Read", "Edit", "Write", "Skill"}:
        return "claude"
    parts = Path(__file__).resolve().parts
    if ".claude" in parts:
        return "claude"
    if ".codex" in parts:
        return "codex"
    return "codex"

def is_go_workspace(cwd: Path) -> bool:
    if not cwd.is_dir():
        return False
    for marker in ("go.mod", "go.work"):
        if (cwd / marker).is_file():
            return True
    try:
        for entry in cwd.iterdir():
            if entry.is_file() and entry.suffix == ".go":
                return True
            if entry.is_dir() and not entry.name.startswith("."):
                try:
                    for sub in entry.iterdir():
                        if sub.is_file() and sub.suffix == ".go":
                            return True
                except OSError:
                    pass
    except OSError:
        pass
    return False


def path_looks_like_go(candidate: str) -> bool:
    if not candidate:
        return False
    name = Path(candidate).name
    return name.endswith(".go") or name in GO_FILE_NAMES


def is_go_skills_root(directory: Path) -> bool:
    skill_md = directory / "SKILL.md"
    if not skill_md.is_file():
        return False
    try:
        with skill_md.open("rb") as fh:
            head = fh.read(512).decode("utf-8", errors="ignore")
        return bool(re.search(r"^name:\s*['\"]?go-skills['\"]?\s*$", head, re.M))
    except OSError:
        return False


def resolve_bundle_relative(candidate: Path, default_root: Path) -> str | None:
    """Resolve candidate against default_root OR any ancestor containing a go-skills SKILL.md.

    This ensures a single user-level hook config tracks reads from per-project APM installs
    (e.g. .agents/skills/go-skills/) as well as the hook's own checkout.
    """
    try:
        resolved = candidate.resolve(strict=False)
    except OSError:
        return None

    try:
        return resolved.relative_to(default_root).as_posix()
    except ValueError:
        pass

    for anc in resolved.parents:
        if is_go_skills_root(anc):
            try:
                return resolved.relative_to(anc).as_posix()
            except ValueError:
                return None
    return None


def classify_bundle_target(candidate: Path, default_root: Path) -> tuple[str, str] | None:
    rel = resolve_bundle_relative(candidate, default_root)
    if not rel:
        return None

    parts = rel.split("/")
    if rel == "SKILL.md":
        return ("router_loaded", rel)
    if rel == "golang.md":
        return ("baseline_read", rel)
    if rel == "index.md" or (len(parts) == 2 and parts[1] == "index.md"):
        return ("index_read", rel)
    if len(parts) == 3 and parts[2] == "guide.md":
        return ("guide_read", rel)
    if len(parts) >= 4 and parts[2] == "references" and rel.endswith(".md"):
        return ("reference_read", rel)
    return None


def extract_bash_read_paths(command: str, cwd: Path) -> list[Path]:
    """Heuristically extract file paths from explicit read commands in a shell string.

    Broad search/listing commands (rg, grep, find, ls, etc.) are intentionally excluded
    so scanning the bundle does not inflate guide_read counts.
    """
    segments = re.split(r"\s*(?:&&|\|\||;|\|)\s*", command)
    found: list[Path] = []
    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        try:
            tokens = shlex.split(seg)
        except ValueError:
            tokens = seg.split()
        if not tokens:
            continue

        idx = 0
        while idx < len(tokens) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[idx]):
            idx += 1
        if idx >= len(tokens):
            continue

        cmd = Path(tokens[idx]).name
        if cmd in EXCLUDED_COMMANDS or cmd not in READ_COMMANDS:
            continue

        cmd_arg_flags = FLAGS_WITH_ARG.get(cmd, set())
        skip_next = False
        for tok in tokens[idx + 1 :]:
            if skip_next:
                skip_next = False
                continue
            if tok in cmd_arg_flags:
                skip_next = True
                continue
            if tok.startswith("-") or tok in {">", ">>", "<", "2>&1"}:
                continue
            if cmd == "sed" and not tok.endswith(".md"):
                continue
            p = Path(tok).expanduser()
            if not p.is_absolute():
                p = cwd / p
            found.append(p)
    return found


def nudge_message(root: Path) -> str:
    return (
        f"Go workspace/file detected. Consult the go-skills progressive-disclosure TOC at "
        f"{root / 'index.md'} (and personal defaults at {root / 'golang.md'}, precedence: "
        f"project conventions > golang.md > Topic Guide) and open only the matching Category Index and Topic Guide."
    )


def handle_session_start(payload: dict, harness: str, session_id: str, cwd: Path, root: Path) -> None:
    if not is_go_workspace(cwd):
        return
    source = str(payload.get("source") or "startup")
    marker = session_marker(session_id)
    already_nudged = marker.exists()
    # Always touch marker so PreToolUse does not double-nudge in the same session.
    try:
        marker.touch(exist_ok=True)
    except OSError:
        pass
    # Only count the first nudge per session in the funnel (compaction still re-injects context).
    if not already_nudged:
        append_event(harness, session_id, str(cwd), "hook_nudged", "index.md")
    elif source != "compact":
        return

    out = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": nudge_message(root),
        }
    }
    sys.stdout.write(json.dumps(out) + "\n")


def handle_pre_tool_use(payload: dict, harness: str, session_id: str, cwd: Path, root: Path) -> None:
    tool_input = payload.get("tool_input") or {}
    candidates: list[str] = []
    for key in ("file_path", "path"):
        val = tool_input.get(key)
        if isinstance(val, str):
            candidates.append(val)
    for key in ("command", "patch", "input"):
        val = tool_input.get(key)
        if isinstance(val, str) and re.search(r"(?:\.go\b|go\.mod\b|go\.work\b|\.golangci\.ya?ml\b)", val):
            candidates.append("matched.go")

    if not any(path_looks_like_go(c) for c in candidates):
        return

    marker = session_marker(session_id)
    if marker.exists():
        return
    try:
        marker.touch(exist_ok=True)
    except OSError:
        pass

    append_event(harness, session_id, str(cwd), "hook_nudged", "index.md")
    out = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "additionalContext": nudge_message(root),
        }
    }
    sys.stdout.write(json.dumps(out) + "\n")


def handle_post_tool_use(payload: dict, harness: str, session_id: str, cwd: Path, root: Path) -> None:
    tool_name = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input") or {}

    if tool_name == "Skill":
        skill_name = str(tool_input.get("skill") or "")
        if skill_name == "go-skills" or skill_name.endswith(":go-skills") or skill_name.endswith("/go-skills"):
            append_event(harness, session_id, str(cwd), "router_loaded", "SKILL.md")
        return

    paths_to_check: list[Path] = []
    if tool_name == "Read":
        fp = tool_input.get("file_path") or tool_input.get("path")
        if isinstance(fp, str) and fp:
            p = Path(fp).expanduser()
            if not p.is_absolute():
                p = cwd / p
            paths_to_check.append(p)
    elif tool_name == "Bash":
        cmd = tool_input.get("command")
        if isinstance(cmd, str) and cmd:
            paths_to_check.extend(extract_bash_read_paths(cmd, cwd))

    seen: set[tuple[str, str]] = set()
    for p in paths_to_check:
        classified = classify_bundle_target(p, root)
        if classified and classified not in seen:
            seen.add(classified)
            append_event(harness, session_id, str(cwd), classified[0], classified[1])


def main() -> int:
    parser = argparse.ArgumentParser(description="go-skills trigger & usage logging hook")
    parser.add_argument("--harness", choices=["claude", "codex"], default=None)
    args = parser.parse_args()

    raw = sys.stdin.read().strip()
    if not raw:
        return 0
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return 0
    if not isinstance(payload, dict):
        return 0

    event_name = str(payload.get("hook_event_name") or payload.get("event") or "")
    session_id = str(payload.get("session_id") or payload.get("transcript_path") or "unknown")
    cwd = Path(str(payload.get("cwd") or os.getcwd())).expanduser()
    harness = detect_harness(args.harness, payload)
    root = bundle_root(cwd)

    if event_name == "SessionStart":
        handle_session_start(payload, harness, session_id, cwd, root)
    elif event_name == "PreToolUse":
        handle_pre_tool_use(payload, harness, session_id, cwd, root)
    elif event_name == "PostToolUse":
        handle_post_tool_use(payload, harness, session_id, cwd, root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
