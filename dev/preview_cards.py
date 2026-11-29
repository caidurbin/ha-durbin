"""Write a self-contained HTML page that renders the dashboard cards.

    uv run python dev/preview_cards.py preview.html

The page loads the cards from custom_components/durbin/frontend/ and gives them
a stand-in for Home Assistant's `hass` object with made-up data, in a dark and
a light theme. Open it in a browser, or screenshot it, to check how a card
looks without a Home Assistant instance. It covers what a card shows for a
list of tiles, tiles without art, long names, a tile that is loading, an empty
list and a missing entity; and the music controls for a player that is playing,
paused or idle, with and without names, with buttons of one's own, and for a
missing entity. Home Assistant's button card stands in as a plain box.
"""

from __future__ import annotations

import json
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CARDS = ROOT / "custom_components" / "durbin" / "frontend" / "durbin-cards.js"
SENSOR = "sensor.durbin_custom_tools_music_shortcuts"
PLAYER = "media_player.living_room"
# A placeholder for the art path: written out in full, some screenshot tools
# try to load it as a local file.
ART = "@ART@"

COLOURS = [
    ("#ff6b6b", "#5f27cd"),
    ("#48dbfb", "#0abde3"),
    ("#feca57", "#ff9f43"),
    ("#1dd1a1", "#10ac84"),
    ("#c8d6e5", "#576574"),
    ("#ff9ff3", "#f368e0"),
]


def cover(start: str, end: str) -> str:
    """A drawn square standing in for album art."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200">'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{start}"/><stop offset="1" stop-color="{end}"/>'
        '</linearGradient></defs><rect width="200" height="200" fill="url(#g)"/>'
        '<circle cx="140" cy="60" r="34" fill="rgba(255,255,255,.25)"/></svg>'
    )
    return "data:image/svg+xml," + urllib.parse.quote(svg)


def shortcut(n: int, kind: str, name: str, subtitle: str, art: int | None) -> dict:
    return {
        "media_id": f"provider://{kind}/{n}",
        "name": name,
        "subtitle": subtitle,
        "kind": kind,
        "shuffle": kind == "playlist",
        "art_url": f"{ART}c{art}.svg" if art is not None else None,
    }


SHORTCUTS = [
    shortcut(1, "playlist", "Morning Coffee", "Example Curator", 0),
    shortcut(2, "playlist", "Evening Jazz", "Example Curator", 1),
    shortcut(3, "album", "A Very Long Album Title That Has To Wrap", "Artist", None),
    shortcut(4, "playlist", "Focus", "", 2),
    shortcut(5, "album", "Road Trip", "Various Artists", 3),
    shortcut(6, "playlist", "Dinner Party", "Example Curator", None),
    shortcut(7, "album", "Rainy Day", "Example Artist", 4),
    shortcut(8, "playlist", "Workout", "Example Curator", 5),
]

THEMES = {
    "dark": {
        "--primary-text-color": "#e1e1e1",
        "--secondary-text-color": "#9b9b9b",
        "--card-background-color": "#1c1c1c",
        "--divider-color": "rgba(225,225,225,.12)",
        "--primary-color": "#03a9f4",
        "background": "#111111",
    },
    "light": {
        "--primary-text-color": "#212121",
        "--secondary-text-color": "#727272",
        "--card-background-color": "#ffffff",
        "--divider-color": "rgba(0,0,0,.12)",
        "--primary-color": "#03a9f4",
        "background": "#fafafa",
    },
}

SCRIPT = """
customElements.define("ha-spinner", class extends HTMLElement {
  connectedCallback() {
    this.innerHTML = '<span style="width:20px;height:20px;border-radius:50%;'
      + 'border:3px solid rgba(255,255,255,.35);border-top-color:#fff;'
      + 'display:block"></span>';
  }
});
// A stand-in for Home Assistant's button card, made by its card helpers. It
// draws a character for each icon, and records the action a tap would run.
const GLYPHS = { "mdi:piano": "♪", "mdi:bullhorn": "!", "mdi:pause": "‖",
  "mdi:play": "▶", "mdi:music-note-off": "∅", "mdi:speaker-play": "◉" };
