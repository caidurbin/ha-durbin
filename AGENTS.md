# AGENTS.md

Durbin Custom Tools is a Home Assistant custom integration (domain `durbin`) that collects small tools in one place. Each tool is a feature module inside the integration, and any dashboard cards ship with it. It installs through the Home Assistant Marketplace as a custom repository.

## Layout

| Path | What it is |
|---|---|
| `custom_components/durbin/` | The integration: `manifest.json`, the config flow, `translations/en.json`, the actions in `services.yaml`, and the platforms (`sensor.py`) |
| `custom_components/durbin/<feature>/` | One package per feature, such as `music_shortcuts/` |
| `custom_components/durbin/frontend/` | The dashboard cards, plain JavaScript with no build step, loaded on every dashboard |
| `tests/` | Tests, run with `pytest-homeassistant-custom-component` |
| `dev/preview_cards.py` | Writes a page that renders every card with made-up data, in a dark and a light theme |
| `hacs.json` | What the Marketplace reads: the name and the minimum Home Assistant version |

## Commands

```bash
uv sync                      # build .venv from uv.lock
uv run pytest                # tests
uv run ruff check .          # lint
uv run ruff format --check . # formatting
uv run python dev/preview_cards.py preview.html  # a page that renders the cards
```

CI runs these, plus `hassfest` and the Marketplace's validator.

## Conventions

- **Features are generic.** Anything specific to one installation (entities, devices, lists) is a setting in the config or options flow, never a constant in code.
- **Tests and examples use made-up values**, such as `media_player.living_room` or `192.0.2.10`.
- **Comments say why**, not what the code beside them already states.
- **One integration, many features.** A feature that grows large enough to stand alone moves to its own repository.
- **Actions that change data are admin-only** (`async_register_admin_service`), and are registered in `async_setup`, so they exist and explain themselves while no entry is loaded.
- **Cards render untrusted text with `textContent`**, never as HTML: names can come from outside sources.
- **A change to what a card shows gets a look before review.** Render the preview page, check it, and attach a screenshot of it to the pull request (`gh pr create` or `gh pr edit` with `--attach`). Add a case to the page when the change adds a state the page doesn't show yet.

## Releasing

Bump `version` in `custom_components/durbin/manifest.json`, merge, then push a tag `v<version>` on that commit. The release workflow checks that the two match and publishes the GitHub release that the Marketplace installs.

The pytest-homeassistant-custom-component pin in `pyproject.toml` sets the Home Assistant release the tests run against. Keep `hacs.json`'s `homeassistant` minimum no lower than that release.
