"""Write a self-contained HTML page that renders the dashboard cards.

    uv run python dev/preview_cards.py preview.html

The page loads the cards from custom_components/durbin/frontend/ and gives them
a stand-in for Home Assistant's `hass` object with made-up data, in a dark and
a light theme. Open it in a browser, or screenshot it, to check how a card
looks without a Home Assistant instance. It covers what a card shows for a
list of tiles, tiles without art, long names, a tile that is loading, an empty
list and a missing entity; and the music controls for a player that is playing,
paused or idle, with and without names, with buttons of one's own, and for a
missing entity; and a TV room's activities and volume buttons, and a room that
doesn't exist. Home Assistant's button card stands in as a plain box.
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
ROOMS_SENSOR = "sensor.durbin_custom_tools_tv_rooms"
# A made-up room with every kind of button: rows of three and of two, a
# button without its name, and volume steps and a level.
DEN = {
    "room": "den",
    "name": "Den",
    "volume_entity": "media_player.den_receiver",
    "activities": [
        {"name": "Videos", "icon": "mdi:play", "columns": 4, "show_name": True},
        {"name": "Shows", "icon": "mdi:television", "columns": 4, "show_name": True},
        {"name": "Films", "icon": "mdi:movie-open", "columns": 4, "show_name": True},
        {
            "name": "Console",
            "icon": "mdi:gamepad-variant",
            "columns": 6,
            "show_name": True,
        },
        {"name": "Radio", "icon": "mdi:radio", "columns": 6, "show_name": False},
    ],
    "volume_buttons": [
        {"name": "Quieter", "icon": "mdi:volume-minus", "step": "down", "columns": 4},
        {"name": "Medium", "icon": "mdi:volume-medium", "level": 0.4, "columns": 4},
        {"name": "Louder", "icon": "mdi:volume-plus", "step": "up", "columns": 4},
    ],
}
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

# Material Design Icons paths (Pictogrammers, Apache 2.0), for the stand-in button.
ICONS = {
    "mdi:piano": (
        "M20 2H4C2.9 2 2 2.9 2 4V20C2 21.11 2.9 22 4 22H20C21.11 22 22 21"
        ".11 22 20V4C22 2.9 21.11 2 20 2M14.74 14H15V20H9V14H9.31C9.86 14"
        " 10.3 13.56 10.3 13V4H13.75V13C13.75 13.56 14.19 14 14.74 14M4 4"
        "H6.8V13C6.8 13.56 7.24 14 7.79 14H8V20H4V4M20 20H16V14H16.26C16."
        "81 14 17.25 13.56 17.25 13V4H20V20Z"
    ),
    "mdi:bullhorn": (
        "M12,8H4A2,2 0 0,0 2,10V14A2,2 0 0,0 4,16H5V20A1,1 0 0,0 6,21H8A1"
        ",1 0 0,0 9,20V16H12L17,20V4L12,8M21.5,12C21.5,13.71 20.54,15.26 "
        "19,16V8C20.53,8.75 21.5,10.3 21.5,12Z"
    ),
    "mdi:pause": ("M14,19H18V5H14M6,19H10V5H6V19Z"),
    "mdi:play": ("M8,5.14V19.14L19,12.14L8,5.14Z"),
    "mdi:music-note-off": (
        "M4.27 3L3 4.27L12 13.27V13.55C11.41 13.21 10.73 13 10 13C7.79 13"
        " 6 14.79 6 17S7.79 21 10 21 14 19.21 14 17V15.27L19.73 21L21 19."
        "73L4.27 3M14 7H18V3H12V8.18L14 10.18Z"
    ),
    "mdi:speaker-play": (
        "M16 15V21L21 18L16 15M12.28 19.81C11.87 19.92 11.45 20 11 20C8.2"
        "4 20 6 17.76 6 15S8.24 10 11 10C12.89 10 14.5 11.06 15.37 12.61C"
        "16.16 12.23 17.06 12 18 12V4C18 2.89 17.1 2 16 2H6C4.89 2 4 2.89"
        " 4 4V20C4 21.11 4.89 22 6 22H13.54C13 21.37 12.54 20.63 12.28 19"
        ".81M11 4C12.11 4 13 4.89 13 6S12.11 8 11 8C9.89 8 9 7.1 9 6C9 4."
        "89 9.89 4 11 4M13.74 13.78C12.7 14.82 12.06 16.24 12 17.81C11.69"
        " 17.93 11.36 18 11 18C9.34 18 8 16.66 8 15S9.34 12 11 12C12.22 1"
        "2 13.27 12.73 13.74 13.78Z"
    ),
    "mdi:power": (
        "M16.56,5.44L15.11,6.89C16.84,7.94 18,9.83 18,12A6,6 0 0,1 12,18A"
        "6,6 0 0,1 6,12C6,9.83 7.16,7.94 8.88,6.88L7.44,5.44C5.36,6.88 4,"
        "9.28 4,12A8,8 0 0,0 12,20A8,8 0 0,0 20,12C20,9.28 18.64,6.88 16."
        "56,5.44M13,3H11V13H13"
    ),
    "mdi:volume-minus": ("M3,9H7L12,4V20L7,15H3V9M14,11H22V13H14V11Z"),
    "mdi:volume-medium": (
        "M5,9V15H9L14,20V4L9,9M18.5,12C18.5,10.23 17.5,8.71 16,7.97V16C17"
        ".5,15.29 18.5,13.76 18.5,12Z"
    ),
    "mdi:volume-plus": (
        "M3,9H7L12,4V20L7,15H3V9M14,11H17V8H19V11H22V13H19V16H17V13H14V11Z"
    ),
    "mdi:television": (
        "M21,17H3V5H21M21,3H3A2,2 0 0,0 1,5V17A2,2 0 0,0 3,19H8V21H16V19H"
        "21A2,2 0 0,0 23,17V5A2,2 0 0,0 21,3Z"
    ),
    "mdi:gamepad-variant": (
        "M7,6H17A6,6 0 0,1 23,12A6,6 0 0,1 17,18C15.22,18 13.63,17.23 12."
        "53,16H11.47C10.37,17.23 8.78,18 7,18A6,6 0 0,1 1,12A6,6 0 0,1 7,"
        "6M6,9V11H4V13H6V15H8V13H10V11H8V9H6M15.5,12A1.5,1.5 0 0,0 14,13."
        "5A1.5,1.5 0 0,0 15.5,15A1.5,1.5 0 0,0 17,13.5A1.5,1.5 0 0,0 15.5"
        ",12M18.5,9A1.5,1.5 0 0,0 17,10.5A1.5,1.5 0 0,0 18.5,12A1.5,1.5 0"
        " 0,0 20,10.5A1.5,1.5 0 0,0 18.5,9Z"
    ),
    "mdi:movie-open": (
        "M20.84 2.18L16.91 2.96L19.65 6.5L21.62 6.1L20.84 2.18M13.97 3.54"
        "L12 3.93L14.75 7.46L16.71 7.07L13.97 3.54M9.07 4.5L7.1 4.91L9.85"
        " 8.44L11.81 8.05L9.07 4.5M4.16 5.5L3.18 5.69A2 2 0 0 0 1.61 8.04"
        "L2 10L6.9 9.03L4.16 5.5M2 10V20C2 21.11 2.9 22 4 22H20C21.11 22 "
        "22 21.11 22 20V10H2Z"
    ),
    "mdi:radio": (
        "M20,6A2,2 0 0,1 22,8V20A2,2 0 0,1 20,22H4A2,2 0 0,1 2,20V8C2,7.1"
        "5 2.53,6.42 3.28,6.13L15.71,1L16.47,2.83L8.83,6H20M20,8H4V12H16V"
        "10H18V12H20V8M7,14A3,3 0 0,0 4,17A3,3 0 0,0 7,20A3,3 0 0,0 10,17"
        "A3,3 0 0,0 7,14Z"
    ),
}

THEMES = {
    "dark": {
        "--primary-text-color": "#e1e1e1",
        "--secondary-text-color": "#9b9b9b",
        "--card-background-color": "#1c1c1c",
        "--divider-color": "rgba(225,225,225,.12)",
        "--primary-color": "#03a9f4",
        "--state-icon-color": "#44739e",
        "background": "#111111",
    },
    "light": {
        "--primary-text-color": "#212121",
        "--secondary-text-color": "#727272",
        "--card-background-color": "#ffffff",
        "--divider-color": "rgba(0,0,0,.12)",
        "--primary-color": "#03a9f4",
        "--state-icon-color": "#44739e",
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
// draws the card's icon and name as the button card lays them out, and
// records the action a tap would run. The icons are Material Design Icons,
// which Home Assistant draws.
const ICONS = __ICONS__;
const taps = [];
customElements.define("preview-button", class extends HTMLElement {
  setConfig(config) {
    const height = ((config.styles || {}).card || []).find((s) => s.height);
    this.innerHTML = "";
    const card = document.createElement("div");
    card.style.cssText = "height:" + (height ? height.height : "100%") + ";"
      + "box-sizing:border-box;display:flex;flex-direction:column;"
      + "align-items:center;justify-content:center;padding:4% 0;cursor:pointer;"
      + "border-radius:12px;border:1px solid var(--divider-color);"
      + "background:var(--card-background-color);font-size:16px;overflow:hidden";
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.style.cssText = "width:40%;height:auto;max-height:80%;"
      + "fill:var(--state-icon-color)";
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", ICONS[config.icon] || "");
    svg.append(path);
    card.append(svg);
    if (config.show_name !== false) {
      const name = document.createElement("div");
      name.style.marginTop = "8px";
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
const ROOMS_SENSOR = __ROOMS_SENSOR__;
const DEN = __DEN__;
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

  const rooms = { [ROOMS_SENSOR]: { state: "1", attributes: { rooms: [DEN] } } };
  mount(slot("tv"), { entity: ROOMS_SENSOR, room: "den" }, rooms,
    "durbin-tv-room-card");
  mount(slot("tv-volume"), { entity: ROOMS_SENSOR, room: "den", part: "volume" },
    rooms, "durbin-tv-room-card");
  mount(slot("tv-missing"), { entity: ROOMS_SENSOR, room: "attic" }, rooms,
    "durbin-tv-room-card");
  const quiet = { [ROOMS_SENSOR]: { state: "1",
    attributes: { rooms: [{ ...DEN, volume_buttons: [] }] } } };
  mount(slot("tv-no-volume"), { entity: ROOMS_SENSOR, room: "den", part: "volume" },
    quiet, "durbin-tv-room-card");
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
  <h2 style="margin-top: 24px">TV room</h2>
  <div class="row">
    <div><h3>Activities and Off, as a section of 12 columns lays them out</h3>
      <div data-slot="tv"></div></div>
    <div><h3>Volume buttons</h3><div data-slot="tv-volume"></div>
      <h3 style="margin-top: 16px">A room that doesn't exist, and one with no
        volume buttons</h3>
      <div data-slot="tv-missing"></div><div data-slot="tv-no-volume"></div></div>
  </div>
</section>"""


def page() -> str:
    covers = {f"{ART}c{i}.svg": cover(*pair) for i, pair in enumerate(COLOURS)}
    mount = (
        MOUNT.replace("__COVERS__", json.dumps(covers))
        .replace("__SHORTCUTS__", json.dumps(SHORTCUTS))
        .replace("__SENSOR__", json.dumps(SENSOR))
        .replace("__PLAYER__", json.dumps(PLAYER))
        .replace("__ROOMS_SENSOR__", json.dumps(ROOMS_SENSOR))
        .replace("__DEN__", json.dumps(DEN))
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
<script>{SCRIPT.replace("__ICONS__", json.dumps(ICONS))}</script>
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
