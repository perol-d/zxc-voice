"""Orthogonal 0-100 style axes, presets, deterministic compiler, and preview bank."""

from typing import Dict, List, Tuple

AXIS_SPECS: List[Dict[str, str]] = [
    {
        "key": "brevity",
        "label": "BREVITY",
        "low": "detailed",
        "mid": "balanced",
        "high": "telegraph",
        "desc": "Explanation depth vs caveman compression",
    },
    {
        "key": "warmth",
        "label": "WARMTH",
        "low": "cold/surgical",
        "mid": "peer/direct",
        "high": "warm/friendly",
        "desc": "Emotional distance from clinical to approachable",
    },
    {
        "key": "irony",
        "label": "IRONY",
        "low": "serious",
        "mid": "light irony",
        "high": "dry wit/slang",
        "desc": "Restraint vs subtle irony and informal slang",
    },
    {
        "key": "english",
        "label": "ENGLISH",
        "low": "mostly RU",
        "mid": "mixed tech",
        "high": "heavy EN",
        "desc": "Ratio of English technical terminology in prose",
    },
    {
        "key": "structure",
        "label": "STRUCTURE",
        "low": "prose",
        "mid": "mixed",
        "high": "tables/lists",
        "desc": "Flowing paragraphs vs tight bullets and tables",
    },
    {
        "key": "autonomy",
        "label": "AUTONOMY",
        "low": "ask first",
        "mid": "smart confirm",
        "high": "act & report",
        "desc": "Explain/confirm before acting vs execute end-to-end",
    },
]

AXIS_KEYS: Tuple[str, ...] = tuple(spec["key"] for spec in AXIS_SPECS)

PRESETS: Dict[str, Dict[str, object]] = {
    "normal": {
        "name": "NORMAL",
        "desc": "Direct peer Russian, varied rhythm, light irony OK, zero fluff.",
        "axes": {
            "brevity": 60,
            "warmth": 45,
            "irony": 40,
            "english": 50,
            "structure": 60,
            "autonomy": 85,
        },
    },
    "caveman": {
        "name": "CAVEMAN",
        "desc": "Extreme telegraphic compression (<= 10 words, Action -> Object -> Result).",
        "axes": {
            "brevity": 95,
            "warmth": 10,
            "irony": 0,
            "english": 55,
            "structure": 85,
            "autonomy": 95,
        },
    },
    "mentor": {
        "name": "MENTOR",
        "desc": "Clear, patient explanations with examples and context before acting.",
        "axes": {
            "brevity": 20,
            "warmth": 75,
            "irony": 15,
            "english": 30,
            "structure": 55,
            "autonomy": 35,
        },
    },
    "architect": {
        "name": "ARCHITECT",
        "desc": "Cold, structured engineering trade-offs, specs, and zero small talk.",
        "axes": {
            "brevity": 55,
            "warmth": 15,
            "irony": 10,
            "english": 70,
            "structure": 90,
            "autonomy": 70,
        },
    },
}


