"""CLI dispatcher for zxc.V0ice v3."""

import json
import os
import sys
from typing import Dict, List, Optional

from . import VERSION
from .axes import (
    AXIS_KEYS,
    AXIS_SPECS,
    PRESETS,
    SCENARIOS,
    clamp_axis,
    compile_system_prompt,
    detect_matching_preset,
    render_preview_sample,
)
from .clipboard import copy_to_clipboard
from .config import get_config_file, load_config, save_config
from .injector import inject_all, rollback_last
from .tui import run_tui


def _palette() -> Dict[str, str]:
    if os.environ.get("NO_COLOR") or not sys.stdout.isatty():
        return {k: "" for k in ("reset", "bold", "dim", "red", "crit", "white", "gray", "muted", "border", "ok", "amber")}
    esc = "\033["
    return {
        "reset": f"{esc}0m",
        "bold": f"{esc}1m",
        "dim": f"{esc}2m",
        "red": f"{esc}38;2;175;51;51m",
        "crit": f"{esc}38;2;240;84;88m",
        "white": f"{esc}38;2;242;242;242m",
        "gray": f"{esc}38;2;176;176;176m",
        "muted": f"{esc}38;2;142;142;142m",
        "border": f"{esc}38;2;61;61;61m",
        "ok": f"{esc}38;2;52;179;110m",
        "amber": f"{esc}38;2;224;160;36m",
    }


def _bar(val: int, width: int = 20) -> str:
    filled = max(0, min(width, int(round((val / 100.0) * width))))
    if os.environ.get("ZXC_VOICE_GLYPHS", "").lower() == "unicode":
        return "█" * filled + "░" * (width - filled)
    return "#" * filled + "." * (width - filled)


def render_status(cfg: Dict[str, object]) -> None:
    c = _palette()
    axes: Dict[str, int] = cfg["axes"]  # type: ignore[assignment]
    preset = detect_matching_preset(axes).upper()
    print(f"{c['red']}┌──[ zxc.V0ice v{VERSION} // CROSS-AI EQUALIZER ]────────────────────┐{c['reset']}")
    print(f"{c['border']}│{c['reset']} {c['white']}PRESET:{c['reset']}   {c['ok']}{c['bold']}{preset}{c['reset']}  {c['muted']}user={cfg.get('user')}  ui_lang={cfg.get('ui_lang')}{c['reset']}")
    print(f"{c['border']}│{c['reset']} {c['muted']}────────────────────────────────────────────────────────────────{c['reset']}")
    for spec in AXIS_SPECS:
        k = spec["key"]
        v = axes[k]
        print(f"{c['border']}│{c['reset']} {c['white']}{spec['label']:<10s}{c['reset']} {c['ok']}[{_bar(v)}]{c['reset']} {c['white']}{v:3d}{c['reset']}  {c['muted']}{spec['low']} <-> {spec['high']}{c['reset']}")
    print(f"{c['border']}│{c['reset']} {c['muted']}────────────────────────────────────────────────────────────────{c['reset']}")
    print(f"{c['border']}│{c['reset']} {c['white']}LAYER B:{c['reset']}  {'100% Technical English' if cfg.get('layer_b_english') else 'relaxed'}  {c['muted']}disclosure={cfg.get('disclosure')}{c['reset']}")
    print(f"{c['border']}│{c['reset']} {c['white']}CONFIG:{c['reset']}   {c['muted']}{get_config_file()}{c['reset']}")
    print(f"{c['red']}└──────────────────────────────────────────────────────────────────┘{c['reset']}")


def _resolve_axes_for_mode(cfg: Dict[str, object], mode: Optional[str]) -> Dict[str, int]:
    if mode is None:
        return dict(cfg["axes"])  # type: ignore[arg-type]
    cleaned = mode.lower().strip()
    if cleaned not in PRESETS:
        raise ValueError(f"Unknown preset '{mode}'. Valid: {', '.join(PRESETS.keys())}")
    return dict(PRESETS[cleaned]["axes"])  # type: ignore[arg-type]


