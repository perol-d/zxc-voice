"""Pure-stdlib curses equalizer TUI for zxc.V0ice v3 (0-100 axes)."""

import curses
import sys
from typing import Any, Dict, List

from .axes import AXIS_KEYS, AXIS_SPECS, PRESETS, compile_markdown_block, detect_matching_preset, render_preview_sample
from .config import save_config
from .injector import inject_all


def _bar(value: int, width: int = 24) -> str:
    filled = int(round((value / 100.0) * width))
    filled = max(0, min(width, filled))
    return "█" * filled + "░" * (width - filled)


def _safe_add(win: Any, y: int, x: int, text: str, attr: int = 0) -> None:
    max_y, max_x = win.getmaxyx()
    if y < 0 or y >= max_y or x >= max_x:
        return
    clipped = text[: max(0, max_x - x - 1)]
    try:
        win.addstr(y, x, clipped, attr)
    except curses.error:
        pass


def _init_colors() -> Dict[str, int]:
    pairs = {
        "crimson": 0,
        "ok": 0,
        "amber": 0,
        "muted": 0,
        "text": 0,
    }
    if not curses.has_colors():
        return pairs
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_RED, -1)
    curses.init_pair(2, curses.COLOR_GREEN, -1)
    curses.init_pair(3, curses.COLOR_YELLOW, -1)
    curses.init_pair(4, curses.COLOR_WHITE, -1)
    pairs["crimson"] = curses.color_pair(1) | curses.A_BOLD
    pairs["ok"] = curses.color_pair(2) | curses.A_BOLD
    pairs["amber"] = curses.color_pair(3)
    pairs["muted"] = curses.A_DIM
    pairs["text"] = curses.color_pair(4)
    return pairs


