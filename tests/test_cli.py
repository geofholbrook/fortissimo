import subprocess
import sys
from pathlib import Path

from fortissimo.cli import main


def test_help_exits_zero() -> None:
    result = run_cli("--help")
    assert result.returncode == 0
    assert "fortissimo" in result.stdout
    assert "Offline FFT analysis and resynthesis." in result.stdout


def test_module_help_exits_zero() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "fortissimo", "--help"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "usage: fortissimo" in result.stdout


def test_version_exits_zero() -> None:
    result = run_cli("--version")
    assert result.returncode == 0
    assert result.stdout.strip() == "fortissimo 0.0.0"


def test_main_help_exits_zero() -> None:
    try:
        main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0
    else:
        raise AssertionError("--help should exit")


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [cli_executable(), *args],
        check=False,
        capture_output=True,
        text=True,
    )


def cli_executable() -> str:
    candidate = Path(sys.executable).with_name("fortissimo")
    if candidate.exists():
        return str(candidate)
    return "fortissimo"
