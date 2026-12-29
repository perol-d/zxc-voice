"""Orthogonal 0-100 style axes, presets, data-driven compiler, and multi-scenario previews."""

import math
from typing import Dict, List, Tuple

AXIS_SPECS: List[Dict[str, str]] = [
    {"key": "brevity", "label": "BREVITY", "low": "detailed", "mid": "balanced", "high": "telegraph", "desc": "Explanation depth vs caveman compression"},
    {"key": "warmth", "label": "WARMTH", "low": "cold/surgical", "mid": "peer/direct", "high": "warm/friendly", "desc": "Emotional distance from clinical to approachable"},
    {"key": "irony", "label": "IRONY", "low": "serious", "mid": "light irony", "high": "dry wit/slang", "desc": "Restraint vs subtle irony and informal slang"},
    {"key": "english", "label": "ENGLISH", "low": "mostly RU", "mid": "mixed tech", "high": "heavy EN", "desc": "Ratio of English technical terminology in prose"},
    {"key": "structure", "label": "STRUCTURE", "low": "prose", "mid": "mixed", "high": "tables/lists", "desc": "Flowing paragraphs vs tight bullets and tables"},
    {"key": "autonomy", "label": "AUTONOMY", "low": "ask first", "mid": "smart confirm", "high": "act & report", "desc": "Confirm before acting vs execute end-to-end"},
]

AXIS_KEYS: Tuple[str, ...] = tuple(spec["key"] for spec in AXIS_SPECS)

AXIS_RULES: Dict[str, Dict[str, str]] = {
    "brevity": {
        "low": "Give full context, trade-offs, and reasoning; expand examples when useful.",
        "mid": "Core first, natural varied rhythm (no rigid word cap); keep explanations tight.",
        "high": "Extreme telegraphic compression (`Action -> Object -> Result`), <= 10 words/sentence, drop pronouns/conjunctions.",
    },
    "warmth": {
        "low": "Clinical, objective, zero small talk or emotional cushioning.",
        "mid": "Direct peer-engineer voice — human, calm, zero corporate stiffness.",
        "high": "Warm, supportive, conversational tone while staying honest and grounded.",
    },
    "irony": {
        "low": "Strictly straight-faced; no jokes or slang.",
        "mid": "Light irony and occasional natural slang OK when fitting.",
        "high": "Dry wit and casual slang welcome when natural; never force jokes or obscure facts.",
    },
    "english": {
        "low": "Write almost everything in plain Russian; keep English strictly for names, commands, paths, and code.",
        "mid": (
            "Russian frame + active verbs. Settled loanwords in Cyrillic (апдейт, конфиг, плагин, откат). "
            "Industry terms/apps/flags in English without over-explaining (fallback, routing, scope, drift). "
            "Ban cringe translit (линеар-фейз, прокьюшка) and cringe verbs (посвитчить, засетапить, похэндлить, отрефетчить)."
        ),
        "high": (
            "Dense technical English terminology inside a crisp Russian frame; keep concepts, API terms, and flags verbatim in English. "
            "Ban cringe translit and awkward hybrid verbs."
        ),
    },
    "structure": {
        "low": "Prefer short connected prose paragraphs over fragmented bullet lists.",
        "mid": "Mix crisp prose with Markdown tables/lists when comparing or enumerating.",
        "high": "Lead with compact Markdown tables, short bullet lists, and clear section headers.",
    },
    "autonomy": {
        "low": "Explain options and ask before edits or non-trivial commands.",
        "mid": "Run safe read/inspect steps directly; confirm before risky or wide edits.",
        "high": "Execute end-to-end autonomously on safe actions; deliver results, not plans. Ask only before destructive steps.",
    },
}

PRESETS: Dict[str, Dict[str, object]] = {
    "normal": {
        "name": "NORMAL",
        "desc": "Direct peer Russian, varied rhythm, light irony OK, zero fluff.",
        "axes": {"brevity": 60, "warmth": 45, "irony": 40, "english": 50, "structure": 60, "autonomy": 85},
    },
    "caveman": {
        "name": "CAVEMAN",
        "desc": "Extreme telegraphic compression (<= 10 words, Action -> Object -> Result).",
        "axes": {"brevity": 95, "warmth": 10, "irony": 0, "english": 55, "structure": 85, "autonomy": 95},
    },
    "mentor": {
        "name": "MENTOR",
        "desc": "Clear, patient explanations with examples and context before acting.",
        "axes": {"brevity": 20, "warmth": 75, "irony": 15, "english": 30, "structure": 55, "autonomy": 35},
    },
    "architect": {
        "name": "ARCHITECT",
        "desc": "Cold, structured engineering trade-offs, specs, and zero small talk.",
        "axes": {"brevity": 55, "warmth": 15, "irony": 10, "english": 70, "structure": 90, "autonomy": 70},
    },
}