def _tui_loop(stdscr: Any, cfg: Dict[str, Any], version: str) -> str:
    curses.curs_set(0)
    stdscr.keypad(True)
    colors = _init_colors()

    axes: Dict[str, int] = dict(cfg["axes"])
    preset_names: List[str] = list(PRESETS.keys())
    selected = 0
    show_compiled = False
    status_msg = "READY — adjust sliders, Enter to save & inject"
    status_attr = colors["muted"]

    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()
        preset_label = detect_matching_preset(axes).upper()

        header = f"zxc.V0ice v{version} // EQUALIZER  [{preset_label}]  user:{cfg.get('user', 'User')}"
        _safe_add(stdscr, 0, 1, header, colors["crimson"])
        _safe_add(stdscr, 1, 1, "─" * max(10, min(78, max_x - 3)), colors["muted"])

        y = 3
        for idx, spec in enumerate(AXIS_SPECS):
            key = spec["key"]
            val = axes[key]
            is_sel = idx == selected
            pointer = "▸" if is_sel else " "
            label = f"{pointer} {spec['label']:<10s}"
            bar = _bar(val, width=24)
            range_hint = f"{spec['low']} <-> {spec['high']}"
            row_attr = colors["crimson"] if is_sel else colors["text"]
            _safe_add(stdscr, y, 1, label, row_attr)
            _safe_add(stdscr, y, 14, f"[{bar}]", colors["ok"] if is_sel else colors["muted"])
            _safe_add(stdscr, y, 41, f"{val:3d}", row_attr)
            _safe_add(stdscr, y, 46, range_hint, colors["muted"])
            y += 1

        y += 1
        _safe_add(stdscr, y, 1, "─" * max(10, min(78, max_x - 3)), colors["muted"])
        y += 1

        if show_compiled:
            _safe_add(stdscr, y, 1, "COMPILED RULE PREVIEW (press v for sample reply):", colors["amber"])
            y += 1
            compiled = compile_markdown_block(
                axes,
                owner=cfg.get("user", "User"),
                ui_lang=cfg.get("ui_lang", "en"),
                version=version,
                disclosure=cfg.get("disclosure", "on-demand"),
                layer_b_english=bool(cfg.get("layer_b_english", True)),
            )
            for line in compiled.splitlines():
                if y >= max_y - 3:
                    break
                _safe_add(stdscr, y, 2, line, colors["text"])
                y += 1
        else:
            _safe_add(stdscr, y, 1, "LIVE REPLY SAMPLE (press v for compiled rule):", colors["amber"])
            y += 1
            sample = render_preview_sample(axes)
            for line in sample.splitlines():
                if y >= max_y - 3:
                    break
                _safe_add(stdscr, y, 2, line, colors["text"])
                y += 1

        controls = "[↑/↓] AXIS  [←/→] ±5  [+/-] ±10  [P] PRESET  [V] VIEW  [W] SAVE  [ENTER] APPLY  [Q] QUIT"
        _safe_add(stdscr, max_y - 2, 1, controls, colors["muted"])
        _safe_add(stdscr, max_y - 1, 1, status_msg, status_attr)
        stdscr.refresh()

        ch = stdscr.getch()
        if ch in (ord("q"), ord("Q"), 27):
            return "quit"
        if ch in (curses.KEY_UP, ord("k"), ord("K")):
            selected = (selected - 1) % len(AXIS_KEYS)
        elif ch in (curses.KEY_DOWN, ord("j"), ord("J")):
            selected = (selected + 1) % len(AXIS_KEYS)
        elif ch in (curses.KEY_LEFT, ord("h"), ord("H")):
            k = AXIS_KEYS[selected]
            axes[k] = max(0, axes[k] - 5)
            status_msg = f"{k.upper()} -> {axes[k]}"
            status_attr = colors["text"]
        elif ch in (curses.KEY_RIGHT, ord("l"), ord("L")):
            k = AXIS_KEYS[selected]
            axes[k] = min(100, axes[k] + 5)
            status_msg = f"{k.upper()} -> {axes[k]}"
            status_attr = colors["text"]
        elif ch in (ord("-"), ord("[")):
            k = AXIS_KEYS[selected]
            axes[k] = max(0, axes[k] - 10)
            status_msg = f"{k.upper()} -> {axes[k]}"
            status_attr = colors["text"]
        elif ch in (ord("+"), ord("="), ord("]")):
            k = AXIS_KEYS[selected]
            axes[k] = min(100, axes[k] + 10)
            status_msg = f"{k.upper()} -> {axes[k]}"
            status_attr = colors["text"]
        elif ch in (ord("p"), ord("P")):
            cur = detect_matching_preset(axes)
            nxt_idx = (preset_names.index(cur) + 1) % len(preset_names) if cur in preset_names else 0
            nxt = preset_names[nxt_idx]
            axes = dict(PRESETS[nxt]["axes"])  # type: ignore[arg-type]
            status_msg = f"PRESET -> {nxt.upper()}: {PRESETS[nxt]['desc']}"
            status_attr = colors["amber"]
        elif ch in (ord("v"), ord("V")):
            show_compiled = not show_compiled
        elif ch in (ord("w"), ord("W")):
            cfg["axes"] = dict(axes)
            cfg["preset"] = detect_matching_preset(axes)
            save_config(cfg)
            status_msg = f"[ OK ] SAVED ({cfg['preset'].upper()})"
            status_attr = colors["ok"]
        elif ch in (curses.KEY_ENTER, 10, 13, ord("s"), ord("S")):
            cfg["axes"] = dict(axes)
            cfg["preset"] = detect_matching_preset(axes)
            save_config(cfg)
            rep = inject_all(cfg, target="all", version=version)
            n_upd = len(rep["updated"])
            n_unc = len(rep["unchanged"])
            n_conf = len(rep["conflict"])
            n_fail = len(rep["fail"])
            if n_conf or n_fail:
                status_msg = f"[WARN] saved; updated={n_upd} conflict={n_conf} fail={n_fail} (run inject --diff)"
                status_attr = colors["amber"]
            else:
                status_msg = f"[ OK ] applied ({cfg['preset'].upper()}): updated={n_upd} unchanged={n_unc}"
                status_attr = colors["ok"]


def run_tui(cfg: Dict[str, Any], version: str) -> int:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        sys.stderr.write("[FAIL] TUI requires an interactive TTY. Use 'zxc.V0ice status' or 'axis <name> <0-100>'.\n")
        return 1
    curses.wrapper(lambda stdscr: _tui_loop(stdscr, cfg, version))
    return 0
