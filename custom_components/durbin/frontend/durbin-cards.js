// Dashboard cards for Durbin Custom Tools. The integration loads this module
// on every dashboard. Plain JavaScript, with no build step.

const MUSIC_CARD = "durbin-music-shortcuts-card";
const CONTROLS_CARD = "durbin-music-controls-card";
const SERVICE = /^[a-z0-9_]+\.[a-z0-9_]+$/;
// Art URLs come from the integration, but they are checked before going into
// CSS, so a bad value can't break out of url("...").
const ART_URL = /^\/[A-Za-z0-9_./-]+$/;

const STYLE = `
  :host { display: block; }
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
  .message { padding: 16px; color: var(--secondary-text-color); }
`;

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
      root.append(this._message(`Entity not found: ${this._config.entity}`));
      return;
    }
    const shortcuts = this._shortcuts();
    if (!shortcuts.length) {
      root.append(this._message("No music shortcuts yet."));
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

  _message(text) {
    const div = document.createElement("div");
    div.className = "message";
    div.textContent = text;
    return div;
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
      this.dispatchEvent(
        new CustomEvent("hass-notification", {
          detail: { message: `Couldn't play ${shortcut.name}: ${(err && err.message) || err}` },
          bubbles: true,
          composed: true,
        }),
      );
    } finally {
      this._pending.delete(shortcut.media_id);
      this._updateBusy();
    }
  }
}

const MEDIA_PLAYER = /^media_player\.[a-z0-9_]+$/;
const PLAYING = ["playing", "buffering"];
const CONTROLS = ["quiet", "loud", "play_pause"];
const DEFAULT_QUIET = 0.45;
const DEFAULT_LOUD = 0.6;

// Fills the card's height, so that in a sections view each button fills its
// cell as a button card of its own would; elsewhere the rows take the height
// of the buttons. The rows' minimum is 0, not their content, because a button
// card's icon grows with its width and would otherwise make a row taller than
// its cell. The gaps are those of a sections grid, or of a grid card.
const CONTROLS_STYLE = `
  :host { display: block; height: 100%; }
  [hidden] { display: none !important; }
  .grid {
    display: grid;
    grid-template-columns: repeat(var(--durbin-columns, 3), minmax(0, 1fr));
    grid-auto-rows: minmax(0, 1fr);
    column-gap: var(--column-gap, var(--grid-card-gap, 8px));
    row-gap: var(--row-gap, var(--grid-card-gap, 8px));
    height: 100%;
  }
  .slot { min-width: 0; min-height: 0; }
  .message { padding: 16px; color: var(--secondary-text-color); }
`;

