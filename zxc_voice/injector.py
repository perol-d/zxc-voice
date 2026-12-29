"""Safe multi-agent rule injector with symlink checks, SHA conflict guard, diffs, and rollback."""

import datetime as dt
import difflib
import hashlib
import os
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .axes import compile_markdown_block
from .config import atomic_write_text, get_backup_dir, get_home, load_state, save_state

TAG_PATTERN = re.compile(r"<!-- ZXC-VOICE-PROFILE:START -->.*?<!-- ZXC-VOICE-PROFILE:END -->", re.DOTALL)
HEADER_PATTERN = re.compile(
    r"## (Communication Style & Telemetry|Стиль общения и телеметрия|Voice & Telemetry).*?(?=\n## |\Z)",
    re.DOTALL,
)


def get_agent_targets(home: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    base = (home or get_home()).resolve()
    return {
        "gemini": {"path": base / ".gemini" / "config" / "AGENTS.md", "channel": "static (new session)"},
        "codex": {"path": base / ".codex" / "AGENTS.md", "channel": "static (new session)"},
        "pi": {"path": base / ".pi" / "agent" / "AGENTS.md", "channel": "static (new session)"},
        "hermes": {"path": base / ".hermes" / "SOUL.md", "channel": "static (new session)"},
        "claude": {"path": base / ".claude" / "CLAUDE.md", "channel": "static (new session)"},
        "cursor": {"path": base / ".cursorrules", "channel": "static (new session)"},
        "warp": {"path": base / "AGENTS.md", "channel": "static (new session)"},
    }


TARGET_ALIASES = {
    "antigravity": "gemini",
    "grok": "warp",
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def resolve_safe_target(fpath: Path, home: Optional[Path] = None) -> Tuple[Optional[Path], Optional[str]]:
    """Resolve symlinks and reject targets outside HOME."""
    base = (home or get_home()).resolve()
    if not fpath.exists() and not fpath.is_symlink():
        return None, "missing"
    try:
        resolved = fpath.resolve(strict=True)
    except OSError as exc:
        return None, f"unresolvable ({exc})"
    if not resolved.is_file():
        return None, "not a regular file"
    if not resolved.is_relative_to(base):
        return None, f"outside HOME ({resolved})"
    return resolved, None


def _backup_file(resolved_path: Path, home: Optional[Path] = None) -> Path:
    base = (home or get_home()).resolve()
    bdir = get_backup_dir()
    bdir.mkdir(parents=True, exist_ok=True)
    safe_name = str(resolved_path.relative_to(base)).replace(os.sep, "__")
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    bak_path = bdir / f"{safe_name}.{stamp}.bak"
    shutil.copy2(resolved_path, bak_path)
    return bak_path


def _extract_block(content: str) -> Optional[str]:
    m = TAG_PATTERN.search(content)
    return m.group(0) if m else None


def replace_managed_block(content: str, block: str) -> str:
    """Safely insert or replace the zxc.V0ice block (immune to backslash escapes)."""
    if TAG_PATTERN.search(content):
        return TAG_PATTERN.sub(lambda _: block, content, count=1)
    if HEADER_PATTERN.search(content):
        return HEADER_PATTERN.sub(lambda _: block, content, count=1)
    return content.rstrip() + "\n\n" + block + "\n"


def unified_diff_text(old: str, new: str, path: Path) -> str:
    return "".join(
        difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            fromfile=f"{path} (before)",
            tofile=f"{path} (after)",
            n=2,
        )
    )


def inject_all(
    cfg: Dict[str, Any],
    *,
    target: str = "all",
    dry_run: bool = False,
    show_diff: bool = False,
    force: bool = False,
    version: str = "3.0.0",
) -> Dict[str, Any]:
    """Inject compiled block into selected agent targets with SHA conflict detection."""
    home = get_home()
    targets = get_agent_targets(home)
    raw = (target or "all").lower().strip()
    norm = TARGET_ALIASES.get(raw, raw)
    if norm != "all" and norm not in targets:
        raise ValueError(f"Unknown target '{raw}'. Valid: all, {', '.join(targets.keys())}, {', '.join(TARGET_ALIASES.keys())}")

    keys = list(targets.keys()) if norm == "all" else [norm]
    block = compile_markdown_block(
        cfg["axes"],
        owner=cfg.get("user", "User"),
        ui_lang=cfg.get("ui_lang", "en"),
        version=version,
        disclosure=cfg.get("disclosure", "on-demand"),
        layer_b_english=bool(cfg.get("layer_b_english", True)),
    )

    state = load_state()
    file_ledger: Dict[str, str] = state.setdefault("files", {})
    backup_batch: Dict[str, str] = {}

    report: Dict[str, List[Dict[str, str]]] = {
        "updated": [],
        "unchanged": [],
        "dry_run": [],
        "conflict": [],
        "skip": [],
        "fail": [],
    }
    seen: set = set()

    for key in keys:
        spec = targets[key]
        path: Path = spec["path"]
        channel: str = spec["channel"]
        resolved, err = resolve_safe_target(path, home)
        if err == "missing":
            report["skip"].append({"key": key, "path": str(path), "detail": "missing", "channel": channel})
            continue
        if err or resolved is None:
            report["fail"].append({"key": key, "path": str(path), "detail": err or "invalid", "channel": channel})
            continue
        if resolved in seen:
            continue
        seen.add(resolved)

        try:
            content = resolved.read_text(encoding="utf-8")
        except OSError as exc:
            report["fail"].append({"key": key, "path": str(resolved), "detail": f"read error: {exc}", "channel": channel})
            continue

        new_content = replace_managed_block(content, block)
        if new_content == content:
            # Record managed block hash if untracked yet
            if str(resolved) not in file_ledger:
                file_ledger[str(resolved)] = sha256_text(block)
            report["unchanged"].append({"key": key, "path": str(resolved), "detail": "up to date", "channel": channel})
            continue

        existing_block = _extract_block(content)
        expected_sha = file_ledger.get(str(resolved))
        if existing_block and expected_sha and sha256_text(existing_block) != expected_sha and not force:
            diff = unified_diff_text(content, new_content, resolved) if show_diff else ""
            report["conflict"].append({
                "key": key,
                "path": str(resolved),
                "detail": "managed block edited externally (use --force to overwrite)",
                "channel": channel,
                "diff": diff,
            })
            continue

        diff = unified_diff_text(content, new_content, resolved) if show_diff else ""
        if dry_run:
            report["dry_run"].append({"key": key, "path": str(resolved), "detail": "would update", "channel": channel, "diff": diff})
            continue

        try:
            if not os.access(resolved, os.W_OK):
                report["fail"].append({"key": key, "path": str(resolved), "detail": "not writable", "channel": channel})
                continue
            bak_path = _backup_file(resolved, home)
            atomic_write_text(resolved, new_content)
            file_ledger[str(resolved)] = sha256_text(block)
            backup_batch[str(resolved)] = str(bak_path)
            report["updated"].append({
                "key": key,
                "path": str(resolved),
                "detail": bak_path.name,
                "channel": channel,
                "diff": diff,
            })
        except OSError as exc:
            report["fail"].append({"key": key, "path": str(resolved), "detail": f"write error: {exc}", "channel": channel})

    if not dry_run:
        if backup_batch:
            state["last_backup_batch"] = backup_batch
        save_state(state)

    return report


def rollback_last() -> Dict[str, List[Dict[str, str]]]:
    """Restore byte-exact backups from the most recent inject batch."""
    home = get_home()
    state = load_state()
    batch: Dict[str, str] = state.get("last_backup_batch", {})
    report: Dict[str, List[Dict[str, str]]] = {"restored": [], "fail": []}
    if not batch:
        return report

    for target_str, bak_str in batch.items():
        target = Path(target_str)
        bak = Path(bak_str)
        resolved, err = resolve_safe_target(target, home)
        if err or resolved is None:
            report["fail"].append({"path": target_str, "detail": err or "invalid target"})
            continue
        if not bak.is_file():
            report["fail"].append({"path": target_str, "detail": f"backup missing: {bak}"})
            continue
        try:
            atomic_write_text(resolved, bak.read_text(encoding="utf-8"))
            restored_block = _extract_block(resolved.read_text(encoding="utf-8"))
            if restored_block:
                state.setdefault("files", {})[str(resolved)] = sha256_text(restored_block)
            else:
                state.setdefault("files", {}).pop(str(resolved), None)
            report["restored"].append({"path": str(resolved), "backup": bak.name})
        except OSError as exc:
            report["fail"].append({"path": target_str, "detail": str(exc)})

    if not report["fail"]:
        state["last_backup_batch"] = {}
    save_state(state)
    return report
