import subprocess
import tarfile
import tempfile
from pathlib import Path

from .github import GitHub


def run_unit_tests(gh: GitHub, sha: str) -> tuple[bool, str]:
    """Download the repository at `sha` and run scripts/test.sh. Returns (passed, output tail)."""
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "src.tar.gz"
        r = gh.s.get(f"https://api.github.com/repos/{gh.repo}/tarball/{sha}", stream=True, timeout=60)
        r.raise_for_status()
        with open(archive, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)
        dest = Path(tmp) / "src"
        dest.mkdir()
        with tarfile.open(archive) as t:
            t.extractall(dest, filter="data")
        root = next(dest.iterdir())
        script = root / "scripts" / "test.sh"
        if not script.exists():
            return False, "scripts/test.sh not found at this commit."
        p = subprocess.run(["bash", str(script)], cwd=root, capture_output=True, text=True, timeout=900)
        out = (p.stdout + p.stderr).strip().splitlines()[-30:]
        return p.returncode == 0, "\n".join(out)