def _print_help() -> None:
    print(
        f"""zxc.V0ice {VERSION} — Cross-AI voice & telemetry equalizer

Usage:
  zxc.V0ice                       Show active profile and 0-100 equalizer bars
  zxc.V0ice tui                   Open interactive curses slider TUI
  zxc.V0ice status                Show active profile and axes
  zxc.V0ice set <preset>          Switch preset ({', '.join(PRESETS.keys())})
  zxc.V0ice preset [list|<name>]  List presets or apply one
  zxc.V0ice toggle                Toggle between normal and caveman
  zxc.V0ice axis <name> <0-100>   Set one style axis ({', '.join(AXIS_KEYS)})
  zxc.V0ice user <name>           Set owner name used in UI-path/target rules
  zxc.V0ice ui-lang <en|ru>       Set UI-path language on owner's devices
  zxc.V0ice preview [preset] [--scenario all|bugfix|decision|explain|ui_path]
                                  Print sample reply(ies) for current/chosen preset
  zxc.V0ice disclosure <on-demand|always|off>
                                  Configure Line 1 [CONSULT]/[SKILL] badges
  zxc.V0ice prompt [preset]       Print compiled directive to stdout
  zxc.V0ice clip [preset]         Copy compiled directive to clipboard
  zxc.V0ice inject [target] [-n] [--diff] [--force]
                                  Inject block into agent config files
  zxc.V0ice rollback              Restore backups from the last inject batch
  zxc.V0ice json                  Print active config JSON
  zxc.V0ice version               Print version"""
    )


