"""Render entry point for the BQI.P11 Control Tower."""
from pathlib import Path
import sys

# Running a script by path puts scripts/ (not the repository root) on sys.path.
# Add the repository root so the sibling bqi_agent package is importable.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from bqi_agent.control_tower import main


if __name__ == "__main__":
    main()