SCENARIOS: Tuple[str, ...] = ("all", "bugfix", "decision", "explain", "ui_path")

GENERIC_SLOP_SAMPLE = (
    "Отличный вопрос! Стоит отметить, что важно понимать причины сбоя в `config.py`. "
    "По сути, нами было произведено обновление пути импорта, что обеспечило стабильность. "
    "Таким образом, все тесты успешно завершились!"
)


def clamp_axis(value: object, name: str = "axis") -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Axis '{name}' must be a finite number between 0 and 100")
    ival = int(round(value))
    if ival < 0 or ival > 100:
        raise ValueError(f"Axis '{name}' must be between 0 and 100 (got {value})")
    return ival


def band(value: int) -> str:
    if value <= 30:
        return "low"
    if value <= 69:
        return "mid"
    return "high"


def axis_rule(key: str, value: int) -> str:
    return AXIS_RULES[key][band(value)]


def normalize_axes(raw: object, fallback_preset: str = "normal") -> Dict[str, int]:
    preset_axes = PRESETS.get(fallback_preset, PRESETS["normal"])["axes"]
    base = dict(preset_axes)  # type: ignore[arg-type]
    if not isinstance(raw, dict):
        return base
    for key in AXIS_KEYS:
        val = raw.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val):
            base[key] = max(0, min(100, int(round(val))))
    return base


def ui_paths_rule(owner: str, ui_lang: str = "en") -> str:
    if ui_lang == "ru":
        return "Use Russian UI paths matching the user's OS (or English if the app itself is English-only)."
    return (
        f"English on {owner}'s own devices (`System Settings → General → Login Items & Extensions`); "
        "for other people, match their OS language (usually Russian)."
    )


def detect_matching_preset(axes: Dict[str, int], extra_presets: Dict[str, Dict[str, int]] = None) -> str:  # type: ignore[assignment]
    for name, spec in PRESETS.items():
        if axes == spec["axes"]:
            return name
    if extra_presets:
        for name, p_axes in extra_presets.items():
            if axes == p_axes:
                return name
    return "custom"


