import json
import shutil
import sys
from pathlib import Path

MATCHER = "Write|Edit|MultiEdit"


def install(settings_path: Path, command: str) -> bool:
    settings = json.loads(settings_path.read_text()) if settings_path.exists() else {}
    entries = settings.setdefault("hooks", {}).setdefault("PostToolUse", [])
    if any(hook.get("command") == command for entry in entries for hook in entry.get("hooks", [])):
        return False
    entries.append({"matcher": MATCHER, "hooks": [{"type": "command", "command": command}]})
    if settings_path.exists():
        shutil.copy2(settings_path, settings_path.with_name(settings_path.name + ".bak-guardrails"))
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(settings, indent=2) + "\n")
    return True


if __name__ == "__main__":
    install(Path(sys.argv[1]), sys.argv[2])
