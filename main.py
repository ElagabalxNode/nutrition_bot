"""Main entry point for Elinanutrition Bot."""

import sys
from pathlib import Path

# Add src directory to Python path
src_path = Path(__file__).resolve().parent / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))


if __name__ == "__main__":
    from elinanutrition_bot.bot import run

    run()