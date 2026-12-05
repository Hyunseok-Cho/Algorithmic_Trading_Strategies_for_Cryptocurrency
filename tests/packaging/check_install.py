"""Install the built wheel in a clean environment outside the source checkout."""

import json
import subprocess
import sys
import tempfile
import tomllib
import venv
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    distribution_name = project["name"].replace("-", "_")
    wheels = list((root / "dist").glob(f"{distribution_name}-{project['version']}-*.whl"))
    if len(wheels) != 1:
        raise RuntimeError(
            "Expected exactly one wheel for the current project name and version in dist."
        )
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
    dependency_modules = [
        "alembic",
        "ccxt",
        "numpy",
        "openpyxl",
        "pandas",
        "psycopg",
        "pydantic",
        "pydantic_settings",
        "yaml",
        "sqlalchemy",
        "typer",
    ]
    payload = json.dumps(
        {
            "modules": expected,
            "dependencies": dependency_modules,
            "name": project["name"],
            "version": project["version"],
        }
    )
    with tempfile.TemporaryDirectory(prefix="asfc-install-") as temporary:
        environment = Path(temporary) / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        executable = environment / (
            "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
        )
        subprocess.run(
            [str(executable), "-I", "-m", "pip", "install", str(wheels[0])],
            cwd=temporary,
            check=True,
        )
        subprocess.run([str(executable), "-I", "-m", "pip", "check"], cwd=temporary, check=True)
        subprocess.run(
            [str(executable), "-I", str(Path(__file__).resolve()), "--verify", payload],
            cwd=temporary,
            check=True,
        )


def verify_installation(payload: str) -> None:
    """Normalize both paths to handle Windows short names and redirected directories."""
    import importlib
    from importlib.metadata import version

    settings: dict[str, object] = json.loads(payload)
    prefix = Path(sys.prefix).resolve()
    modules = settings["modules"]
    dependencies = settings["dependencies"]
    if not isinstance(modules, list) or not isinstance(dependencies, list):
        raise TypeError("Expected module and dependency lists")
    for name in modules:
        module = importlib.import_module(name)
        location = getattr(module, "__file__", None)
        if location is None or not Path(location).resolve().is_relative_to(prefix):
            raise RuntimeError(f"Module {name} loaded from {location}, outside {prefix}")
    for name in dependencies:
        importlib.import_module(name)
    distribution = settings["name"]
    if not isinstance(distribution, str) or version(distribution) != settings["version"]:
        raise RuntimeError("Installed distribution version does not match pyproject.toml")
    print(
        f"Clean installation verified: {len(modules)} project modules, "
        f"{len(dependencies)} dependency imports, distribution {distribution}"
    )


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--verify":
        verify_installation(sys.argv[2])
    else:
        main()
