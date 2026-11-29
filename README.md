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

A card with three buttons for one media player: **Quiet** and **Loud** set its volume to a preset level, and the third follows the player: **Pause** while it plays, **Play** while it's paused, and **Nothing to play** otherwise. Put it beside the music shortcuts to control what they play.

```yaml
type: custom:durbin-music-controls-card
entity: media_player.living_room   # the player the buttons control
quiet_volume: 0.45                 # optional, default 0.45: the level Quiet sets, from 0 to 1
loud_volume: 0.6                   # optional, default 0.6: the level Loud sets, from 0 to 1
show_names: true                   # optional, default true: false shows the icons alone
```

The volume buttons are disabled while the player is unavailable. To make the buttons larger, as on a wall tablet, set these CSS custom properties on an element that contains the card:

| Property | Default |
|---|---|
| `--durbin-control-height` | `56px` |
| `--durbin-control-font-size` | `14px` |
| `--durbin-control-icon-size` | `24px` |
| `--durbin-control-radius` | the theme's card radius |
| `--durbin-control-gap` | `8px`, between the icon and the name |

## License

MIT
