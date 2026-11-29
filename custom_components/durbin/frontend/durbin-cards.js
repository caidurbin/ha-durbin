// Dashboard cards for Durbin Custom Tools. The integration loads this module
// on every dashboard. Plain JavaScript, with no build step.

const MUSIC_CARD = "durbin-music-shortcuts-card";
const CONTROLS_CARD = "durbin-music-controls-card";
const SERVICE = /^[a-z0-9_]+\.[a-z0-9_]+$/;
// Art URLs come from the integration, but they are checked before going into
// CSS, so a bad value can't break out of url("...").
const ART_URL = /^\/[A-Za-z0-9_./-]+$/;

const BASE_STYLE = `
  :host { display: block; }
  .message { padding: 16px; color: var(--secondary-text-color); }
`;

const STYLE = `${BASE_STYLE}
  .grid {
    display: grid;
    grid-template-columns: repeat(var(--durbin-columns, 4), minmax(0, 1fr));
    gap: var(--durbin-gap, 8px);
  }
  .tile {
    position: relative;
    aspect-ratio: 1 / 1;
    padding: 0;
    overflow: hidden;
    cursor: pointer;
    container-type: inline-size;
    border-radius: var(--ha-card-border-radius, 12px);
    border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color, #e0e0e0));
    background: var(--ha-card-background, var(--card-background-color, #fff));
    box-shadow: var(--ha-card-box-shadow, none);
    color: var(--primary-text-color);
    font: inherit;
  }
  .tile:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .label {
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 8px;
    box-sizing: border-box;
    text-align: center;
    overflow-wrap: anywhere;
    line-height: 1.15;
    font-weight: 600;
    font-size: clamp(9px, 12cqw, 14px);
  }
  .art {
    position: absolute;
    inset: 0;
    background-size: cover;
    background-position: center;
    pointer-events: none;
  }
  .busy {
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    background: rgba(0, 0, 0, 0.45);
    pointer-events: none;
  }
`;

function message(text) {
  const div = document.createElement("div");
  div.className = "message";
  div.textContent = text;
  return div;
}

// Shows a toast, as Home Assistant's own cards do when an action fails.
function notify(card, text, err) {
  card.dispatchEvent(
    new CustomEvent("hass-notification", {
      detail: { message: `${text}: ${(err && err.message) || err}` },
      bubbles: true,
      composed: true,
    }),
  );
}

class DurbinMusicShortcutsCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._pending = new Set();
    this._tiles = new Map();
  }

  static getStubConfig(hass) {
    const entity = Object.keys(hass.states).find(
      (id) => id.startsWith("sensor.") && Array.isArray(hass.states[id].attributes.shortcuts),
    );
    return { entity: entity || "sensor.music_shortcuts", play_action: "script.play_music" };
  }

  setConfig(config) {
    if (!config || typeof config.entity !== "string" || !config.entity) {
      throw new Error("Set entity to the music shortcuts sensor.");
    }
    if (typeof config.play_action !== "string" || !SERVICE.test(config.play_action)) {
      throw new Error("Set play_action to the action a tile runs, such as script.play_music.");
    }
    const playData = config.play_data === undefined ? {} : config.play_data;
    if (playData === null || typeof playData !== "object" || Array.isArray(playData)) {
      throw new Error("play_data must be a mapping of field names to values.");
    }
    const shuffleField = config.shuffle_field === undefined ? "shuffle" : config.shuffle_field;
    if (typeof shuffleField !== "string" || !shuffleField) {
      throw new Error("shuffle_field must be a field name.");
    }
    this._config = { columns: 4, ...config, play_data: playData, shuffle_field: shuffleField };
    // null, not undefined, so a missing entity still counts as a change and
    // the card says so.
    this._stateObj = null;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    // A wrapper card can hand over hass before the config.
    if (!this._config) return;
    const stateObj = hass.states[this._config.entity];
    if (stateObj !== this._stateObj || !this.shadowRoot.childElementCount) {
      this._render();
    } else {
      this._updateBusy();
    }
  }

  getCardSize() {
    const count = this._shortcuts().length;
    return Math.max(1, Math.ceil(count / this._columns())) * 2;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  _columns() {
    return Math.max(1, Math.round(Number(this._config.columns)) || 4);
  }

  _shortcuts() {
    const stateObj = this._hass && this._config ? this._hass.states[this._config.entity] : undefined;
    const list = stateObj ? stateObj.attributes.shortcuts : undefined;
    return Array.isArray(list) ? list : [];
  }

  // Builds the whole card. Runs when the config or the list changes; a change
  // in what is loading only toggles the spinners (_updateBusy).
  _render() {
    if (!this._config) return;
    const root = this.shadowRoot;
    root.replaceChildren();
    this._tiles.clear();
    const style = document.createElement("style");
    style.textContent = STYLE;
    root.append(style);
    if (!this._hass) return;

    this._stateObj = this._hass.states[this._config.entity];
    if (!this._stateObj) {
      root.append(message(`Entity not found: ${this._config.entity}`));
      return;
    }
    const shortcuts = this._shortcuts();
    if (!shortcuts.length) {
      root.append(message("No music shortcuts yet."));
      return;
    }

    const grid = document.createElement("div");
    grid.className = "grid";
    grid.style.setProperty("--durbin-columns", String(this._columns()));
    for (const shortcut of shortcuts) {
      const tile = this._tile(shortcut);
      this._tiles.set(shortcut.media_id, tile);
      grid.append(tile);
    }
    root.append(grid);
    this._updateBusy();
  }

  _tile(shortcut) {
    const name = String(shortcut.name || shortcut.media_id || "");
    const subtitle = String(shortcut.subtitle || "");
    const tile = document.createElement("button");
    tile.className = "tile";
    tile.type = "button";
    tile.title = subtitle ? `${name} · ${subtitle}` : name;
    tile.setAttribute("aria-label", tile.title);

    const label = document.createElement("div");
    label.className = "label";
    label.textContent = name;
    tile.append(label);

    const artUrl = String(shortcut.art_url || "");
    if (ART_URL.test(artUrl)) {
      const art = document.createElement("div");
      art.className = "art";
      art.style.backgroundImage = `url("${artUrl}")`;
      tile.append(art);
    }

    tile.addEventListener("click", () => this._play(shortcut));
    return tile;
  }

  _updateBusy() {
    const states = this._hass ? this._hass.states : {};
    const loading = this._config.loading_entity ? states[this._config.loading_entity] : undefined;
    // With busy_entity, the loading entity counts only while that is on, so a
    // script that stops before clearing it doesn't leave a spinner behind.
    const busyEntity = this._config.busy_entity ? states[this._config.busy_entity] : undefined;
    const running = !this._config.busy_entity || (busyEntity && busyEntity.state === "on");
    const loadingId = loading && running ? loading.state : undefined;
    for (const [mediaId, tile] of this._tiles) {
      const busy = this._pending.has(mediaId) || loadingId === mediaId;
      const overlay = tile.querySelector(".busy");
      if (busy && !overlay) {
        const div = document.createElement("div");
        div.className = "busy";
        const spinner = document.createElement("ha-spinner");
        spinner.setAttribute("size", "small");
        div.append(spinner);
        tile.append(div);
        tile.setAttribute("aria-busy", "true");
      } else if (!busy && overlay) {
        overlay.remove();
        tile.removeAttribute("aria-busy");
      }
    }
  }

  async _play(shortcut) {
    if (!this._hass || this._pending.has(shortcut.media_id)) return;
    const [domain, service] = this._config.play_action.split(".");
    const data = {
      ...this._config.play_data,
      media_id: shortcut.media_id,
      [this._config.shuffle_field]: Boolean(shortcut.shuffle),
    };
    this._pending.add(shortcut.media_id);
    this._updateBusy();
    try {
      await this._hass.callService(domain, service, data);
    } catch (err) {
      console.warn(`${MUSIC_CARD}: ${this._config.play_action} failed`, err);
      notify(this, `Couldn't play ${shortcut.name}`, err);
    } finally {
      this._pending.delete(shortcut.media_id);
      this._updateBusy();
    }
  }
}

const MEDIA_PLAYER = /^media_player\.[a-z0-9_]+$/;
const PLAYING = ["playing", "buffering"];
const DEFAULT_QUIET = 0.45;
const DEFAULT_LOUD = 0.6;

const CONTROLS_STYLE = `${BASE_STYLE}
  .row {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: var(--durbin-gap, 8px);
  }
  /* In a narrow button the name wraps below the icon, rather than breaking
     mid-word beside it. */
  .control {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    align-content: center;
    justify-content: center;
    gap: 2px var(--durbin-control-gap, 8px);
    overflow: hidden;
    min-width: 0;
    height: var(--durbin-control-height, 56px);
    padding: 0 12px;
    box-sizing: border-box;
    cursor: pointer;
    border-radius: var(--durbin-control-radius, var(--ha-card-border-radius, 12px));
    border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color, #e0e0e0));
    background: var(--ha-card-background, var(--card-background-color, #fff));
    box-shadow: var(--ha-card-box-shadow, none);
    color: var(--primary-text-color);
    font: inherit;
    font-size: var(--durbin-control-font-size, 14px);
    font-weight: 500;
  }
  .control:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .control:disabled { cursor: default; color: var(--disabled-text-color, #9b9b9b); }
  .control ha-icon {
    flex: none;
    --mdc-icon-size: var(--durbin-control-icon-size, 24px);
    width: var(--durbin-control-icon-size, 24px);
    height: var(--durbin-control-icon-size, 24px);
  }
  .name {
    min-width: 0;
    overflow: hidden;
    text-align: center;
    line-height: 1.15;
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
  }
`;

