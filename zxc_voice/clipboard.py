"""Cross-platform clipboard copy with timeout."""

import shutil
import subprocess
import sys
from typing import List, Optional, Tuple


def detect_clipboard_command() -> Optional[List[str]]:
    if sys.platform == "darwin" and shutil.which("pbcopy"):
        return ["pbcopy"]
    if sys.platform.startswith("linux"):
        for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
            if shutil.which(cmd[0]):
                return cmd
    if sys.platform == "win32" and shutil.which("clip"):
        return ["clip"]
    return None


def copy_to_clipboard(text: str, timeout: int = 5) -> Tuple[bool, str]:
    cmd = detect_clipboard_command()
    if not cmd:
        return False, "No clipboard utility found (tried pbcopy, wl-copy, xclip, xsel, clip)"
    try:
        payload = text.encode("utf-16le") if sys.platform == "win32" else text.encode("utf-8")
        subprocess.run(cmd, input=payload, check=True, timeout=timeout)
        return True, cmd[0]
    except subprocess.TimeoutExpired:
        return False, f"{cmd[0]} timed out after {timeout}s"
    except (OSError, subprocess.CalledProcessError) as exc:
        return False, f"{cmd[0]} failed: {exc}"
