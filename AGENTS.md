# AGENTS.md

Durbin Custom Tools is a Home Assistant custom integration (domain `durbin`) that collects small tools in one place. Each tool is a feature module inside the integration, and any dashboard cards ship with it. It installs through the Home Assistant Marketplace as a custom repository.

## Layout

| Path | What it is |
|---|---|
| `custom_components/durbin/` | The integration: `manifest.json`, the config flow, `translations/en.json`, and one module per feature |
| `tests/` | Tests, run with `pytest-homeassistant-custom-component` |
| `hacs.json` | What the Marketplace reads: the name and the minimum Home Assistant version |

## Commands

```bash
uv sync                      # build .venv from uv.lock
uv run pytest                # tests
uv run ruff check .          # lint
uv run ruff format --check . # formatting
```

CI runs these, plus `hassfest` and the Marketplace's validator.

## Conventions

- **Features are generic.** Anything specific to one installation (entities, devices, lists) is a setting in the config or options flow, never a constant in code.
- **Tests and examples use made-up values**, such as `media_player.living_room` or `192.0.2.10`.
- **Comments say why**, not what the code beside them already states.
- **One integration, many features.** A feature that grows large enough to stand alone moves to its own repository.

## Releasing

Bump `version` in `custom_components/durbin/manifest.json`, merge, then push a tag `v<version>` on that commit. The release workflow checks that the two match and publishes the GitHub release that the Marketplace installs.

The pytest-homeassistant-custom-component pin in `pyproject.toml` sets the Home Assistant release the tests run against. Keep `hacs.json`'s `homeassistant` minimum no lower than that release.
