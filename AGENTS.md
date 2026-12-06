# Repository Guidelines

## Project Structure & Module Organization
- `main.py` owns the window and acquisition worker. `device.py` manages live settings and measurement.
- `wfs.py` and `vi.py` wrap the SDK. `design.py` and `settings_panel.py` provide the interface.
- Runtime logs go in `.logs/`. The uv environment lives in the WavefrontSensor parent directory.
- Offline tests are in `tests/`.

## Build, Test, and Development Commands
- Create the shared Windows environment from the WavefrontSensor project root with `uv sync --locked`.
- Run the app from this directory with `uv run --locked python main.py`.
- Run the offline suite from the WavefrontSensor project root with `uv run --locked python -m pytest -q wfs_driver/tests`.

## Coding Style & Naming Conventions
- Python, PEP 8, 4-space indentation; prefer type hints for new/edited code.
- Names: modules/files `lower_snake_case`; functions/vars `lower_snake_case`; classes `PascalCase`; constants `UPPER_SNAKE_CASE`.
- Logging: use `logging` configured via `logging.yaml`; avoid `print()` in library code.

## Testing Guidelines
- Keep tests deterministic and hardware-agnostic where possible; mock device I/O.
- Use `tests/` with `test_*.py` naming and `pytest` style.
- Aim to cover critical paths in `wfs.py` and `vi.py` (initialization, I/O, error handling).

## Commit & Pull Request Guidelines
- Commits: imperative mood, concise subject (≤72 chars), useful body. Example: `fix(wfs): handle missing camera index`.
- Reference issues with `#123` when applicable; group related changes only.
- PRs: clear description, reproduction steps, before/after behavior, and relevant logs or screenshots. Note any config changes (e.g., `logging.yaml`).

## Security & Configuration Tips
- Do not commit `.log` files or secrets. Use environment variables for credentials and hardware addresses.
- If changing paths or log levels, update `logging.yaml` and document defaults in the PR.
- Treat hardware access as optional: guard with flags/env and provide safe fallbacks for development.