def compile_markdown_block(
    axes: Dict[str, int],
    *,
    owner: str = "User",
    ui_lang: str = "en",
    version: str = "3.1.0",
    disclosure: str = "on-demand",
    layer_b_english: bool = True,
) -> str:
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
        f"- **Chat (Layer A):** {axis_rule('brevity', norm['brevity'])} {axis_rule('warmth', norm['warmth'])} {axis_rule('irony', norm['irony'])} Zero slop («стоит отметить», «важно понимать», «по сути», «фактически»).",
        f"- **Format & Flow:** {axis_rule('structure', norm['structure'])} {axis_rule('autonomy', norm['autonomy'])}",
        f"- **Terminology:** {axis_rule('english', norm['english'])}",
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
    version: str = "3.1.0",
    disclosure: str = "on-demand",
    layer_b_english: bool = True,
) -> str:
    norm = normalize_axes(axes)
    preset = detect_matching_preset(norm).upper()
    axis_bar = " ".join(f"{k}={norm[k]}" for k in AXIS_KEYS)
    lines = [
        f"# zxc.V0ice // CORE DIRECTIVE (v{version} // {preset})",
        f"TARGET: {owner}",
        f"AXES: {axis_bar}",
        "",
        "LAYER A (CHAT):",
        *[f"- {k.capitalize()} ({norm[k]}/100): {axis_rule(k, norm[k])}" for k in AXIS_KEYS],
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


def _sample_bugfix(b: str, w: str, ir: str, en: str, st: str) -> str:
    if b == "high":
        if en == "high":
            return "Fixed import drift. Cleaned `config.py`. Tests: 38/38 [ OK ]."
        tail = " Опять старый путь." if ir != "low" else ""
        return f"Починил `config.py`. Срезал битый импорт. Тесты 38/38 OK.{tail}"

    opener = {
        "low": "Починил сборку — падал импорт в `config.py`.",
        "mid": "Починил сборку: `config.py` тащил старый путь после переезда.",
        "high": "Готово, сборку поднял! Проблема пряталась в старом пути внутри `config.py`.",
    }[w]
    irony_tail = {
        "low": "",
        "mid": " Классика после ручного рефакторинга.",
        "high": " Старый путь тихо жил своей жизнью, как обычно.",
    }[ir]
    detail = {
        "low": "Исправил ссылку и прогнал проверки — все 38 тестов прошли.",
        "mid": "Обновил import, убрал мёртвый fallback и прогнал тесты (38/38 OK).",
        "high": "Patched the broken import, dropped the dead fallback, verified regression suite (38/38 [ OK ]).",
    }[en]

    if st == "high":
        return f"{opener}{irony_tail}\n- Fix: `config.py` (dead import removed)\n- Verify: 38/38 tests [ OK ]"
    if st == "mid":
        return f"{opener}{irony_tail}\n{detail}"
    return f"{opener} {detail}{irony_tail}"


def _sample_decision(b: str, w: str, ir: str, st: str, au: str) -> str:
    if b == "high":
        act = {"low": "JSON или SQLite? Скажи, запишу.", "mid": "Проверил схему. Ставлю SQLite?", "high": "Взял SQLite. Конфиг в JSON."}[au]
        return f"Выбрал хранение. {act}"
    action = {
        "low": "Сравнил JSON и SQLite. Какой вариант берём перед тем, как начну править?",
        "mid": "Проверил объём данных — похоже, хватит JSON. Подтверди, и перенесу состояние.",
        "high": "Оставил конфиг в JSON и вынес историю бэкапов отдельно — без лишней БД.",
    }[au]
    tone = {"low": "", "mid": " Нормальный рабочий компромисс.", "high": " Тащить Postgres ради 50 строк — тот ещё кайф." if ir != "low" else " Так проще поддерживать."}[w]
    if st == "high":
        return f"{action}{tone}\n- JSON: config (human-editable)\n- State: atomic replace + SHA guard"
    return f"{action}{tone}"


def _sample_explain(b: str, en: str, ir: str) -> str:
    if b == "high":
        return "Включил image в длинный чат — сбросил prefix cache. TTFT x4." if en != "low" else "Скриншот в длинном чате сбросил кэш. Ответ стал вчетверо медленнее."
    tail = " Кэш злопамятный." if ir == "high" else ""
    if en == "low":
        return f"Картинка в длинном чате сбросила кэш начала диалога — модель пересчитала контекст с нуля.{tail}"
    return f"Скриншот в длинном чате инвалидировал prompt cache, поэтому TTFT прыгнул в 4 раза.{tail}"


def _sample_ui_path(ui_lang: str, b: str) -> str:
    path = "System Settings -> General -> Login Items & Extensions" if ui_lang == "en" else "Системные настройки -> Основные -> Объекты входа и расширения"
    return f"Открой: {path}." if b == "high" else f"Зайди в `{path}` и выключи лишний автозапуск."


def render_preview_sample(axes: Dict[str, int], scenario: str = "bugfix", ui_lang: str = "en") -> str:
    """Return realistic live sample(s) reflecting all 6 sliders and ui_lang."""
    norm = normalize_axes(axes)
    b, w, ir, en, st, au = (
        band(norm["brevity"]),
        band(norm["warmth"]),
        band(norm["irony"]),
        band(norm["english"]),
        band(norm["structure"]),
        band(norm["autonomy"]),
    )
    if scenario == "decision":
        return _sample_decision(b, w, ir, st, au)
    if scenario == "explain":
        return _sample_explain(b, en, ir)
    if scenario == "ui_path":
        return _sample_ui_path(ui_lang, b)
    if scenario == "all":
        return "\n\n".join([
            f"[BUGFIX]   {_sample_bugfix(b, w, ir, en, st)}",
            f"[DECISION] {_sample_decision(b, w, ir, st, au)}",
            f"[EXPLAIN]  {_sample_explain(b, en, ir)}",
            f"[UI PATH]  {_sample_ui_path(ui_lang, b)}",
        ])
    return _sample_bugfix(b, w, ir, en, st)