const taps = [];
customElements.define("preview-button", class extends HTMLElement {
  setConfig(config) {
    const height = ((config.styles || {}).card || []).find((s) => s.height);
    this.innerHTML = "";
    const card = document.createElement("div");
    card.style.cssText = "height:" + (height ? height.height : "100%") + ";"
      + "box-sizing:border-box;display:flex;flex-direction:column;"
      + "align-items:center;justify-content:center;gap:4px;cursor:pointer;"
      + "border-radius:12px;border:1px solid var(--divider-color);"
      + "background:var(--card-background-color);font-size:16px";
    const icon = document.createElement("div");
    icon.style.cssText = "font-size:22px;font-weight:700";
    icon.textContent = GLYPHS[config.icon] || "?";
    card.append(icon);
    if (config.show_name !== false) {
      const name = document.createElement("div");
      name.textContent = config.name;
      card.append(name);
    }
    card.addEventListener("click", () => taps.push(config.tap_action));
    this.append(card);
  }
});
window.loadCardHelpers = async () => ({
  createCardElement: (config) => {
    const el = document.createElement("preview-button");
    el.setConfig(config);
    return el;
  },
});
"""

MOUNT = """
const ART = ["", "durbin", "music_shortcuts", "art", ""].join("/");
const fill = (o) => JSON.parse(JSON.stringify(o).split("@ART@").join(ART));
const COVERS = fill(__COVERS__);
const ALL = fill(__SHORTCUTS__);
const SENSOR = __SENSOR__;
const PLAYER = __PLAYER__;
const calls = [];

function mount(slot, config, states, type = "durbin-music-shortcuts-card") {
  const card = document.createElement(type);
  card.setConfig(config);
  slot.append(card);
  card.hass = {
    states,
    callService: (domain, service, data) => {
      calls.push([`${domain}.${service}`, data]);
      // Never settles, so the tapped tile keeps its spinner for the screenshot.
      return new Promise(() => {});
    },
  };
  // There is no server for the art paths here: swap each for a drawn cover.
  for (const el of card.shadowRoot.querySelectorAll(".art")) {
    const m = el.style.backgroundImage.match(/url\\("?([^")]+)"?\\)/);
    if (m && COVERS[m[1]]) el.style.backgroundImage = `url("${COVERS[m[1]]}")`;
  }
  return card;
}

for (const theme of document.querySelectorAll(".theme")) {
  const slot = (name) => theme.querySelector(`[data-slot="${name}"]`);
  mount(slot("grid"),
    { entity: SENSOR, play_action: "script.play_music",
      loading_entity: "input_text.loading" },
    { [SENSOR]: { state: "8", attributes: { shortcuts: ALL } },
      "input_text.loading": { state: ALL[1].media_id } });
  const narrow = mount(slot("narrow"),
    { entity: SENSOR, play_action: "script.play_here", columns: 2,
      play_data: { zones: ["media_player.zone_a"] } },
    { [SENSOR]: { state: "4", attributes: { shortcuts: ALL.slice(0, 4) } } });
  narrow.shadowRoot.querySelector(".tile").click();
  mount(slot("stale"),
    { entity: SENSOR, play_action: "script.play_music", columns: 4,
      loading_entity: "input_text.loading", busy_entity: "script.play_music" },
    { [SENSOR]: { state: "4", attributes: { shortcuts: ALL.slice(0, 4) } },
      "input_text.loading": { state: ALL[1].media_id },
      "script.play_music": { state: "off" } });
  mount(slot("empty"), { entity: SENSOR, play_action: "script.play_music" },
    { [SENSOR]: { state: "0", attributes: { shortcuts: [] } } });
  mount(slot("missing"),
    { entity: "sensor.missing", play_action: "script.play_music" }, {});

  const controls = (name, config, state) => mount(slot(name),
    { entity: PLAYER, ...config },
    state === undefined ? {} : { [PLAYER]: { state, attributes: {} } },
    "durbin-music-controls-card");
  const icons = { button: { show_name: false } };
  controls("playing", icons, "playing");
  controls("paused", icons, "paused");
  controls("idle", icons, "idle");
  controls("names", {}, "paused");
  const tall = { type: "custom:button-card", styles: { card: [{ height: "72px" }] } };
  controls("own", {
    columns: 2,
    button: tall,
    buttons: ["quiet", "loud",
      { ...tall, name: "Play here", icon: "mdi:speaker-play" }, "play_pause"],
  }, "playing");
  controls("nocontrols", icons, undefined);
}
console.log("first tap sent:", JSON.stringify(calls[0]));
// The controls make their buttons once the card helpers have loaded.
setTimeout(() => {
  const paused = document.querySelector('[data-slot="paused"]').firstChild;
  paused.shadowRoot.querySelector("preview-button > div").click();
  console.log("background tap:", JSON.stringify(taps[taps.length - 1]));
}, 0);
"""


def theme_block(name: str, values: dict[str, str]) -> str:
    variables = "; ".join(f"{k}: {v}" for k, v in values.items() if k.startswith("--"))
    return f"""
