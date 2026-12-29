#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${ZXC_VOICE_BIN_DIR:-$HOME/.local/bin}"
WRAPPER="$BIN_DIR/zxc.V0ice"

mkdir -p "$BIN_DIR"

REPO_DIR_Q="$(printf '%q' "$REPO_DIR")"
cat > "$WRAPPER" <<EOF
#!/usr/bin/env bash
PYTHONPATH=${REPO_DIR_Q}\${PYTHONPATH:+:\$PYTHONPATH} exec python3 -m zxc_voice.cli "\$@"
EOF
chmod +x "$WRAPPER"

echo "[ OK ] Installed $WRAPPER -> $REPO_DIR"
echo "[INFO] User config lives separately in \${XDG_CONFIG_HOME:-\$HOME/.config}/zxc-voice/config.json"
echo "[INFO] Run: zxc.V0ice tui  |  zxc.V0ice inject --dry-run --diff"