function isMapping(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function volumeLevel(config, key, fallback) {
  const value = config[key];
  if (value === undefined) return fallback;
  if (typeof value !== "number" || !(value >= 0 && value <= 1)) {
    throw new Error(`${key} must be a volume level from 0 to 1, such as ${fallback}.`);
  }
  return value;
}

// The base of the cards made of dashboard buttons. Each button is a card
// config, a button card unless the card says otherwise, in the hui-card
// wrapper that Home Assistant's own stack and grid cards use. So the buttons
// look and behave like the ones a dashboard would have without the card. A
// subclass says which buttons show and what they do (`_buttons`), and how
// they are laid out (`_style`).
class DurbinButtonsCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._cells = [];
  }

  set hass(hass) {
    this._hass = hass;
    this._update();
  }

  set preview(preview) {
    this._preview = preview;
    for (const cell of this._cells) if (cell.element) cell.element.preview = preview;
  }

  // Starts again from an empty grid. Subclasses call it from setConfig.
  async _build() {
    const build = (this._buildId = {});
    const root = this.shadowRoot;
    root.replaceChildren();
    this._cells = [];
    this._ready = false;
    const style = document.createElement("style");
    style.textContent = this._style();
    this._message = document.createElement("div");
    this._message.className = "message";
    this._message.hidden = true;
    this._grid = document.createElement("div");
    this._grid.className = "grid";
    this._setUpGrid(this._grid);
    root.append(style, this._message, this._grid);

    // hui-card is defined wherever a dashboard is; the card helpers stand in
    // for it elsewhere.
    this._wrap = Boolean(customElements.get("hui-card"));
    if (!this._wrap && !this._helpers) {
      try {
        this._helpers = await window.loadCardHelpers();
      } catch (err) {
        console.warn(`${this.localName}: no card helpers`, err);
      }
    }
    // A newer config may have arrived while the helpers loaded.
    if (build !== this._buildId) return;
    if (!this._wrap && !this._helpers) {
      this._showMessage("Home Assistant's card helpers didn't load.");
      return;
    }
    this._ready = true;
    this._update();
  }

  _setUpGrid(_grid) {}

  _showMessage(text) {
    this._message.textContent = text;
    this._message.hidden = !text;
    this._grid.hidden = Boolean(text);
  }

  // Runs on every hass update. `_buttons` gives the buttons, as
  // { config, columns }, or a message to show instead. A button is made again
  // only when its config changes.
  _update() {
    if (!this._hass || !this._ready) return;
    const buttons = this._buttons();
    if (typeof buttons === "string") {
      this._showMessage(buttons);
      return;
    }
    this._showMessage("");
    while (this._cells.length > buttons.length) this._cells.pop().slot.remove();
    while (this._cells.length < buttons.length) {
      const slot = document.createElement("div");
      slot.className = "slot";
      this._grid.append(slot);
      this._cells.push({ slot, key: null, element: null });
    }
    buttons.forEach(({ config, columns }, index) => {
      const cell = this._cells[index];
      cell.slot.style.gridColumn = columns ? `span ${columns}` : "";
      const key = JSON.stringify(config);
      if (key !== cell.key) {
        cell.key = key;
        cell.element = this._create(cell, config);
        cell.slot.replaceChildren(cell.element);
      } else {
        cell.element.hass = this._hass;
      }
    });
  }

  _create(cell, config) {
    if (this._wrap) {
      // As Home Assistant's stack card makes its cards. hui-card handles
      // errors, visibility, and custom cards that load late.
      const element = document.createElement("hui-card");
      element.hass = this._hass;
      element.preview = Boolean(this._preview);
      element.config = config;
      element.load();
      return element;
    }
    const element = this._helpers.createCardElement(config);
    element.hass = this._hass;
    // A custom card that isn't defined yet asks to be made again once it is.
    element.addEventListener(
      "ll-rebuild",
      (ev) => {
        ev.stopPropagation();
        if (cell.element !== element) return;
        cell.key = null;
        this._update();
      },
      { once: true },
    );
    return element;
  }
}

function buttonOption(config) {
  const button = config.button === undefined ? {} : config.button;
  if (!isMapping(button) || (button.type !== undefined && typeof button.type !== "string")) {
    throw new Error("button must be a card config, such as { show_name: false }.");
  }
  return button;
}

class DurbinMusicControlsCard extends DurbinButtonsCard {
  static getStubConfig(hass) {
    const entity = Object.keys(hass.states).find((id) => id.startsWith("media_player."));
    return { entity: entity || "media_player.living_room" };
  }

  setConfig(config) {
    if (!config || typeof config.entity !== "string" || !MEDIA_PLAYER.test(config.entity)) {
      throw new Error("Set entity to a media player, such as media_player.living_room.");
    }
    const button = buttonOption(config);
    const buttons = config.buttons === undefined ? CONTROLS : config.buttons;
    if (
      !Array.isArray(buttons) ||
      !buttons.length ||
      !buttons.every((b) => CONTROLS.includes(b) || (isMapping(b) && typeof b.type === "string"))
    ) {
      throw new Error(
        `buttons must list ${CONTROLS.join(", ")} or cards of your own, in the order to show them.`,
      );
    }
    const columns = config.columns === undefined ? buttons.length : config.columns;
    if (!Number.isInteger(columns) || columns < 1) {
      throw new Error("columns must be a whole number from 1.");
    }
    this._config = {
      ...config,
      quiet_volume: volumeLevel(config, "quiet_volume", DEFAULT_QUIET),
      loud_volume: volumeLevel(config, "loud_volume", DEFAULT_LOUD),
      button,
      buttons,
      columns,
    };
    this._build();
  }