function volumeLevel(config, key, fallback) {
  const value = config[key];
  if (value === undefined) return fallback;
  if (typeof value !== "number" || !(value >= 0 && value <= 1)) {
    throw new Error(`${key} must be a volume level from 0 to 1, such as ${fallback}.`);
  }
  return value;
}

class DurbinMusicControlsCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }

  static getStubConfig(hass) {
    const entity = Object.keys(hass.states).find((id) => id.startsWith("media_player."));
    return { entity: entity || "media_player.living_room" };
  }

  setConfig(config) {
    if (!config || typeof config.entity !== "string" || !MEDIA_PLAYER.test(config.entity)) {
      throw new Error("Set entity to a media player, such as media_player.living_room.");
    }
    const showNames = config.show_names === undefined ? true : config.show_names;
    if (typeof showNames !== "boolean") {
      throw new Error("show_names must be true or false.");
    }
    this._config = {
      ...config,
      quiet_volume: volumeLevel(config, "quiet_volume", DEFAULT_QUIET),
      loud_volume: volumeLevel(config, "loud_volume", DEFAULT_LOUD),
      show_names: showNames,
    };
    // undefined, unlike any state, so the next hass renders the buttons.
    this._shownState = undefined;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    // A wrapper card can hand over hass before the config.
    if (!this._config) return;
    // A playing player's state object changes with every position update;
    // only a new state changes the buttons.
    if (this._currentState() !== this._shownState) this._render();
  }

  getCardSize() {
    return 1;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  _currentState() {
    const stateObj = this._hass ? this._hass.states[this._config.entity] : undefined;
    return stateObj ? stateObj.state : null;
  }

  _render() {
    if (!this._config) return;
    const root = this.shadowRoot;
    // Pressing Play or Pause changes the state and so rebuilds the buttons;
    // focus goes back to the same place, for keyboard and switch users.
    const focused = [...root.querySelectorAll(".control")].indexOf(root.activeElement);
    root.replaceChildren();
    const style = document.createElement("style");
    style.textContent = CONTROLS_STYLE;
    root.append(style);
    if (!this._hass) return;

    const state = (this._shownState = this._currentState());
    if (state === null) {
      root.append(message(`Entity not found: ${this._config.entity}`));
      return;
    }
    const available = state !== "unavailable";
    const { quiet_volume: quiet, loud_volume: loud } = this._config;
    const row = document.createElement("div");
    row.className = "row";
    row.append(
      this._button("Quiet", "mdi:volume-low", available, () =>
        this._call("volume_set", { volume_level: quiet }),
      ),
      this._button("Loud", "mdi:volume-high", available, () =>
        this._call("volume_set", { volume_level: loud }),
      ),
      PLAYING.includes(state)
        ? this._button("Pause", "mdi:pause", true, () => this._call("media_pause"))
        : state === "paused"
          ? this._button("Play", "mdi:play", true, () => this._call("media_play"))
          : this._button("Nothing to play", "mdi:music-note-off", false),
    );
    root.append(row);
    const refocus = row.children[focused];
    if (refocus && !refocus.disabled) refocus.focus();
  }

  _button(name, icon, enabled, onClick) {
    const button = document.createElement("button");
    button.className = "control";
    button.type = "button";
    button.title = name;
    button.setAttribute("aria-label", name);
    button.disabled = !enabled;
    const iconEl = document.createElement("ha-icon");
    iconEl.setAttribute("icon", icon);
    button.append(iconEl);
    if (this._config.show_names) {
      const label = document.createElement("span");
      label.className = "name";
      label.textContent = name;
      button.append(label);
    }
    if (onClick) button.addEventListener("click", onClick);
    return button;
  }

  async _call(service, data = {}) {
    if (!this._hass) return;
    try {
      await this._hass.callService("media_player", service, {
        ...data,
        entity_id: this._config.entity,
      });
    } catch (err) {
      console.warn(`${CONTROLS_CARD}: media_player.${service} failed`, err);
      const stateObj = this._hass.states[this._config.entity];
      const name = (stateObj && stateObj.attributes.friendly_name) || this._config.entity;
      notify(this, `Couldn't change ${name}`, err);
    }
  }
}

const CARD_TYPES = [
  {
    type: MUSIC_CARD,
    element: DurbinMusicShortcutsCard,
    name: "Music shortcuts",
    description: "A grid of album and playlist tiles from Durbin Custom Tools.",
  },
  {
    type: CONTROLS_CARD,
    element: DurbinMusicControlsCard,
    name: "Music controls",
    description: "Quiet and loud volume presets, and play or pause, for one media player.",
  },
];

window.customCards = window.customCards || [];
for (const { type, element, name, description } of CARD_TYPES) {
  if (customElements.get(type)) continue;
  customElements.define(type, element);
  window.customCards.push({ type, name, description });
}
