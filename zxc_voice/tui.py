"""Pure-stdlib curses equalizer TUI for zxc.V0ice v3.1 (0-100 axes, safe ASCII bars)."""

import curses
import locale
import os
import sys
import textwrap
from typing import Any, Dict, List, Tuple

from .axes import (
    AXIS_KEYS,
    AXIS_SPECS,
    GENERIC_SLOP_SAMPLE,
    PRESETS,
    SCENARIOS,
    axis_rule,
    band,
    compile_markdown_block,
    detect_matching_preset,
    render_preview_sample,
)
from .config import all_presets, save_config
from .injector import detect_target_statuses, inject_all
from .live_test import run_live_test

DISCLOSURE_MODES: Tuple[str, ...] = ("on-demand", "always", "off")


def _glyphs() -> Tuple[str, str, str, str]:
    """Return (fill, empty, hline, pointer). Pure ASCII by default avoids BSD ncurses diamond glitches."""
    if os.environ.get("ZXC_VOICE_GLYPHS", "").lower() == "unicode":
        return ("█", "░", "─", "▸")
    return ("#", ".", "-", ">")


def _bar(value: int, fill: str, empty: str, width: int = 24) -> str:
    filled = max(0, min(width, int(round((value / 100.0) * width))))
    return fill * filled + empty * (width - filled)


def _safe_add(win: Any, y: int, x: int, text: str, attr: int = 0) -> None:
    max_y, max_x = win.getmaxyx()
    if y < 0 or y >= max_y or x >= max_x:
        return
    clipped = text[: max(0, max_x - x - 1)]
    try:
        win.addstr(y, x, clipped, attr)
    except curses.error:
        pass


def _wrap_lines(text: str, width: int) -> List[str]:
    out: List[str] = []
    w = max(20, width)
    for raw in text.splitlines():
        if not raw.strip():
            out.append("")
            continue
        out.extend(textwrap.wrap(raw, width=w, replace_whitespace=False) or [""])
    return out


