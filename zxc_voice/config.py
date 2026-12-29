"""XDG/env-aware config, legacy migration, atomic writes, and state ledger."""

import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

from .axes import PRESETS, detect_matching_preset, normalize_axes

LEGACY_CONFIG_PATH = Path.home() / ".config" / "perol" / "voice.json"


def get_home() -> Path:
    return Path.home().resolve()


def get_config_dir() -> Path:
    override = os.environ.get("ZXC_VOICE_HOME", "").strip()
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg:
        return Path(xdg).expanduser() / "zxc-voice"
    return get_home() / ".config" / "zxc-voice"


def get_config_file() -> Path:
    override = os.environ.get("ZXC_VOICE_CONFIG", "").strip()
    if override:
        return Path(override).expanduser()
    return get_config_dir() / "config.json"


def get_state_file() -> Path:
    return get_config_dir() / "state.json"


def get_backup_dir() -> Path:
    return get_config_dir() / "backups"


def atomic_write_text(path: Path, content: str) -> None:
    """Atomically write UTF-8 text via temp file in same dir + fsync + os.replace.

    Refuses to target a raw symlink directly (callers must resolve valid HOME-internal
    symlinks first via resolve_safe_target).
    """
    if path.is_symlink():
        raise RuntimeError(f"Refusing to overwrite symlink directly: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    orig_mode = path.stat().st_mode & 0o777 if path.exists() else None

    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        if orig_mode is not None:
            os.chmod(tmp_path, orig_mode)
        if path.is_symlink():
            raise RuntimeError(f"Target became a symlink during write: {path}")
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def default_config() -> Dict[str, Any]:
    env_user = os.environ.get("ZXC_VOICE_USER", "").strip()
    fallback_user = env_user or os.environ.get("USER", "").strip() or "User"
    return {
        "schema": 3,
        "user": fallback_user,
        "ui_lang": "en",
        "preset": "normal",
        "axes": dict(PRESETS["normal"]["axes"]),  # type: ignore[arg-type]
        "disclosure": "on-demand",
        "layer_b_english": True,
        "updated_at": dt.datetime.now().astimezone().isoformat(),
    }


def _migrate_legacy(data: Dict[str, Any]) -> Dict[str, Any]:
    base = default_config()
    raw_mode = str(data.get("mode", "normal")).lower().strip()
    preset = raw_mode if raw_mode in PRESETS else "normal"
    base["preset"] = preset
    base["axes"] = dict(PRESETS[preset]["axes"])  # type: ignore[arg-type]
    if isinstance(data.get("user"), str) and data["user"].strip():
        base["user"] = data["user"].strip()
    if data.get("ui_lang") in ("en", "ru"):
        base["ui_lang"] = data["ui_lang"]
    if isinstance(data.get("telemetry_layer_b"), bool):
        base["layer_b_english"] = data["telemetry_layer_b"]
    reserved = {"mode", "name", "sentence_limit", "format", "caveman", "ponytail", "ban_ascii_boxes", "telemetry_layer_b", "desc", "updated_at"}
    for k, v in data.items():
        if k not in reserved and k not in base:
            base[k] = v
    return base


def _validate_config(data: Dict[str, Any]) -> Dict[str, Any]:
    cfg = default_config()
    if isinstance(data.get("user"), str) and data["user"].strip():
        cfg["user"] = data["user"].strip()
    env_user = os.environ.get("ZXC_VOICE_USER", "").strip()
    if env_user:
        cfg["user"] = env_user

    if data.get("ui_lang") in ("en", "ru"):
        cfg["ui_lang"] = data["ui_lang"]
    if data.get("disclosure") in ("on-demand", "always", "off"):
        cfg["disclosure"] = data["disclosure"]
    if isinstance(data.get("layer_b_english"), bool):
        cfg["layer_b_english"] = data["layer_b_english"]

    raw_preset = str(data.get("preset", "normal")).lower().strip()
    fallback_preset = raw_preset if raw_preset in PRESETS else "normal"
    axes = normalize_axes(data.get("axes"), fallback_preset=fallback_preset)
    cfg["axes"] = axes
    cfg["preset"] = detect_matching_preset(axes)

    if isinstance(data.get("updated_at"), str):
        cfg["updated_at"] = data["updated_at"]

    for k, v in data.items():
        if k not in cfg:
            cfg[k] = v
    return cfg


def load_config(strict: bool = False) -> Dict[str, Any]:
    cfg_file = get_config_file()
    source: Optional[Path] = None
    if cfg_file.is_file():
        source = cfg_file
    elif not os.environ.get("ZXC_VOICE_CONFIG") and LEGACY_CONFIG_PATH.is_file():
        if get_config_dir() == get_home() / ".config" / "zxc-voice":
            source = LEGACY_CONFIG_PATH

    if source is None:
        return default_config()

    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        msg = f"Failed to read {source}: {exc}"
        if strict:
            raise RuntimeError(msg) from exc
        sys.stderr.write(f"[WARN] {msg}; using defaults\n")
        return default_config()

    if not isinstance(raw, dict):
        msg = f"Config {source} must be a JSON object"
        if strict:
            raise RuntimeError(msg)
        sys.stderr.write(f"[WARN] {msg}; using defaults\n")
        return default_config()

    if raw.get("schema") != 3 and "axes" not in raw:
        return _validate_config(_migrate_legacy(raw))
    return _validate_config(raw)


def save_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    clean = _validate_config(cfg)
    clean["schema"] = 3
    clean["updated_at"] = dt.datetime.now().astimezone().isoformat()
    atomic_write_text(get_config_file(), json.dumps(clean, indent=2, ensure_ascii=False) + "\n")
    return clean


def load_state() -> Dict[str, Any]:
    state_file = get_state_file()
    if not state_file.is_file():
        return {"files": {}, "backup_history": []}
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("files", {})
            if "backup_history" not in data:
                legacy = data.pop("last_backup_batch", None)
                data["backup_history"] = [legacy] if isinstance(legacy, dict) and legacy else []
            return data
    except (OSError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"[WARN] Unreadable state file {state_file}: {exc}\n")
    return {"files": {}, "backup_history": []}


def save_state(state: Dict[str, Any]) -> None:
    atomic_write_text(get_state_file(), json.dumps(state, indent=2, ensure_ascii=False) + "\n")