  // As a button card counts: 4 for the icon and 1 for the name.
  getCardSize() {
    return this._rows() * (this._namesHidden() ? 4 : 5);
  }

  // A button card takes 1 row, or 2 with its name. 12 columns, rather than
  // the full width, is what three 4-column buttons take in a section of any
  // width.
  getGridOptions() {
    return { columns: 12, rows: this._rows() * (this._namesHidden() ? 1 : 2) };
  }

  _namesHidden() {
    return Boolean(this._config && this._config.button.show_name === false);
  }

  _rows() {
    return this._config ? Math.ceil(this._config.buttons.length / this._config.columns) : 1;
  }

  _style() {
    return CONTROLS_STYLE;
  }

  _setUpGrid(grid) {
    grid.style.setProperty("--durbin-columns", String(this._config.columns));
  }

  // A missing player shows the buttons as an idle one does. Play/pause is
  // made again when the player starts or stops playing.
  _buttons() {
    const stateObj = this._hass.states[this._config.entity];
    const state = stateObj ? stateObj.state : undefined;
    return this._config.buttons.map((spec) => ({ config: this._cardConfig(spec, state) }));
  }

  _cardConfig(spec, state) {
    if (isMapping(spec)) return spec;
    const entity = this._config.entity;
    const run = (service, data) => ({
      action: "perform-action",
      perform_action: `media_player.${service}`,
      target: { entity_id: entity },
      ...(data ? { data } : {}),
    });
    let button;
    if (spec === "quiet") {
      button = {
        name: "Background",
        icon: "mdi:piano",
        tap_action: run("volume_set", { volume_level: this._config.quiet_volume }),
      };
    } else if (spec === "loud") {
      button = {
        name: "Loud",
        icon: "mdi:bullhorn",
        tap_action: run("volume_set", { volume_level: this._config.loud_volume }),
      };
    } else if (PLAYING.includes(state)) {
      button = { name: "Pause", icon: "mdi:pause", tap_action: run("media_pause") };
    } else if (state === "paused") {
      button = { name: "Play", icon: "mdi:play", tap_action: run("media_play") };
    } else {
      button = { name: "Nothing to play", icon: "mdi:music-note-off", tap_action: { action: "none" } };
    }
    return {
      type: "button",
      show_name: true,
      show_icon: true,
      hold_action: { action: "none" },
      double_tap_action: { action: "none" },
      ...this._config.button,
      ...button,
    };
  }
}

const TV_CARD = "durbin-tv-room-card";
const TV_PARTS = ["activities", "volume"];
const ROOM_ID = /^[a-z0-9_]+$/;

// The grid of the section the card is in, with rows as tall as a button card
// with its name there, so each button sits where it would as a card of its
// own. Outside a section, a 12-column grid.
const TV_STYLE = `
  :host { display: block; }
  [hidden] { display: none !important; }
  .grid {
    display: grid;
    grid-template-columns: repeat(var(--grid-column-count, 12), minmax(0, 1fr));
    grid-auto-rows: calc(2 * var(--row-height, 56px) + var(--row-gap, 8px));
    column-gap: var(--column-gap, var(--grid-card-gap, 8px));
    row-gap: var(--row-gap, var(--grid-card-gap, 8px));
  }
  .slot { min-width: 0; min-height: 0; }
  .message { padding: 16px; color: var(--secondary-text-color); }
`;

// How many rows the grid places `spans` in, filling each row in order.
function packedRows(spans) {
  let rows = 0;
  let used = 12;
  for (const span of spans) {
    if (used + span > 12) {
      rows += 1;
      used = 0;
    }
    used += span;
  }
  return rows;
}