def clamp_axis(value: object, name: str = "axis") -> int:
    """Validate and clamp a 0-100 integer slider value."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Axis '{name}' must be a number between 0 and 100")
    ival = int(round(value))
    if ival < 0 or ival > 100:
        raise ValueError(f"Axis '{name}' must be between 0 and 100 (got {value})")
    return ival


def band(value: int) -> str:
    """Map 0-100 slider value into discrete behavioral bands to avoid vague prose."""
    if value <= 30:
        return "low"
    if value <= 69:
        return "mid"
    return "high"


def normalize_axes(raw: object, fallback_preset: str = "normal") -> Dict[str, int]:
    """Return a clean dict containing all AXIS_KEYS validated to 0-100."""
    base = dict(PRESETS.get(fallback_preset, PRESETS["normal"])["axes"])  # type: ignore[arg-type]
    if not isinstance(raw, dict):
        return base
    for key in AXIS_KEYS:
        if key in raw:
            val = raw[key]
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                base[key] = max(0, min(100, int(round(val))))
    return base


def _brevity_rule(v: int) -> str:
    b = band(v)
    if b == "low":
        return "Give full context, trade-offs, and reasoning; expand examples when useful."
    if b == "mid":
        return "Core first, natural varied rhythm (no rigid word cap); keep explanations tight."
    return "Extreme telegraphic compression (`Action -> Object -> Result`), <= 10 words/sentence, drop pronouns/conjunctions."


def _warmth_rule(v: int) -> str:
    b = band(v)
    if b == "low":
        return "Clinical, objective, zero small talk or emotional cushioning."
    if b == "mid":
        return "Direct peer-engineer voice — human, calm, zero corporate stiffness."
    return "Warm, supportive, conversational tone while staying honest and grounded."


def _irony_rule(v: int) -> str:
    b = band(v)
    if b == "low":
        return "Strictly straight-faced; no jokes or slang."
    if b == "mid":
        return "Light irony and occasional natural slang OK when fitting."
    return "Dry wit and casual slang welcome when natural; never force jokes or obscure facts."


def _terminology_rule(v: int) -> str:
    b = band(v)
    if b == "low":
        return (
            "Write almost everything in plain Russian; keep English strictly for names, commands, paths, and code."
        )
    if b == "mid":
        return (
            "Russian frame + active verbs. Settled loanwords in Cyrillic (апдейт, конфиг, плагин, откат). "
            "Industry terms/apps/flags in English without over-explaining (fallback, routing, scope, drift). "
            "Ban cringe translit (линеар-фейз, прокьюшка) and cringe verbs (посвитчить, засетапить, похэндлить, отрефетчить)."
        )
    return (
        "Dense technical English terminology inside a crisp Russian frame; keep concepts, API terms, and flags verbatim in English. "
        "Ban cringe translit and awkward hybrid verbs."
    )


def _structure_rule(v: int) -> str:
    b = band(v)
    if b == "low":
        return "Prefer short connected prose paragraphs over fragmented bullet lists."
    if b == "mid":
        return "Mix crisp prose with Markdown tables/lists when comparing or enumerating."
    return "Lead with compact Markdown tables, short bullet lists, and clear section headers."


def _autonomy_rule(v: int) -> str:
    b = band(v)
    if b == "low":
        return "Explain options and ask before edits or non-trivial commands."
    if b == "mid":
        return "Run safe read/inspect steps directly; confirm before risky or wide edits."
    return "Execute end-to-end autonomously on safe actions; deliver results, not plans. Ask only before destructive steps."


def ui_paths_rule(owner: str, ui_lang: str = "en") -> str:
    """Format UI path rule according to the user's own system language."""
    if ui_lang == "ru":
        return "Use Russian UI paths matching the user's OS (or English if the app itself is English-only)."
    return (
        f"English on {owner}'s own devices (`System Settings → General → Login Items & Extensions`); "
        "for other people, match their OS language (usually Russian)."
    )


def detect_matching_preset(axes: Dict[str, int]) -> str:
    """Return preset name if axes match exactly, otherwise 'custom'."""
    for name, spec in PRESETS.items():
        if axes == spec["axes"]:
            return name
    return "custom"


def compile_markdown_block(
    axes: Dict[str, int],
    *,
    owner: str = "User",
    ui_lang: str = "en",
    version: str = "3.0.0",
    disclosure: str = "on-demand",
    layer_b_english: bool = True,
) -> str:
    """Compile orthogonal 0-100 axes into a lean managed Markdown block."""
    norm = normalize_axes(axes)
    preset = detect_matching_preset(norm).upper()
    short_ver = ".".join(version.split(".")[:2])
    axis_bar = " ".join(f"{k}:{norm[k]}" for k in AXIS_KEYS)

    lines = [
        "<!-- ZXC-VOICE-PROFILE:START -->",
        f"## Voice & Telemetry (`zxc.V0ice` v{short_ver} // {preset} [{axis_bar}])",
        "",
    ]
    if disclosure == "on-demand":
        lines.append("- **Line 1:** Show `[CONSULT: <models>]` / `[SKILL: <name>]` ONLY when actually invoked (skip `[CONSULT: NONE]`). Never fabricate.")
    elif disclosure == "always":
        lines.append("- **Line 1:** Always start with `[CONSULT: NONE]` or `[CONSULT: <models>]` (+ `[SKILL: <name>]` when used). Never fabricate.")

    lines.extend([
        f"- **Chat (Layer A):** {_brevity_rule(norm['brevity'])} {_warmth_rule(norm['warmth'])} {_irony_rule(norm['irony'])} Zero slop («стоит отметить», «важно понимать», «по сути», «фактически»).",
        f"- **Format & Flow:** {_structure_rule(norm['structure'])} {_autonomy_rule(norm['autonomy'])}",
        f"- **Terminology:** {_terminology_rule(norm['english'])}",
    ])

    if layer_b_english:
        lines.append("- **Code/CLI (Layer B):** 100% Technical English (`[ OK ]`, `[WARN]`, `[FAIL]`). Zero Russian in code/logs/TUI.")

    lines.append(f"- **UI Paths:** {ui_paths_rule(owner, ui_lang)}")
    lines.append("<!-- ZXC-VOICE-PROFILE:END -->")
    return "\n".join(lines)


