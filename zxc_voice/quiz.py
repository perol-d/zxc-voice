"""Interactive 6-round A/B/C calibration quiz mapping choices directly to 0-100 axes."""

import sys
from typing import Callable, Dict, List, Tuple

from .axes import detect_matching_preset
from .config import save_config

# Each round: (axis_key, prompt_title, [(label, value, sample_text), ...])
QUIZ_ROUNDS: List[Tuple[str, str, List[Tuple[str, int, str]]]] = [
    (
        "brevity",
        "1/6 BREVITY — как удобно читать отчёт о правке?",
        [
            ("A", 20, "Подробно: с причиной, компромиссами и примерами."),
            ("B", 60, "Коротко и по делу, суть в начале, живой ритм."),
            ("C", 95, "Телеграф: «Починил config.py. 38/38 OK.»"),
        ],
    ),
    (
        "warmth",
        "2/6 WARMTH — какой градус контакта ближе?",
        [
            ("A", 15, "Холодно и хирургически: «Импорт исправлен. Тесты зелёные.»"),
            ("B", 45, "Живой коллега: «Починил сборку — config.py тащил старый путь.»"),
            ("C", 80, "Тепло и по-дружески: «Готово, поднял! Проблема пряталась в config.py.»"),
        ],
    ),
    (
        "irony",
        "3/6 IRONY — ирония и редкий сленг в чате?",
        [
            ("A", 5, "Строго серьёзно, без шуток и сленга."),
            ("B", 40, "Лёгкая ирония и редкий сленг, если в тему."),
            ("C", 85, "Сухая ирония welcome («кэш злопамятный, как обычно»)."),
        ],
    ),
    (
        "english",
        "4/6 ENGLISH — сколько английских терминов в тексте?",
        [
            ("A", 15, "Почти чистый русский (англ только в именах и командах)."),
            ("B", 50, "Микс: апдейт/конфиг кириллицей, fallback/routing/drift на EN."),
            ("C", 85, "Плотный тех-английский внутри короткого русского каркаса."),
        ],
    ),
    (
        "structure",
        "5/6 STRUCTURE — как подавать ответ?",
        [
            ("A", 20, "Связные короткие абзацы без лишних буллетов."),
            ("B", 60, "Смесь: короткий текст + таблицы/списки, где надо сравнить."),
            ("C", 90, "Максимум таблиц, чётких буллетов и заголовков."),
        ],
    ),
    (
        "autonomy",
        "6/6 AUTONOMY — как действовать на безопасных шагах?",
        [
            ("A", 20, "Сначала объяснить варианты и спросить перед правкой."),
            ("B", 55, "Читать и проверять самому, перед крупными правками уточнять."),
            ("C", 90, "Делать всё безопасное сразу и приносить результат."),
        ],
    ),
]


def score_quiz_answers(answers: List[str]) -> Dict[str, int]:
    """Convert 6 choice letters (A/B/C) into a validated axes dict."""
    if len(answers) != len(QUIZ_ROUNDS):
        raise ValueError(f"Expected {len(QUIZ_ROUNDS)} answers, got {len(answers)}")
    result: Dict[str, int] = {}
    for (axis_key, _, options), raw in zip(QUIZ_ROUNDS, answers):
        letter = raw.strip().upper()
        match = next((val for lbl, val, _ in options if lbl == letter), None)
        if match is None:
            raise ValueError(f"Invalid choice '{raw}' for {axis_key}; expected A, B, or C")
        result[axis_key] = match
    return result


def run_quiz(
    cfg: Dict[str, object],
    *,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> Dict[str, object]:
    """Run interactive 6-round quiz, update & save config, return saved config."""
    if input_fn is input and (sys.stdin is None or not sys.stdin.isatty()):
        raise RuntimeError("Quiz requires an interactive TTY.")

    output_fn("zxc.V0ice // CALIBRATION QUIZ (6 quick A/B/C rounds, q to cancel)\n")
    answers: List[str] = []
    for axis_key, title, options in QUIZ_ROUNDS:
        output_fn(title)
        for lbl, _, sample in options:
            output_fn(f"  [{lbl}] {sample}")
        while True:
            try:
                raw = input_fn(f"  Choice for {axis_key} [A/B/C]: ").strip().upper()
            except EOFError:
                raise KeyboardInterrupt("Quiz cancelled")
            if raw in ("Q", "QUIT", "EXIT"):
                raise KeyboardInterrupt("Quiz cancelled")
            if raw in ("A", "B", "C"):
                answers.append(raw)
                output_fn("")
                break
            output_fn("  Please enter A, B, C, or q.")

    axes = score_quiz_answers(answers)
    updated = dict(cfg)
    updated["axes"] = axes
    updated["preset"] = detect_matching_preset(axes, cfg.get("custom_presets"))  # type: ignore[arg-type]
    return save_config(updated)
