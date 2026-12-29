# zxc.V0ice

Zero-dependency cross-AI voice & telemetry equalizer.
Tune 6 orthogonal `0–100` style axes once in your terminal and sync the compiled rule block across every coding agent you use (`Gemini/Antigravity`, `Codex`, `Pi`, `Hermes`, `Claude Code`, `Cursor`, `Warp`).

- Pure Python 3.9+ stdlib (`curses` TUI, zero pip dependencies).
- Safe atomic writes, symlink escape guard (confined to `$HOME`), unified diff preview, SHA-256 conflict detection, and byte-exact `rollback`.
- Upgrade-safe split: repository code updates cleanly via `git pull` / `zxc.UpdaTe`, while personal settings stay in `~/.config/zxc-voice/config.json`.

## Quick Start

```bash
git clone https://github.com/perol-d/zxc-voice.git ~/zxc-voice
cd ~/zxc-voice
./install.sh

zxc.V0ice user "Vasya"
zxc.V0ice ui-lang ru            # en or ru for UI paths on your own devices
zxc.V0ice tui                   # interactive 0-100 equalizer
zxc.V0ice inject --dry-run --diff
zxc.V0ice inject all
```

## Axes (`0–100`)

| Axis | `0` (Low) | `100` (High) |
| :--- | :--- | :--- |
| `brevity` | Full context & trade-offs | Telegraph (`<= 10` words) |
| `warmth` | Cold / surgical | Warm / friendly |
| `irony` | Strictly serious | Dry wit & casual slang |
| `english` | Plain Russian prose | Dense technical English |
| `structure` | Flowing paragraphs | Compact tables & bullets |
| `autonomy` | Ask first | Act end-to-end & report |

Built-in presets: `normal`, `caveman`, `mentor`, `architect`.

## Commands

```bash
zxc.V0ice status | tui | json | version
zxc.V0ice set <preset>
zxc.V0ice preset [list|<name>|save <name>|delete <name>]
zxc.V0ice axis <name> <0-100>
zxc.V0ice quiz [--inject]             # 6-round A/B/C calibration quiz
zxc.V0ice live-test [prompt] [--ab]   # real local/gateway model check
zxc.V0ice install-pi-ext              # hot-swap extension for Pi (/voice)
zxc.V0ice toggle                      # normal <-> caveman
zxc.V0ice preview [preset] [--scenario all|bugfix|decision|explain|ui_path]
zxc.V0ice prompt [preset]
zxc.V0ice clip [preset]               # pbcopy / wl-copy / xclip / xsel / clip
zxc.V0ice inject [target] [--dry-run] [--diff] [--force]
zxc.V0ice rollback                    # restore last inject batch (10-batch stack)
```

## Channel Honesty

- **Pi (with `zxc.V0ice install-pi-ext`):** **hot-swap (next turn)** via `systemPromptOptions.sections["zxc-voice"]` (plus `/voice` inside Pi).
- All other file-based targets (`AGENTS.md`, `SOUL.md`, `CLAUDE.md`, `.cursorrules`): **static channels** (apply on the next new session).

## Updating

```bash
cd ~/zxc-voice && git pull && ./install.sh
```

Your `~/.config/zxc-voice/config.json` and backups in `~/.config/zxc-voice/backups/` are never overwritten.