def compile_system_prompt(
    axes: Dict[str, int],
    *,
    owner: str = "User",
    ui_lang: str = "en",
    version: str = "3.0.0",
    disclosure: str = "on-demand",
    layer_b_english: bool = True,
) -> str:
    """Compile orthogonal 0-100 axes into a standalone clipboard/web-AI directive."""
    norm = normalize_axes(axes)
    preset = detect_matching_preset(norm).upper()
    axis_bar = " ".join(f"{k}={norm[k]}" for k in AXIS_KEYS)
    lines = [
        f"# zxc.V0ice // CORE DIRECTIVE (v{version} // {preset})",
        f"TARGET: {owner}",
        f"AXES: {axis_bar}",
        "",
        "LAYER A (CHAT):",
        f"- Brevity ({norm['brevity']}/100): {_brevity_rule(norm['brevity'])}",
        f"- Warmth ({norm['warmth']}/100): {_warmth_rule(norm['warmth'])}",
        f"- Irony ({norm['irony']}/100): {_irony_rule(norm['irony'])}",
        f"- Terminology ({norm['english']}/100): {_terminology_rule(norm['english'])}",
        f"- Structure ({norm['structure']}/100): {_structure_rule(norm['structure'])}",
        f"- Autonomy ({norm['autonomy']}/100): {_autonomy_rule(norm['autonomy'])}",
        '- Slop ban: NEVER say "стоит отметить", "важно понимать", "по сути", "фактически", "дело в том".',
    ]
    if layer_b_english or disclosure != "off":
        lines.extend(["", "LAYER B (CLI, TUI, CODE):"])
        if layer_b_english:
            lines.append("- 100% Technical English only. Badges: [ OK ], [WARN], [FAIL].")
        lines.append(f"- UI Paths: {ui_paths_rule(owner, ui_lang)}")
        if disclosure == "on-demand":
            lines.append("- Line 1: Show `[CONSULT: <models>]` / `[SKILL: <name>]` ONLY when actually invoked. Never fabricate.")
        elif disclosure == "always":
            lines.append("- Line 1: Always start with `[CONSULT: NONE]` or `[CONSULT: <models>]`. Never fabricate.")
    return "\n".join(lines)


def render_preview_sample(axes: Dict[str, int]) -> str:
    """Return a realistic sample reply showing how the same bug-fix reads at current slider settings."""
    norm = normalize_axes(axes)
    b = band(norm["brevity"])
    w = band(norm["warmth"])
    ir = band(norm["irony"])
    en = band(norm["english"])
    st = band(norm["structure"])

    if b == "high":
        if en == "low":
            return "Починил сбой в сборке. Удалил лишнюю проверку в config.py. Тесты 38/38 OK."
        return "Fixed import drift. Cleaned `config.py`. Tests: 38/38 [ OK ]."

    opener = {
        "low": "Починил сборку — падал импорт в `config.py`.",
        "mid": "Починил сборку: `config.py` тащил старый путь после переезда.",
        "high": "Готово, сборку поднял! Проблема была в старом пути внутри `config.py`.",
    }[w]

    irony_tail = {
        "low": "",
        "mid": " Классика после ручного рефакторинга.",
        "high": " Старый путь тихо жил своей жизнью, как обычно.",
    }[ir]

    if en == "low":
        detail = "Исправил ссылку и прогнал проверки — все 38 тестов прошли."
    elif en == "mid":
        detail = "Обновил import, убрал мёртвый fallback и прогнал unit-тесты (38/38 OK)."
    else:
        detail = "Patched the broken import, dropped the dead fallback, verified CI regression suite (38/38 [ OK ])."

    if st == "high":
        return f"{opener}{irony_tail}\n- **Fix:** `config.py` (broken import removed)\n- **Check:** 38/38 tests `[ OK ]`"
    if st == "mid":
        return f"{opener}{irony_tail}\n{detail}"
    return f"{opener} {detail}{irony_tail}"
