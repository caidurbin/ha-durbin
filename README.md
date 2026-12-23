# Durbin Custom Tools

A Home Assistant custom integration that collects small tools in one place.

## Install

1. In Home Assistant, open **Settings > Marketplace**, choose **Add from link**, and enter this repository's URL, with the category **Integration**.
2. Install **Durbin Custom Tools** and restart Home Assistant.
3. Add the integration under **Settings > Devices & services**.

Requires Home Assistant 2026.10 or later. Report problems in this repository's issues.

## Tools

### Music shortcuts

An ordered list of albums and playlists, drawn on dashboards as a grid of square tiles. A tap plays one.

The list lives in the integration, so every dashboard that shows it stays in step. Change it with these actions (admins only):

| Action | What it does |
|---|---|
| `durbin.add_music_shortcut` | Adds a tile: `media_id`, `name`, and optionally `subtitle`, `shuffle`, `art_url` and `position` |
| `durbin.update_music_shortcut` | Changes a tile's `name`, `subtitle`, `shuffle` or `art_url` |
| `durbin.remove_music_shortcut` | Removes a tile |
| `durbin.move_music_shortcut` | Moves a tile to `position`, counted from 0 |

`art_url` is an https URL of a square JPEG, PNG or WebP image, up to 5 MB, on a public host; redirects are followed only to https on public hosts. The integration downloads it once and serves it, so a tile's art keeps working if the source moves. Like files under `/local/`, the art is served without signing in. The list holds at most 100 tiles.

The sensor `sensor.durbin_custom_tools_music_shortcuts` holds the list: its state is the number of tiles, and its `shortcuts` attribute the tiles in order.

#### The card

The integration loads the card on every dashboard; there is no resource to add.

```yaml
type: custom:durbin-music-shortcuts-card
entity: sensor.durbin_custom_tools_music_shortcuts
play_action: script.play_music   # the action a tap runs
columns: 4                       # optional, default 4
shuffle_field: shuffle           # optional: the field that carries the tile's shuffle setting
play_data:                       # optional: more fields to send with every tap
  target_player: media_player.living_room
loading_entity: input_text.loading_media_id   # optional, see below
busy_entity: script.play_music                # optional, see below
```

A tap runs `play_action` with `media_id`, the shuffle setting under `shuffle_field`, and anything in `play_data`. The tile shows a spinner until the action returns. With `loading_entity`, it also shows one on every dashboard while that entity's state equals the tile's media ID, which a script can set while it starts playback. With `busy_entity` as well, that spinner shows only while `busy_entity` is on, typically the script that sets `loading_entity`: if the script stops before clearing it, the spinner still goes. If `busy_entity` doesn't exist, that spinner never shows.

### Music controls

A card with three buttons for one media player: **Background** (the `quiet` button) and **Loud** (`loud`) set its volume to a preset level, and the third (`play_pause`) follows the player: **Pause** while it plays, **Play** while it's paused, and **Nothing to play** otherwise, including while the player is missing. Put it beside the music shortcuts to control what they play.

```yaml
type: custom:durbin-music-controls-card
entity: media_player.living_room   # the player the buttons control
quiet_volume: 0.45                 # optional, default 0.45: the level Background sets, from 0 to 1
loud_volume: 0.6                   # optional, default 0.6: the level Loud sets, from 0 to 1
```

The buttons are Home Assistant's button cards, side by side in a grid that fills the card, so they look as button cards of their own would. In a sections view the card takes 12 columns, and 1 row for each row of buttons (2 with names), so three buttons get the cells of three 4-column button cards.

These options change the buttons:

| Option | Default | What it does |
|---|---|---|
| `button` | `{}` | A card config merged into every button, such as `show_name: false`, or `type: custom:button-card` with its own `styles` |
| `buttons` | `[quiet, loud, play_pause]` | The buttons, in order. An entry that is a card config, rather than one of these names, is shown as it is, among the others; `button` isn't merged into it |
| `columns` | the number of buttons | How many buttons share a row |

For example, two rows of two, with a button of your own before play/pause:

```yaml
type: custom:durbin-music-controls-card
entity: media_player.living_room
columns: 2
buttons:
  - quiet
  - loud
  - type: button
    name: Play in the kitchen
    icon: mdi:speaker-play
    tap_action:
      action: perform-action
      perform_action: script.play_in_the_kitchen
  - play_pause
```

### TV rooms

Each room with a TV is described once: its display, and optionally a receiver that switches inputs and a streamer that opens apps. Its activities are what it can be put on: an app on the streamer, or a receiver input such as a games console. Two actions, which anyone may run, use them:

| Action | What it does |
|---|---|
| `durbin.start_tv_activity` | Turns on the display, the receiver, and the streamer for an app. Once the display is on, it sets the display's input unless the display is already on it, and at the same time sets the receiver's input and opens the app. |
| `durbin.turn_off_tv_room` | Turns off the display and the receiver, then the streamer, unless another room with the same streamer is still on. |

A room counts as on while its receiver is, or its display when it has no receiver. So two rooms that share a streamer through a receiver's zones can be turned off one at a time.

Admins change the rooms with `durbin.set_tv_room`, which adds a room or replaces the one with the same ID, and `durbin.remove_tv_room`:

```yaml
action: durbin.set_tv_room
data:
  room: den                           # lower-case letters, digits and underscores
  name: Den
  display: media_player.den_tv
  display_input: HDMI 1               # optional: the display's input for the receiver
  receiver: media_player.den_receiver # optional
  streamer: media_player.streaming_box  # optional: where apps open; may be the display
  streamer_input: Streaming box       # optional: the receiver input the streamer is on
  activities:
    - name: Videos
      icon: mdi:play
      app: Video App                  # opens on the streamer
    - name: Console
      icon: mdi:gamepad-variant
      receiver_source: Game           # sets the receiver's input
      columns: 3                      # optional, default 6: the button's width in the card
      show_name: false                # optional, default true
  volume_entity: media_player.den_receiver  # optional, for the volume buttons
  volume_buttons:                     # optional
    - name: Quieter
      icon: mdi:volume-minus
      step: down                      # or up
    - name: Medium
      icon: mdi:volume-medium
      level: 0.4
      columns: 4                      # optional, default 4
  off_action:                         # optional: run instead of turning the display off
    action: script.den_tv_art_mode
```

The display has 10 seconds to turn on before its input is set; if it doesn't, the action reports it. The sensor `sensor.durbin_custom_tools_tv_rooms` holds the rooms: its state is how many there are, and its `rooms` attribute the rooms, without their off actions.

#### The card

```yaml
type: custom:durbin-tv-room-card
entity: sensor.durbin_custom_tools_tv_rooms
room: den
part: activities   # optional: activities (the default) or volume
button: {}         # optional: a card config merged into every button
```

`activities` shows a button for each activity, then Off, a full row with a power icon; `volume` shows the volume buttons. The buttons are Home Assistant's button cards. The card takes the whole width of its section and lays them out in the section's own grid, with rows as tall as a button card with its name. So each button sits where it would as a card of its own with `grid_options: {columns: <its columns>, rows: 2}`, except that the card ends on a full row: a card after it starts on the next row. A long press or double tap on a button does nothing.

### Device metrics

Home Assistant's [Prometheus integration](https://www.home-assistant.io/integrations/prometheus/) labels its metrics with the entity, but not with the entity's device. When that integration is set up, this adds a metric to the page it serves, with one series for each enabled entity that has a device:

```
durbin_entity_device_info{entity="light.den_lamp",device_id="0123abcd",device_name="Den lamp",integration="hue"} 1.0
```

`integration` is the one that provides the entity, since several can share a device. Changes to entities and devices show within seconds, without a restart. There is nothing to set.

Join on `entity` to look at whole devices. For example, the devices whose entities from one integration are all unavailable or unknown, which the exporter doesn't tell apart:

```promql
max by (device_id, device_name, integration) (
  homeassistant_entity_available
  * on (entity) group_left (device_id, device_name, integration)
  durbin_entity_device_info
) == 0
```

With more than one Home Assistant instance, add `instance` to the `on` and `by` lists.

The Prometheus integration's `filter` doesn't apply to this metric: it lists entities and device names that the filter leaves out of the others.

## License

MIT