def dispatch(args: List[str]) -> int:
    c = _palette()
    if not args or args[0] in ("status", "info"):
        render_status(load_config())
        return 0

    sub = args[0].lower().strip()
    if sub in ("-h", "--help", "help"):
        _print_help()
        return 0
    if sub in ("-v", "--version", "version"):
        print(f"zxc.V0ice {VERSION}")
        return 0

    if sub == "tui":
        return run_tui(load_config(), VERSION)

    if sub == "json":
        print(json.dumps(load_config(), indent=2, ensure_ascii=False))
        return 0

    if sub in ("set", "preset") or sub in PRESETS:
        if sub == "preset" and (len(args) < 2 or args[1].lower() == "list"):
            for name, spec in PRESETS.items():
                axes_str = " ".join(f"{k}:{v}" for k, v in spec["axes"].items())  # type: ignore[union-attr]
                print(f"{c['white']}{name:<10s}{c['reset']} {c['muted']}{spec['desc']}{c['reset']}\n           {c['gray']}{axes_str}{c['reset']}")
            return 0
        target_preset = sub if sub in PRESETS else (args[1].lower().strip() if len(args) > 1 and args[1].strip() else "")
        if target_preset not in PRESETS:
            print(f"{c['red']}[FAIL] Invalid preset '{target_preset}'. Valid: {', '.join(PRESETS.keys())}{c['reset']}")
            return 1
        cfg = load_config()
        cfg["axes"] = dict(PRESETS[target_preset]["axes"])  # type: ignore[arg-type]
        cfg["preset"] = target_preset
        save_config(cfg)
        print(f"{c['ok']}[ OK ] zxc.V0ice PRESET -> {target_preset.upper()}{c['reset']}")
        return 0

    if sub == "toggle":
        cfg = load_config()
        cur = detect_matching_preset(cfg["axes"])  # type: ignore[arg-type]
        nxt = "caveman" if cur == "normal" else "normal"
        cfg["axes"] = dict(PRESETS[nxt]["axes"])  # type: ignore[arg-type]
        cfg["preset"] = nxt
        save_config(cfg)
        print(f"{c['ok']}[ OK ] zxc.V0ice TOGGLED -> {nxt.upper()}{c['reset']}")
        return 0

    if sub == "axis":
        if len(args) < 3:
            print(f"{c['red']}[FAIL] Usage: zxc.V0ice axis <{'|'.join(AXIS_KEYS)}> <0-100>{c['reset']}")
            return 1
        key = args[1].lower().strip()
        if key not in AXIS_KEYS:
            print(f"{c['red']}[FAIL] Unknown axis '{key}'. Valid: {', '.join(AXIS_KEYS)}{c['reset']}")
            return 1
        try:
            raw_num = float(args[2])
            val = clamp_axis(raw_num, key)
        except ValueError as exc:
            print(f"{c['red']}[FAIL] {exc}{c['reset']}")
            return 1
        cfg = load_config()
        axes = dict(cfg["axes"])  # type: ignore[arg-type]
        axes[key] = val
        cfg["axes"] = axes
        cfg["preset"] = detect_matching_preset(axes)
        save_config(cfg)
        print(f"{c['ok']}[ OK ] {key.upper()} -> {val}/100  [{_bar(val)}]  preset={cfg['preset'].upper()}{c['reset']}")
        return 0

    if sub == "user":
        if len(args) < 2 or not args[1].strip():
            print(f"{c['red']}[FAIL] Usage: zxc.V0ice user <name>{c['reset']}")
            return 1
        cfg = load_config()
        cfg["user"] = args[1].strip()
        save_config(cfg)
        print(f"{c['ok']}[ OK ] USER -> {cfg['user']}{c['reset']}")
        return 0

    if sub == "ui-lang":
        if len(args) < 2 or args[1].lower().strip() not in ("en", "ru"):
            print(f"{c['red']}[FAIL] Usage: zxc.V0ice ui-lang <en|ru>{c['reset']}")
            return 1
        cfg = load_config()
        cfg["ui_lang"] = args[1].lower().strip()
        save_config(cfg)
        print(f"{c['ok']}[ OK ] UI_LANG -> {cfg['ui_lang']}{c['reset']}")
        return 0

    if sub == "disclosure":
        if len(args) < 2 or args[1].lower().strip() not in ("on-demand", "always", "off"):
            print(f"{c['red']}[FAIL] Usage: zxc.V0ice disclosure <on-demand|always|off>{c['reset']}")
            return 1
        cfg = load_config()
        cfg["disclosure"] = args[1].lower().strip()
        save_config(cfg)
        print(f"{c['ok']}[ OK ] DISCLOSURE -> {cfg['disclosure']}{c['reset']}")
        return 0

    if sub == "preview":
        rest = args[1:]
        scenario = "all"
        if "--scenario" in rest:
            sidx = rest.index("--scenario")
            if sidx + 1 >= len(rest) or rest[sidx + 1] not in SCENARIOS:
                print(f"{c['red']}[FAIL] Invalid scenario. Valid: {', '.join(SCENARIOS)}{c['reset']}")
                return 1
            scenario = rest[sidx + 1]
            rest = rest[:sidx] + rest[sidx + 2:]
        arg = None
        if rest:
            if not rest[0].strip():
                print(f"{c['red']}[FAIL] Empty preset argument.{c['reset']}")
                return 1
            arg = rest[0]
        cfg = load_config()
        try:
            axes = _resolve_axes_for_mode(cfg, arg)
        except ValueError as exc:
            print(f"{c['red']}[FAIL] {exc}{c['reset']}")
            return 1
        print(render_preview_sample(axes, scenario=scenario, ui_lang=str(cfg.get("ui_lang", "en"))))
        return 0

    if sub in ("prompt", "raw", "dump"):
        arg = None
        if len(args) > 1:
            if not args[1].strip():
                print(f"{c['red']}[FAIL] Empty preset argument.{c['reset']}")
                return 1
            arg = args[1]
        cfg = load_config()
        try:
            axes = _resolve_axes_for_mode(cfg, arg)
        except ValueError as exc:
            print(f"{c['red']}[FAIL] {exc}{c['reset']}")
            return 1
        print(compile_system_prompt(
            axes,
            owner=str(cfg.get("user", "User")),
            ui_lang=str(cfg.get("ui_lang", "en")),
            version=VERSION,
            disclosure=str(cfg.get("disclosure", "on-demand")),
            layer_b_english=bool(cfg.get("layer_b_english", True)),
        ))
        return 0

    if sub in ("clip", "copy"):
        arg = None
        if len(args) > 1:
            if not args[1].strip():
                print(f"{c['red']}[FAIL] Empty preset argument.{c['reset']}")
                return 1
            arg = args[1]
        cfg = load_config()
        try:
            axes = _resolve_axes_for_mode(cfg, arg)
        except ValueError as exc:
            print(f"{c['red']}[FAIL] {exc}{c['reset']}")
            return 1
        text = compile_system_prompt(
            axes,
            owner=str(cfg.get("user", "User")),
            ui_lang=str(cfg.get("ui_lang", "en")),
            version=VERSION,
            disclosure=str(cfg.get("disclosure", "on-demand")),
            layer_b_english=bool(cfg.get("layer_b_english", True)),
        )
        ok, info = copy_to_clipboard(text)
        if ok:
            print(f"{c['ok']}[ OK ] COPIED ({detect_matching_preset(axes).upper()}) via {info}{c['reset']}")
            return 0
        print(f"{c['red']}[FAIL] Clipboard copy failed: {info}{c['reset']}")
        return 1

    if sub in ("inject", "sync"):
        rest = args[1:]
        dry_run = "--dry-run" in rest or "-n" in rest
        show_diff = "--diff" in rest
        force = "--force" in rest
        flags = {"--dry-run", "-n", "--diff", "--force"}
        positional = [a for a in rest if a not in flags]
        target = positional[0] if positional else "all"
        cfg = load_config()
        try:
            rep = inject_all(cfg, target=target, dry_run=dry_run, show_diff=show_diff, force=force, version=VERSION)
        except ValueError as exc:
            print(f"{c['red']}[FAIL] {exc}{c['reset']}")
            return 1

        label = "DRY-RUN" if dry_run else "INJECT"
        preset = detect_matching_preset(cfg["axes"]).upper()  # type: ignore[arg-type]
        if rep["updated"] or rep["unchanged"] or rep["dry_run"]:
            print(f"{c['ok']}[ OK ] {label} zxc.V0ice v{VERSION} ({preset}):{c['reset']}")
            for item in rep["updated"]:
                print(f"  {c['white']}• [{item['key']}] updated {item['path']} ({item['channel']}){c['reset']}")
                if item.get("diff"):
                    print(item["diff"], end="")
            for item in rep["unchanged"]:
                print(f"  {c['muted']}• [{item['key']}] unchanged {item['path']}{c['reset']}")
            for item in rep["dry_run"]:
                print(f"  {c['amber']}• [{item['key']}] would update {item['path']} ({item['channel']}){c['reset']}")
                if item.get("diff"):
                    print(item["diff"], end="")
        if rep["conflict"]:
            for item in rep["conflict"]:
                print(f"{c['amber']}[WARN] [{item['key']}] CONFLICT {item['path']}: {item['detail']}{c['reset']}")
                if item.get("diff"):
                    print(item["diff"], end="")
        if rep["skip"]:
            print(f"{c['muted']}[SKIP] {', '.join(i['key'] for i in rep['skip'])}{c['reset']}")
        if rep["fail"]:
            for item in rep["fail"]:
                print(f"{c['red']}[FAIL] [{item['key']}] {item['path']}: {item['detail']}{c['reset']}")
            return 1
        if rep["conflict"]:
            return 2
        if target.lower() != "all" and rep["skip"] and not (rep["updated"] or rep["unchanged"] or rep["dry_run"]):
            print(f"{c['amber']}[WARN] Target '{target}' config not found.{c['reset']}")
            return 1
        return 0

    if sub == "rollback":
        rep = rollback_last()
        if not rep["restored"] and not rep["fail"]:
            print(f"{c['muted']}[SKIP] No backup batch available to roll back.{c['reset']}")
            return 0
        for item in rep["restored"]:
            print(f"{c['ok']}[ OK ] restored {item['path']} <- {item['backup']}{c['reset']}")
        for item in rep["fail"]:
            print(f"{c['red']}[FAIL] {item['path']}: {item['detail']}{c['reset']}")
        return 1 if rep["fail"] else 0

    print(f"{c['red']}[FAIL] Unknown command '{sub}'. Run 'zxc.V0ice --help'.{c['reset']}")
    return 1


def main() -> int:
    try:
        return dispatch(sys.argv[1:])
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        sys.stderr.write(f"[FAIL] Unexpected error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
