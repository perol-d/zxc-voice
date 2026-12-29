"""Safe multi-agent rule injector with symlink checks, SHA conflict guard, diffs, and rollback stack."""

import datetime as dt
import difflib
import hashlib
import os
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .axes import compile_markdown_block
from .config import atomic_write_text, effective_user, get_backup_dir, get_home, load_state, save_state

TAG_PATTERN = re.compile(r"<!-- ZXC-VOICE-PROFILE:START -->.*?<!-- ZXC-VOICE-PROFILE:END -->", re.DOTALL)
HEADER_PATTERN = re.compile(
    r"## (Communication Style & Telemetry|Стиль общения и телеметрия|Voice & Telemetry).*?(?=\n## |\Z)",
    re.DOTALL,
)
MAX_BACKUP_BATCHES = 10
MAX_BACKUP_FILES = 40


def get_agent_targets(home: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    base = (home or get_home()).resolve()
    pi_ext = base / ".pi" / "agent" / "extensions" / "zxc-voice.ts"
    pi_channel = "hot-swap (next turn)" if pi_ext.exists() else "static (new session)"
    return {
        "gemini": {"path": base / ".gemini" / "config" / "AGENTS.md", "channel": "static (new session)"},
        "codex": {"path": base / ".codex" / "AGENTS.md", "channel": "static (new session)"},
        "pi": {"path": base / ".pi" / "agent" / "AGENTS.md", "channel": pi_channel},
        "hermes": {"path": base / ".hermes" / "SOUL.md", "channel": "static (new session)"},
        "claude": {"path": base / ".claude" / "CLAUDE.md", "channel": "static (new session)"},
        "cursor": {"path": base / ".cursorrules", "channel": "static (new session)"},
        "warp": {"path": base / "AGENTS.md", "channel": "static (new session)"},
    }


def install_pi_extension(home: Optional[Path] = None) -> List[str]:
    """Install/symlink zxc-voice.ts hot-swap extension into Pi agent directories."""
    base = (home or get_home()).resolve()
    src = Path(__file__).resolve().parent.parent / "integrations" / "pi" / "zxc-voice.ts"
    if not src.is_file():
        raise FileNotFoundError(f"Pi extension source missing: {src}")

    installed: List[str] = []
    for rel in (".pi/agent/extensions", ".pi/agent-online/extensions"):
        parent = base / rel
        if rel == ".pi/agent-online/extensions" and not (base / ".pi" / "agent-online").is_dir():
            continue
        parent.mkdir(parents=True, exist_ok=True)
        dest = parent / "zxc-voice.ts"
        if dest.is_symlink() or dest.exists():
            if dest.is_symlink() and dest.resolve() == src.resolve():
                installed.append(f"{dest} (already linked)")
                continue
            dest.unlink()
        dest.symlink_to(src)
        installed.append(str(dest))
    return installed


TARGET_ALIASES = {"antigravity": "gemini", "grok": "warp"}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def resolve_safe_target(fpath: Path, home: Optional[Path] = None) -> Tuple[Optional[Path], Optional[str]]:
    base = (home or get_home()).resolve()
    if not fpath.exists() and not fpath.is_symlink():
        return None, "missing"
    try:
        resolved = fpath.resolve(strict=True)
    except OSError as exc:
        return None, f"unresolvable ({exc})"
    if not resolved.is_file():
        return None, "not a regular file"
    try:
        if not resolved.is_relative_to(base):
            return None, f"outside HOME ({resolved})"
    except ValueError:
        return None, f"outside HOME ({resolved})"
    return resolved, None


def detect_target_statuses() -> List[Tuple[str, bool]]:
    """Return (target_key, exists_safely) for compact TUI status strip."""
    home = get_home()
    out: List[Tuple[str, bool]] = []
    for key, spec in get_agent_targets(home).items():
        resolved, err = resolve_safe_target(spec["path"], home)
        out.append((key, resolved is not None and err is None))
    return out


def _backup_file(resolved_path: Path, home: Optional[Path] = None) -> Path:
    base = (home or get_home()).resolve()
    bdir = get_backup_dir()
    bdir.mkdir(parents=True, exist_ok=True)
    safe_name = str(resolved_path.relative_to(base)).replace(os.sep, "__")
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    bak_path = bdir / f"{safe_name}.{stamp}.bak"
    shutil.copy2(resolved_path, bak_path)
    _prune_backups(bdir)
    return bak_path


def _prune_backups(bdir: Path) -> None:
    try:
        files = sorted(bdir.glob("*.bak"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[MAX_BACKUP_FILES:]:
            old.unlink(missing_ok=True)
    except OSError:
        pass


def _extract_block(content: str) -> Optional[str]:
    m = TAG_PATTERN.search(content)
    return m.group(0) if m else None


def remove_managed_block(content: str) -> str:
    """Remove the managed zxc.V0ice block (used when Pi hot-swap extension owns the prompt)."""
    if not TAG_PATTERN.search(content):
        return content
    cleaned = TAG_PATTERN.sub("", content, count=1)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return (cleaned + "\n") if cleaned else ""


def replace_managed_block(content: str, block: str) -> str:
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
    version: str = "3.1.0",
) -> Dict[str, List[Dict[str, str]]]:
    home = get_home()
    targets = get_agent_targets(home)
    raw = (target or "all").lower().strip()
    norm = TARGET_ALIASES.get(raw, raw)
    if norm != "all" and norm not in targets:
        raise ValueError(f"Unknown target '{raw}'. Valid: all, {', '.join(targets.keys())}, {', '.join(TARGET_ALIASES.keys())}")

    keys = list(targets.keys()) if norm == "all" else [norm]
    block = compile_markdown_block(
        cfg["axes"],
        owner=effective_user(cfg),
        ui_lang=cfg.get("ui_lang", "en"),
        version=version,
        disclosure=cfg.get("disclosure", "on-demand"),
        layer_b_english=bool(cfg.get("layer_b_english", True)),
    )

    state = load_state()
    file_ledger: Dict[str, str] = state.setdefault("files", {})
    history: List[Dict[str, str]] = state.setdefault("backup_history", [])
    backup_batch: Dict[str, str] = {}

    report: Dict[str, List[Dict[str, str]]] = {
        "updated": [], "unchanged": [], "dry_run": [], "conflict": [], "skip": [], "fail": [],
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

        is_hot_swap = channel.startswith("hot-swap")
        new_content = remove_managed_block(content) if is_hot_swap else replace_managed_block(content, block)
        if new_content == content:
            if not is_hot_swap and str(resolved) not in file_ledger:
                file_ledger[str(resolved)] = sha256_text(block)
            elif is_hot_swap:
                file_ledger.pop(str(resolved), None)
            report["unchanged"].append({"key": key, "path": str(resolved), "detail": "managed by hot-swap" if is_hot_swap else "up to date", "channel": channel})
            continue

        existing_block = _extract_block(content)
        expected_sha = file_ledger.get(str(resolved))
        if not is_hot_swap and existing_block and expected_sha and sha256_text(existing_block) != expected_sha and not force:
            diff = unified_diff_text(content, new_content, resolved) if show_diff else ""
            report["conflict"].append({
                "key": key, "path": str(resolved),
                "detail": "managed block edited externally (use --force to overwrite)",
                "channel": channel, "diff": diff,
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
            if is_hot_swap:
                file_ledger.pop(str(resolved), None)
            else:
                file_ledger[str(resolved)] = sha256_text(block)
            backup_batch[str(resolved)] = str(bak_path)
            report["updated"].append({
                "key": key, "path": str(resolved), "detail": bak_path.name,
                "channel": "stripped static block (hot-swap active)" if is_hot_swap else channel, "diff": diff,
            })
        except OSError as exc:
            report["fail"].append({"key": key, "path": str(resolved), "detail": f"write error: {exc}", "channel": channel})

    if not dry_run:
        if backup_batch:
            history.append(backup_batch)
            state["backup_history"] = history[-MAX_BACKUP_BATCHES:]
        save_state(state)

    return report


def rollback_last() -> Dict[str, List[Dict[str, str]]]:
    home = get_home()
    state = load_state()
    history: List[Dict[str, str]] = state.get("backup_history", [])
    report: Dict[str, List[Dict[str, str]]] = {"restored": [], "fail": []}
    if not history:
        return report

    batch = history[-1]
    for target_str, bak_str in batch.items():
        resolved, err = resolve_safe_target(Path(target_str), home)
        if err or resolved is None:
            report["fail"].append({"path": target_str, "detail": err or "invalid target"})
            continue
        bak = Path(bak_str)
        if not bak.is_file():
            report["fail"].append({"path": target_str, "detail": f"backup missing: {bak}"})
            continue
        try:
            restored_text = bak.read_text(encoding="utf-8")
            atomic_write_text(resolved, restored_text)
            restored_block = _extract_block(restored_text)
            if restored_block:
                state.setdefault("files", {})[str(resolved)] = sha256_text(restored_block)
            else:
                state.setdefault("files", {}).pop(str(resolved), None)
            report["restored"].append({"path": str(resolved), "backup": bak.name})
        except OSError as exc:
            report["fail"].append({"path": target_str, "detail": str(exc)})

    if not report["fail"]:
        history.pop()
        state["backup_history"] = history
    save_state(state)
    return report