// One TV room's activity buttons and Off, or its volume buttons, from the TV
// rooms sensor. A tap runs the integration's actions, or changes the room's
// volume.
class DurbinTvRoomCard extends DurbinButtonsCard {
  static getStubConfig(hass) {
    const entity = Object.keys(hass.states).find(
      (id) => id.startsWith("sensor.") && Array.isArray(hass.states[id].attributes.rooms),
    );
    const rooms = entity ? hass.states[entity].attributes.rooms : [];
    return {
      entity: entity || "sensor.tv_rooms",
      room: rooms.length ? rooms[0].room : "living_room",
    };
  }

  setConfig(config) {
    if (!config || typeof config.entity !== "string" || !config.entity) {
      throw new Error("Set entity to the TV rooms sensor.");
    }
    if (typeof config.room !== "string" || !ROOM_ID.test(config.room)) {
      throw new Error("Set room to a TV room's ID, such as living_room.");
    }
    const part = config.part === undefined ? "activities" : config.part;
    if (!TV_PARTS.includes(part)) {
      throw new Error(`part must be ${TV_PARTS.join(" or ")}.`);
    }
    this._config = { ...config, part, button: buttonOption(config) };
    this._build();
  }

  // As button cards count, 5 for each row of them.
  getCardSize() {
    const buttons = this._hass && this._config ? this._buttons() : [];
    return Array.isArray(buttons) ? Math.max(1, packedRows(buttons.map((b) => b.columns)) * 5) : 1;
  }

  // The card takes the section's whole width, so its grid is the section's.
  // The rows follow the room's buttons, which arrive with the sensor.
  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  _style() {
    return TV_STYLE;
  }

  _buttons() {
    const { entity, room: roomId, part } = this._config;
    const stateObj = this._hass.states[entity];
    if (!stateObj) return `Entity not found: ${entity}`;
    const rooms = Array.isArray(stateObj.attributes.rooms) ? stateObj.attributes.rooms : [];
    const room = rooms.find((r) => r.room === roomId);
    if (!room) return `No TV room ${roomId}.`;
    // A long press or double tap does nothing, as the buttons have no entity
    // to show.
    const button = (fields) => ({
      type: "button",
      show_name: true,
      show_icon: true,
      hold_action: { action: "none" },
      double_tap_action: { action: "none" },
      ...this._config.button,
      ...fields,
    });
    const run = (action, fields) => ({ action: "perform-action", perform_action: action, ...fields });
    const icon = (item) => (item.icon ? { icon: item.icon } : {});
    const columns = (item, fallback) => Math.min(12, Math.max(1, Number(item.columns) || fallback));
    if (part === "volume") {
      const target = { entity_id: room.volume_entity };
      const buttons = room.volume_buttons || [];
      if (!buttons.length) return `The TV room ${roomId} has no volume buttons.`;
      return buttons.map((b) => ({
        columns: columns(b, 4),
        config: button({
          show_state: false,
          name: b.name,
          ...icon(b),
          tap_action:
            b.level !== null && b.level !== undefined
              ? run("media_player.volume_set", { target, data: { volume_level: b.level } })
              : run(`media_player.volume_${b.step}`, { target }),
        }),
      }));
    }
    const namesShown = this._config.button.show_name !== false;
    const activities = (room.activities || []).map((a) => ({
      columns: columns(a, 6),
      config: button({
        show_name: namesShown && a.show_name !== false,
        name: a.name,
        ...icon(a),
        tap_action: run("durbin.start_tv_activity", {
          data: { room: room.room, activity: a.name },
        }),
      }),
    }));
    // Off is always a full row with the power icon.
    const off = {
      columns: 12,
      config: button({
        name: "Off",
        icon: "mdi:power",
        tap_action: run("durbin.turn_off_tv_room", { data: { room: room.room } }),
      }),
    };
    return [...activities, off];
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
    description: "Volume presets, and play or pause, for one media player.",
  },
  {
    type: TV_CARD,
    element: DurbinTvRoomCard,
    name: "TV room",
    description: "A TV room's activity buttons, or its volume buttons, from Durbin Custom Tools.",
  },
];

window.customCards = window.customCards || [];
for (const { type, element, name, description } of CARD_TYPES) {
  if (customElements.get(type)) continue;
  customElements.define(type, element);
  window.customCards.push({ type, name, description });
}