def _init_colors() -> Dict[str, int]:
    pairs = {"crimson": 0, "ok": 0, "amber": 0, "muted": 0, "text": 0}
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
    fill_ch, empty_ch, hline_ch, ptr_ch = _glyphs()

    saved_axes: Dict[str, int] = dict(cfg["axes"])
    axes: Dict[str, int] = dict(cfg["axes"])
    ui_lang = str(cfg.get("ui_lang", "en"))
    disclosure = str(cfg.get("disclosure", "on-demand"))
    saved_ui_lang = ui_lang
    saved_disclosure = disclosure

    presets_map = all_presets(cfg)
    preset_names = list(presets_map.keys())
    selected = 0
    scenario_idx = 0  # "all" by default so screen fills with live comparisons
    view_mode = "sample"  # "sample" | "compiled" | "diff" | "slop" | "live"
    live_cache: List[str] = []
    target_statuses = detect_target_statuses()
    status_msg = "READY — adjust sliders, Enter to save & inject"
    status_attr = colors["muted"]

    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()
        inner_w = max(24, min(92, max_x - 4))
        preset_label = detect_matching_preset(axes, cfg.get("custom_presets")).upper()
        is_dirty = axes != saved_axes or ui_lang != saved_ui_lang or disclosure != saved_disclosure
        dirty_tag = " [MODIFIED *]" if is_dirty else ""

        header = f"zxc.V0ice v{version} // EQUALIZER  [{preset_label}]{dirty_tag}  user:{cfg.get('user', 'User')}  ui:{ui_lang.upper()}  badges:{disclosure}"
        _safe_add(stdscr, 0, 1, header, colors["crimson"])
        _safe_add(stdscr, 1, 1, hline_ch * inner_w, colors["muted"])

        # Sliders block
        y = 2
        for idx, spec in enumerate(AXIS_SPECS):
            key = spec["key"]
            val = axes[key]
            is_sel = idx == selected
            pointer = ptr_ch if is_sel else " "
            b_tag = band(val).upper()
            row_attr = colors["crimson"] if is_sel else colors["text"]
            bar_attr = colors["ok"] if is_sel else colors["muted"]
            _safe_add(stdscr, y, 1, f"{pointer} {spec['label']:<10s}", row_attr)
            _safe_add(stdscr, y, 14, f"[{_bar(val, fill_ch, empty_ch)}]", bar_attr)
            _safe_add(stdscr, y, 41, f"{val:3d} [{b_tag:<4s}]", row_attr)
            _safe_add(stdscr, y, 53, f"{spec['low']} <-> {spec['high']}", colors["muted"])
            y += 1

        # Active axis live rule readout
        cur_spec = AXIS_SPECS[selected]
        cur_key = cur_spec["key"]
        y += 1
        _safe_add(stdscr, y, 1, f"RULE ({cur_key.upper()}={axes[cur_key]}):", colors["amber"])
        y += 1
        for line in _wrap_lines(axis_rule(cur_key, axes[cur_key]), inner_w - 2)[:2]:
            _safe_add(stdscr, y, 3, line, colors["text"])
            y += 1

        _safe_add(stdscr, y, 1, hline_ch * inner_w, colors["muted"])
        y += 1

        # Preview / Compiled / Diff / Slop area
        footer_y = max(y + 2, max_y - 4)
        body_limit = footer_y - 1

        if view_mode == "compiled":
            _safe_add(stdscr, y, 1, "COMPILED RULE BLOCK  (press [V] for sample)", colors["amber"])
            y += 1
            text = compile_markdown_block(
                axes, owner=str(cfg.get("user", "User")), ui_lang=ui_lang,
                version=version, disclosure=disclosure, layer_b_english=bool(cfg.get("layer_b_english", True)),
            )
            for line in _wrap_lines(text, inner_w - 2):
                if y >= body_limit:
                    break
                _safe_add(stdscr, y, 2, line, colors["text"])
                y += 1
        elif view_mode == "diff":
            _safe_add(stdscr, y, 1, "DRY-RUN DIFF PREVIEW  (press [V] for sample)", colors["amber"])
            y += 1
            preview_cfg = {**cfg, "axes": dict(axes), "ui_lang": ui_lang, "disclosure": disclosure}
            rep = inject_all(preview_cfg, target="all", dry_run=True, show_diff=True, version=version)
            diff_lines: List[str] = []
            for item in rep["dry_run"] + rep["conflict"]:
                diff_lines.append(f"== {item['key']} ({item['detail']}) ==")
                diff_lines.extend(item.get("diff", "").splitlines()[:10])
            if not diff_lines:
                diff_lines = ["No changes — all detected agent configs already match."]
            for line in diff_lines:
                if y >= body_limit:
                    break
                attr = colors["ok"] if line.startswith("+") and not line.startswith("+++") else (
                    colors["crimson"] if line.startswith("-") and not line.startswith("---") else colors["muted"]
                )
                _safe_add(stdscr, y, 2, line, attr)
                y += 1
        elif view_mode == "slop":
            _safe_add(stdscr, y, 1, "CONTRAST: GENERIC LLM SLOP  vs  YOUR VOICE", colors["amber"])
            y += 1
            _safe_add(stdscr, y, 2, "BANNED SLOP:", colors["crimson"])
            y += 1
            for line in _wrap_lines(GENERIC_SLOP_SAMPLE, inner_w - 4):
                if y >= body_limit:
                    break
                _safe_add(stdscr, y, 4, line, colors["muted"])
                y += 1
            y += 1
            if y < body_limit:
                _safe_add(stdscr, y, 2, "YOUR VOICE:", colors["ok"])
                y += 1
                for line in _wrap_lines(render_preview_sample(axes, "bugfix", ui_lang), inner_w - 4):
                    if y >= body_limit:
                        break
                    _safe_add(stdscr, y, 4, line, colors["text"])
                    y += 1
        elif view_mode == "live":
            _safe_add(stdscr, y, 1, "LIVE MODEL TEST  ([R] re-run, [V] sample)", colors["amber"])
            y += 1
            for line in live_cache:
                if y >= body_limit:
                    break
                attr = colors["crimson"] if line.startswith("[FAIL]") else (colors["ok"] if line.startswith("[ OK ]") else colors["text"])
                _safe_add(stdscr, y, 2, line, attr)
                y += 1
        else:
            scen = SCENARIOS[scenario_idx]
            _safe_add(stdscr, y, 1, f"LIVE REPLY SAMPLES  [scenario: {scen.upper()}]  ([T] cycle, [G] vs slop)", colors["amber"])
            y += 1
            for line in _wrap_lines(render_preview_sample(axes, scen, ui_lang), inner_w - 2):
                if y >= body_limit:
                    break
                attr = colors["ok"] if line.startswith("[") else colors["text"]
                _safe_add(stdscr, y, 2, line, attr)
                y += 1

        # Target status + wrapped keybar (fits 80 cols cleanly)
        t_strip = " ".join(f"{k}:{'OK' if ok else '-'}" for k, ok in target_statuses)
        _safe_add(stdscr, max_y - 4, 1, f"TARGETS  {t_strip}", colors["muted"])
        _safe_add(stdscr, max_y - 3, 1, "[Up/Dn] Axis  [Lt/Rt] ±5  [+/-] ±10  [P] Preset  [T] Sample  [V] Rule", colors["muted"])
        _safe_add(stdscr, max_y - 2, 1, "[G] vsSlop  [R] Live  [U] UI  [C] Badges  [D] Diff  [W] Save  [Enter] Apply  [Q] Quit", colors["muted"])
        _safe_add(stdscr, max_y - 1, 1, status_msg, status_attr)
        stdscr.refresh()

        ch = stdscr.getch()
        if ch in (-1, ord("q"), ord("Q"), 27):
            return "quit"
        if ch in (curses.KEY_UP, ord("k"), ord("K")):
            selected = (selected - 1) % len(AXIS_KEYS)
        elif ch in (curses.KEY_DOWN, ord("j"), ord("J")):
            selected = (selected + 1) % len(AXIS_KEYS)
        elif ch in (curses.KEY_LEFT, ord("h"), ord("H")):
            k = AXIS_KEYS[selected]
            axes[k] = max(0, axes[k] - 5)
            status_msg, status_attr = f"{k.upper()} -> {axes[k]} [{band(axes[k]).upper()}]", colors["text"]
        elif ch in (curses.KEY_RIGHT, ord("l"), ord("L")):
            k = AXIS_KEYS[selected]
            axes[k] = min(100, axes[k] + 5)
            status_msg, status_attr = f"{k.upper()} -> {axes[k]} [{band(axes[k]).upper()}]", colors["text"]
        elif ch in (ord("u"), ord("U")):
            ui_lang = "ru" if ui_lang == "en" else "en"
            status_msg, status_attr = f"UI_LANG -> {ui_lang.upper()}", colors["amber"]
        elif ch in (ord("-"), ord("[")):
            k = AXIS_KEYS[selected]
            axes[k] = max(0, axes[k] - 10)
            status_msg, status_attr = f"{k.upper()} -> {axes[k]} [{band(axes[k]).upper()}]", colors["text"]
        elif ch in (ord("+"), ord("="), ord("]")):
            k = AXIS_KEYS[selected]
            axes[k] = min(100, axes[k] + 10)
            status_msg, status_attr = f"{k.upper()} -> {axes[k]} [{band(axes[k]).upper()}]", colors["text"]
        elif ch in (ord("p"), ord("P")):
            cur = detect_matching_preset(axes, cfg.get("custom_presets"))
            nxt_idx = (preset_names.index(cur) + 1) % len(preset_names) if cur in preset_names else 0
            nxt = preset_names[nxt_idx]
            axes = dict(presets_map[nxt])
            desc = PRESETS[nxt]["desc"] if nxt in PRESETS else "custom preset"
            status_msg, status_attr = f"PRESET -> {nxt.upper()}: {desc}", colors["amber"]
        elif ch in (ord("r"), ord("R")):
            _safe_add(stdscr, max_y - 1, 1, "RUNNING LIVE MODEL TEST... (up to 45s)       ", colors["amber"])
            stdscr.refresh()
            live_cfg = {**cfg, "axes": dict(axes), "ui_lang": ui_lang, "disclosure": disclosure}
            res = run_live_test(live_cfg, version=version)
            if res.get("ok"):
                v = res["voiced"]
                header_line = f"[ OK ] {res['endpoint']} ({res['model']}) in {v['elapsed_s']}s"
                live_cache = [header_line, ""] + _wrap_lines(v["text"], inner_w - 4)
                status_msg, status_attr = header_line, colors["ok"]
            else:
                live_cache = [f"[FAIL] {res.get('error', 'unknown error')}"]
                status_msg, status_attr = "[FAIL] Live test failed (see pane)", colors["crimson"]
            view_mode = "live"
        elif ch in (ord("t"), ord("T"), 9):
            scenario_idx = (scenario_idx + 1) % len(SCENARIOS)
            view_mode = "sample"
            status_msg, status_attr = f"SCENARIO -> {SCENARIOS[scenario_idx].upper()}", colors["amber"]
        elif ch in (ord("v"), ord("V")):
            view_mode = "compiled" if view_mode != "compiled" else "sample"
        elif ch in (ord("d"), ord("D")):
            view_mode = "diff" if view_mode != "diff" else "sample"
        elif ch in (ord("g"), ord("G")):
            view_mode = "slop" if view_mode != "slop" else "sample"
        elif ch in (ord("c"), ord("C")):
            disclosure = DISCLOSURE_MODES[(DISCLOSURE_MODES.index(disclosure) + 1) % len(DISCLOSURE_MODES)] if disclosure in DISCLOSURE_MODES else "on-demand"
            status_msg, status_attr = f"DISCLOSURE -> {disclosure.upper()}", colors["amber"]
        elif ch in (ord("w"), ord("W")):
            cfg.update({"axes": dict(axes), "preset": detect_matching_preset(axes, cfg.get("custom_presets")), "ui_lang": ui_lang, "disclosure": disclosure})
            save_config(cfg)
            saved_axes, saved_ui_lang, saved_disclosure = dict(axes), ui_lang, disclosure
            status_msg, status_attr = f"[ OK ] SAVED ({cfg['preset'].upper()})", colors["ok"]
        elif ch in (curses.KEY_ENTER, 10, 13, ord("s"), ord("S")):
            cfg.update({"axes": dict(axes), "preset": detect_matching_preset(axes, cfg.get("custom_presets")), "ui_lang": ui_lang, "disclosure": disclosure})
            save_config(cfg)
            saved_axes, saved_ui_lang, saved_disclosure = dict(axes), ui_lang, disclosure
            rep = inject_all(cfg, target="all", version=version)
            n_upd, n_unc, n_conf, n_fail = len(rep["updated"]), len(rep["unchanged"]), len(rep["conflict"]), len(rep["fail"])
            if n_conf or n_fail:
                status_msg, status_attr = f"[WARN] saved; upd={n_upd} conflict={n_conf} fail={n_fail} (press D)", colors["amber"]
            else:
                status_msg, status_attr = f"[ OK ] applied ({cfg['preset'].upper()}): updated={n_upd} unchanged={n_unc}", colors["ok"]
            target_statuses = detect_target_statuses()


def run_tui(cfg: Dict[str, Any], version: str) -> int:
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:
        pass
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        sys.stderr.write("[FAIL] TUI requires an interactive TTY. Use 'zxc.V0ice status' or 'axis <name> <0-100>'.\n")
        return 1
    curses.wrapper(lambda stdscr: _tui_loop(stdscr, dict(cfg), version))
    return 0
