"""Project root and PREFECT_HOME handling."""
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


def project_root() -> Optional[Path]:
    """Project root when running from the source tree (src layout), else None."""
    root = Path(__file__).resolve().parents[2]
    if (root / "pyproject.toml").exists() and (root / "requirements.txt").exists():
        return root
    return None


def setup_home() -> None:
    """Use PREFECT_HOME if set, else the project root (else the current directory),
    and make it the working directory: Prefect reads `prefect.toml` from there.
    Then load `<home>/.env`; real environment variables win over the file."""
    home = Path(os.environ.get("PREFECT_HOME") or project_root() or Path.cwd())
    os.environ["PREFECT_HOME"] = str(home)
    os.chdir(home)
    load_dotenv(home / ".env", override=False)