<section class="theme" style="{variables}; background: {values["background"]}">
  <h2>{name}</h2>
  <h3>4 columns, 8 tiles. The second is loading on another dashboard.</h3>
  <div data-slot="grid"></div>
  <h3 style="margin-top: 16px">busy_entity is off, so the loading entity left
    set by a failed script shows no spinner.</h3>
  <div data-slot="stale"></div>
  <div class="row">
    <div><h3>2 columns. The first tile was just tapped.</h3>
      <div data-slot="narrow"></div></div>
    <div><h3>An empty list, and a missing entity</h3>
      <div data-slot="empty"></div><div data-slot="missing"></div></div>
  </div>
  <h2 style="margin-top: 24px">Music controls</h2>
  <h3>In a one-row cell of a sections view, without names: playing, paused,
    and idle</h3>
  <div class="cell" style="height: 56px" data-slot="playing"></div>
  <div class="cell" style="height: 56px; margin-top: 8px" data-slot="paused"></div>
  <div class="cell" style="height: 56px; margin-top: 8px" data-slot="idle"></div>
  <div class="row">
    <div><h3>With names, in a two-row cell</h3>
      <div class="cell" style="height: 120px" data-slot="names"></div></div>
    <div><h3>2 columns, taller buttons, and a button of one's own</h3>
      <div data-slot="own"></div></div>
  </div>
  <h3 style="margin-top: 16px">A missing entity: the buttons of an idle player</h3>
  <div class="cell" style="height: 56px" data-slot="nocontrols"></div>
</section>"""


def page() -> str:
    covers = {f"{ART}c{i}.svg": cover(*pair) for i, pair in enumerate(COLOURS)}
    mount = (
        MOUNT.replace("__COVERS__", json.dumps(covers))
        .replace("__SHORTCUTS__", json.dumps(SHORTCUTS))
        .replace("__SENSOR__", json.dumps(SENSOR))
        .replace("__PLAYER__", json.dumps(PLAYER))
    )
    themes = "".join(theme_block(n, v) for n, v in THEMES.items())
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Durbin Custom Tools: card preview</title>
<style>
  body {{ margin: 0; font-family: system-ui, sans-serif; }}
  .theme {{ padding: 16px; color: var(--primary-text-color); }}
  h2 {{ margin: 0 0 12px; font-size: 16px; text-transform: capitalize; }}
  h3 {{ margin: 0 0 8px; font-size: 13px; font-weight: 600;
        color: var(--secondary-text-color); }}
  .row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 16px; }}
</style></head><body>
{themes}
<script>{SCRIPT}</script>
<script>{CARDS.read_text()}</script>
<script>{mount}</script>
</body></html>
"""


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: preview_cards.py OUTPUT.html")
    Path(sys.argv[1]).write_text(page())


if __name__ == "__main__":
    main()
