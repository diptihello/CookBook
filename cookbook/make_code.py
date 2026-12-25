"""Create a random access code and save it in .env:  python -m cookbook.make_code

Nobody has to invent a code by hand. The code is 24 random characters (about 143 bits).
It is printed once, so you can type it on the phone; it is also saved as APP_ACCESS_CODE in .env.
"""
from __future__ import annotations

import secrets
from pathlib import Path

from cookbook import auth

KEY = "APP_ACCESS_CODE"


def new_code() -> str:
    code = secrets.token_urlsafe(18)  # 24 characters from A-Z a-z 0-9 - _
    assert auth.is_strong_enough(code)
    return code


def save_code(env_path: Path, code: str) -> None:
    """Set APP_ACCESS_CODE in the .env file, keeping every other line as it is."""
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    line = f"{KEY}={code}"
    for i, existing in enumerate(lines):
        if existing.split("=", 1)[0].strip() == KEY:
            lines[i] = line
            break
    else:
        lines.append(line)
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    code = new_code()
    save_code(env_path, code)
    print(f"New access code saved in {env_path}:\n\n    {code}\n")
    print("Type this on your phone when asked. Restart the app for it to take effect.")


if __name__ == "__main__":
    main()
