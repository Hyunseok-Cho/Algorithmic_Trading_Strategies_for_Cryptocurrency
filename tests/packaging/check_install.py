"""Install the built wheel in a clean environment outside the source checkout."""

import subprocess
import sys
import tempfile
import venv
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    wheels = list((root / "dist").glob("*.whl"))
    if len(wheels) != 1:
        raise RuntimeError("Expected exactly one wheel in dist; remove stale build artifacts.")
    expected = [
        "cli",
        "data",
        "database",
        "engine",
        "indicators",
        "reporting",
        "strategies",
        "guardrails",
        "settings",
    ]
    expected += [
        f"{package}.{path.relative_to(root / 'src' / package).with_suffix('').as_posix().replace('/', '.')}"
        for package in (
            "cli",
            "data",
            "database",
            "engine",
            "indicators",
            "reporting",
            "strategies",
        )
        for path in (root / "src" / package).rglob("*.py")
        if path.name != "__init__.py"
    ]
    expected += [
        f"guardrails.{path.stem}"
        for path in (root / "guardrails").glob("*.py")
        if path.name != "__init__.py"
    ]
    verification = (
        "import importlib, importlib.util, pathlib, sys; "
        f"modules = {expected!r}; "
        "loaded = [importlib.import_module(name) for name in modules]; "
        "assert all(pathlib.Path(m.__file__).resolve().is_relative_to(pathlib.Path(sys.prefix)) "
        "for m in loaded); "
        "assert importlib.util.find_spec('backend_dev') is None; "
        "assert importlib.util.find_spec('trading_lab') is None; "
        "print('Clean wheel installation verified:', len(loaded), 'modules')"
    )
    with tempfile.TemporaryDirectory(prefix="trading-lab-install-") as temporary:
        environment = Path(temporary) / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        executable = environment / (
            "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
        )
        subprocess.run(
            [str(executable), "-I", "-m", "pip", "install", "--no-deps", str(wheels[0])],
            cwd=temporary,
            check=True,
        )
        subprocess.run([str(executable), "-I", "-c", verification], cwd=temporary, check=True)


if __name__ == "__main__":
    main()
