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
        "openpyxl",
        "psycopg",
        "pydantic",
        "pydantic_settings",
        "yaml",
        "dotenv",
        "sqlalchemy",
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
    import importlib.util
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
    for retired in ("backend", "backend_dev", "trading_lab"):
        if importlib.util.find_spec(retired) is not None:
            raise RuntimeError(f"Retired package is importable: {retired}")
    distribution = settings["name"]
    if not isinstance(distribution, str) or version(distribution) != settings["version"]:
        raise RuntimeError("Installed distribution version does not match pyproject.toml")
    from importlib.resources import files

    from settings import load_config
    from strategies.registry import create_strategy

    defaults = files("cli").joinpath("defaults.yaml")
    if not defaults.is_file():
        raise RuntimeError("Installed CLI defaults are missing")
    example = Path.cwd() / "installed-example.yaml"
    example.write_text(
        "market_type: spot\nsymbol: BTC/USDT\nstart_time: '2024-01-01T00:00:00Z'\nend_time: '2024-01-02T00:00:00Z'\nstrategy_id: rsi\nstrategy_parameters: {period: 2}\nwarmup_bars: 14\n",
        encoding="utf-8",
    )
    create_strategy(load_config(example, defaults_path=Path(str(defaults))))
    subprocess.run(
        [sys.executable, "-I", "-m", "cli", "--config", str(example), "--check"], check=True
    )
    script = Path(sys.executable).parent / ("asfc.exe" if sys.platform == "win32" else "asfc")
    subprocess.run([str(script), "--config", str(example), "--check"], check=True)
    # Exercise numerical execution and all exporters without retired dependencies.
    from datetime import timedelta
    from decimal import Decimal
    from hashlib import sha256

    from engine import run_backtest
    from guardrails.models import Candle
    from guardrails.reporting import SourceConfig
    from reporting import ReportService, build_report

    config = load_config(example, defaults_path=Path(str(defaults)))
    count = int((config.end_time - config.start_time) / timedelta(hours=1)) + config.warmup_bars
    start = config.start_time - timedelta(hours=config.warmup_bars)
    prices = [Decimal(value) for value in (100, 90, 80, 90, 100, 110)]
    bars = tuple(
        Candle(
            time=start + timedelta(hours=index),
            open=prices[index % 6],
            high=prices[index % 6] + 1,
            low=prices[index % 6] - 1,
            close=prices[index % 6],
            volume=Decimal(1),
        )
        for index in range(count)
    )
    result = run_backtest(config, bars)
    assert result.summary.trade_count > 0
    folder = ReportService(Path.cwd() / "installed-outputs").export(
        build_report(
            result,
            requested_config=config,
            source_config=SourceConfig(
                yaml_name=example.name, sha256=sha256(example.read_bytes()).hexdigest()
            ),
            candles=bars,
        )
    )
    assert len(list(folder.iterdir())) == 10
    print("Clean installed engine and ten-file reporting smoke passed")
    print(
        f"Clean installation verified: {len(modules)} project modules, "
        f"{len(dependencies)} dependency imports, distribution {distribution}"
    )


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--verify":
        verify_installation(sys.argv[2])
    else:
        main()
