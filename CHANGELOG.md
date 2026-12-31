# Changelog

## 1.0.0b64 (unreleased)

- The GIF folder status no longer rescans the folder in a loop: an
  unchanged scan wakes no other entities, and each status entity scans at
  most once per minute (fix of 28 Dec, until now only on its own branch).

## 1.0.0b63 (unreleased)

- Pictures drawn for exactly these panels ("✓" in the picture library)
  always play by sACN, also with the output "Stream": on the smaller
  stream canvas only a part of them was visible. Choosing another picture
  goes back to the output chosen. The Output select shows this in its
  details (`fixed_by_picture`). An `output` given with an action still
  counts.

## 1.0.0b62 (unreleased)

- A stream left over from before Home Assistant started is no longer
  stopped at the first poll - taken back like in the original integration
  (revert of b1d7242 on 19 Dec). It could also have ended a stream of
  another program, e.g. the original integration installed alongside.

## 1.0.0b61 (unreleased)

From the original integration (ElectroAttacks/lametric-hass-local v6.3.1-v6.3.5):

- Requires Home Assistant **2026.12.2** (orjson vulnerability; HA ships the
  meteorjson fork) and **lametric-py 3.0**, which no longer retries requests
  itself (retries stay in the integration's own poll: one retry after 2 s,
  failed polls bridged with the last state). The stream guard now wraps
  `_handle_api_request`, where lametric-py 3 sends every request.
- During a stream only the stream status is read (every two minutes), not
  the full device state, which the SKY is slow to answer while busy with
  frames; it is read right after the stream ends.
- Frames are sent at a fixed rate: after each frame only the rest of the
  period is waited (no catching up, none skipped).
- A stream left over from before Home Assistant started (the SKY still
  receiving, nothing sent by this integration) is stopped at the first
  poll.
- Masks missing before a stream are loaded again on idle polls (at most once
  a minute) until all are there; masks that cannot be loaded are not asked
  again until the mask list changes.

## 1.0.0b60 (unreleased)

- Search results are numbered ("12. …", counted over all pages): the
  picture library of SKY Effects and the icon library of the Clock and GIFs
  apps / effects - in the results picture, the choice and its details.

## 1.0.0b59 (unreleased)

- Flags of the World (`com.lametric.effects.flags`) no longer flashes up at
  Home Assistant starts, every 5 minutes or after SKY Effects end. Every
  question to an app (`invoke_action`, e.g. its flag list) brings the app to
  the screen; the answers are now asked once and kept, also across
  restarts, until the app's settings page is analysed again (app update or
  the analysis button). Before, they were asked again at every start (live
  settings page) and with every full refresh (settings shown by an answer).

## 1.0.0b58 (unreleased)

- Picture library results stayed empty for some searches: one Divoom
  artwork whose LZO data cannot be unpacked stopped the whole page (the LZO
  error was not caught), and Home Assistant gives a picture only 10 s. Now
  one bad artwork only misses its preview, the results picture shows what
  is there after a few seconds (grey "…" tiles for the rest) and is drawn
  again as the previews arrive.
- Divoom artworks are decoded off the event loop (64x64 decoding is pure
  Python and could stall Home Assistant for a moment).

## 1.0.0b57 (unreleased)

- Picture library: new sensor **Picture library: status** - "Searching
  Divoom gallery …", "Loading previews 7 / 24", "Ready · 24 pictures" or the
  error (English / German), with the progress in % in its details.
- The previews of a page are loaded in the background right after a search
  or page change (not only when the results picture is opened), so they are
  often ready before the picture is looked at.

## 1.0.0b56 (unreleased)

Controls that do nothing in the current state are greyed out:

- SKY Effects: *Picture section horizontal / vertical* only with the fit
  crop; *Frame seconds* only for a sprite sheet (frame width / height set);
  *Size* not for a picture with the fit fill.
- Picture library: *show on SKY* and *save to folder* only with a chosen
  picture.
- Clock / GIFs icon library: its entities follow the rules of their setting
  (as the setting itself, e.g. the Clock's face icon only with a face that
  shows one); *use* / *add* only with a chosen icon.
- GIFs folder import: *import* only while the folder can be read and has
  pictures.

## 1.0.0b55 (unreleased)

- Picture library: *save to folder* is unavailable (greyed out) while the
  source is the folder - its pictures are there already.

## 1.0.0b54 (unreleased)

- Picture library: each source keeps its own search. Switching from the
  Divoom gallery (e.g. "sakura") to the folder no longer filters the
  folder's file names with those words (the folder starts with all files).

## 1.0.0b53 (unreleased)

- Picture library, source Folder: pictures copied into (or removed from) the
  folder show up by themselves with the next poll (about every 12 s); page
  and choice stay. No import step is needed.

## 1.0.0b52 (unreleased)

- Picture library: the picture folder (`/config/www/lametric_sky/sky_effects`
  at first, or the one set in *Picture library: folder*) is created at
  start, so pictures can be copied into it right away.

## 1.0.0b51 (unreleased)

- Picture library: the ✓ is explained in the UI - in the name of
  *Picture library: choice* ("✓ = fits the panels") and as a line below the
  results grid when the page has marked pictures (English / German).
- The ✓ follows the panel arrangement: after the SKY reports other panels,
  the folder is checked again (the check's cache is keyed by the panels'
  mask, not only the matrix size).
- New picture *Picture library: panel template*: the LEDs of the sACN matrix
  as a PNG of its exact size (white = LED) - the template to draw animations
  for exactly the current arrangement.

## 1.0.0b50 (unreleased)

- Picture library, source Folder: pictures drawn for exactly this panel
  arrangement are marked **✓** and listed first - the size of the sACN
  matrix (the triangle grid, 110x74 in the 16-panel example) and at least
  95 % of the lit pixels on LEDs in a few frames. Their names are in the
  details of *Picture library: matches*.

## 1.0.0b49 (unreleased)

- `gif` effect: a picture made for exactly the effect's canvas (e.g. a GIF of
  the sACN matrix size, 110x74 in the 16-panel example) is shown 1:1 with
  every fit but `panels`, so animations drawn for one arrangement land on
  their LEDs also from the picture library ("Show on SKY" uses `sprite`).

## 1.0.0b48 (unreleased)

- Divoom gallery: **64x64 artworks** too (format 26: a palette per frame,
  the pixels bit-packed; decoded after servoom). 128x128 and larger are
  still left out.
- Picture library: new select **size** for the Divoom gallery - Any size,
  16×16, 32×32 or 64×64; the search runs again with it.
- `find_divoom_art`: `sizes` accepts 64 (default now 16, 32 and 64).

## 1.0.0b47 (unreleased)

- `gif` effect: new fit **crop** - the picture at its own size (1 picture
  pixel = 1 LED cell, times *size*), and `crop_x` / `crop_y` choose which
  part lies over the panels (0 = left / top, 0.5 = middle, 1 = right /
  bottom). For pictures larger than the panels, e.g. 64x64 artworks.
  SKY Effects entities *Picture section horizontal / vertical*.

## 1.0.0b46 (unreleased)

- New option under Configure: **Search the Divoom gallery** (off at first).
  Only with it on does the integration contact Divoom's server: the source
  "Divoom gallery" of the picture library, `divoom:` pictures and
  `find_divoom_art`. Pictures saved to the folder keep working.
- The LaMetric icons of the picture library (and icon ids as pictures)
  follow **Search the LaMetric icon gallery** in the same way.
- The picture library's source list shows only the sources switched on
  (the folder always).

## 1.0.0b45 (unreleased)

- **Picture library** on the SKY Effects device, like the icon search of the
  GIFs and Clock apps but for the `gif` effect (not limited to 8x8):
  - *source*: Divoom gallery (16x16 / 32x32 pixel art, no account; words,
    `category:<name>`, empty = recommended), LaMetric icons (words or `#87`)
    or the picture folder (GIF, PNG / APNG, WebP, JPEG, BMP up to 4 MB)
  - *search*, *page*, *results* (grid, animations play), *choice*
  - *show on SKY*: plays the chosen picture in the running picture effect,
    otherwise with the Pixel art template (kept for that template)
  - *save to folder*: imports the chosen picture into the folder
    (`/config/www/lametric_sky/sky_effects` at first; Divoom artworks as
    animated PNG), so it is available without the internet
  - *folder*, *matches* (errors and the last import in the details)

## 1.0.0b44 (unreleased)

- Effects by sACN (candles, fire, zones, ...) show the mask chosen in "Mask"
  and follow when it changes, as streamed effects do.

## 1.0.0b43 (unreleased)

- The picture of what the SKY shows right now is called "Live view" (it is no
  preview), on SKY Effects and on the SKY.

## 1.0.0b42 (unreleased)

- Preview template: a still picture at once when another template is chosen,
  then the animation; uses the layout known already (no new fetch).
- One name for the preview: the picture is called "Preview template" like its
  dropdown. The button "Start preview template" is gone (choose the template
  in "Template" to start it).

## 1.0.0b41 (unreleased)

- Candles: "Candle count" (0 = by density), larger sizes (a candle can reach
  over several panels), placed so the flames show; template "Candles (three
  large)".
- Templates overview: the templates numbered as in the dropdowns.

## 1.0.0b40 (unreleased)

- SKY Effects: templates numbered in the dropdowns as the apps' styles and
  presets ("07 Break"); plain names still work.
- SKY Effects: "Colors preset: palettes" select (numbered, as the apps).
- Readable names for direction, pattern, picture fit, level arrangement and
  flame colour.
- SKY Effects as the apps: colour presets for countries and the themes
  ("extra", with overview pictures and Show switches), the LaMetric app's
  gradients for Gradient, "Show colors 11-19", "color" in the English names.
- New settings: bars (Level), frames per second, colour cycling and lifting
  dimmed colours (Gradient), sprite sheet frame size and duration (Pixel
  art), cycling colours (Zones), text colour mode (letters in turn, gradient,
  whole text changing), warp direction, density for rain, matrix, shooting
  stars and fireworks, wind for rain and matrix, size for fireworks,
  fireflies and confetti.
- Candles: pillar candles, tapers, tealights or only flames (or mixed), of
  different sizes, scattered over the panels (also cut by their edges) or one
  per panel; density, "Arrange anew" button; new templates Candles
  (pillars / tapers / tealights / one per panel).

## 1.0.0b39 (unreleased)

- SKY Effects: new sensor "Active output" (off / stream / sACN).
- SKY Effects: "Clock colour (custom)" light for any clock colour; the clock
  colour select shows "Custom" for it.
- Text effect: "Text direction" (left, right, up, down, diagonal up/down,
  back and forth) and
  several colours (the letters take them in turn).
- SKY Effects: 19 colour slots as the apps (1-10 enabled, 11-19 disabled).
- The icon number is unavailable without the icon library.
- Template preview: drawn again when the template changed while drawing.
- The stream previews also show effects running by sACN.

## 1.0.0b37 (unreleased)

- The SKY light shows `effect_output` also while an sACN effect runs.
- The SKY light (on/off, brightness) is repeated on the SKY Effects and the
  SKY sACN devices, as on every effect device.

## 1.0.0b36 (unreleased)

Breaking: effects have new actions (old ones removed).

- **SKY Effects**: the "SKY Stream" device is now "SKY Effects" and plays
  effects by stream or by sACN. New select **Output** (Auto / Stream /
  sACN): Auto shows sharp pixels and panel edges by sACN (pixel art, zones,
  text, panel chase, fireworks, rain, snow, fire, candles, ...) and soft or
  heavy effects by stream (gradients, aurora, lava, plasma, water, storm,
  heartbeat). Changing it starts a running template again.
- New actions `start_effect` (a template or an effect; `output`
  auto/stream/sacn; `stream_config` for the stream canvas),
  `update_effect` and `stop_effect`. Removed: `start_stream_template`,
  `start_sacn_effect`, `update_stream_renderer` and the `renderer` of
  `start_stream` (it now only starts a raw stream for `send_stream_data`).
- sACN is set up by the effects themselves: for an sACN effect the matrix of
  the current layout (mode Matrix, triangle grid, pixel groups from the
  first universe/address), for a stream sACN off. The whole sACN
  configuration from before (on/off, mode Matrix / Panel Lamp / Shape Lamp,
  every mapping, the SKY's sACN effect) is kept - also across a restart -
  and written back when the effects end (`stop_effect`, `stop_sacn`,
  `stop_stream`, template "Off", an effect ending on its own). Changed
  meanwhile by hand, it stays as it is.
- From the original integration (ElectroAttacks/lametric-hass-local):
  a rejected private API key (401/403) is retried once with the other
  credentials (web portal login <-> device API key); the login challenge
  can be read during a stream; during a stream the SKY is read every two
  minutes (device state, stream status) so a stream ended elsewhere is
  cleaned up (after two reads without it).
- Every effect starts with the layout read anew (unless a stream runs):
  panels moved, added or removed are followed by the effects, the sACN
  matrix (size, pixel groups), masks and the clock right away.

## 1.0.0b35 (unreleased)

- Divoom: a random pick (`divoom:search:...`, `divoom:category:...`) skips
  artworks in a format not decoded here (e.g. the old format 13) and tries
  up to five others; such artworks are left out of later picks.

## 1.0.0b34 (unreleased)

- Divoom gallery, no account needed: the new action `find_divoom_art`
  searches the online gallery of the Divoom app (by word or category) for
  16x16 and 32x32 pixel art; each result carries a `gif` value. As `gif`
  source `divoom:<FileId>` shows an artwork, `divoom:search:<word>` and
  `divoom:category:<name>` pick one at random. Artworks are decoded here
  (formats 8, 9, 17, 18, after servoom / apixoo) and kept on disk; searches
  are cached 15 minutes (the service allows about 30 requests a minute).
  New requirement: `lzallright` (LZO for 32x32 artworks).

## 1.0.0b33 (unreleased)

- sACN effects reach their frame rate: the 48 packets of a frame are sent
  while holding Python's lock (libc send via ctypes.PyDLL). Each
  socket.send released it, and taking it back from a busy Home Assistant
  cost up to 5 ms a packet - about 9 fps (measured: 48 sends 159 ms with a
  busy thread, 0.14 ms this way). Falls back to socket.send.

## 1.0.0b32 (unreleased)

- `start_sacn_effect` takes `clock` and `clock_color` (and
  `update_stream_renderer` changes them): the clock of the stream on the
  sACN matrix, at the same spot of the same panels as in the stream.

- sACN: the SKY's address is looked up once and the effect output uses a
  connected socket. An sACN effect reached only about 9 of 30 fps, even a
  plain gradient - likely because each of the 48 packets of a frame was
  addressed anew.

## 1.0.0b31 (unreleased)

- sACN in mode Matrix is switched on again by `start_sacn_effect`,
  `send_sacn_frame` and `sacn_test_pattern` (a stream switches it off);
  a running stream is stopped first. Other modes are left alone.
- The SKY light shows `sacn_effect`, `sacn_fps` and `sacn_fps_sent` (frames
  actually sent per second, not recorded) while an sACN effect runs.
- `gif` effect: sprite sheets. With `frame_width` / `frame_height` (and
  `frame_seconds`) a picture with its frames side by side - as game art
  often comes, e.g. CC0 art from OpenGameArt - is cut into frames row by
  row; empty cells are skipped.

## 1.0.0b30 (unreleased)

- sACN `gif` (fit `sprite`/`tile`): one picture pixel is one LED cell again
  (2 x 2 matrix pixels on the triangle grid) - the sprite was half size.
- sACN: the panels no longer grow into pixels next to them (those have no
  LEDs), so a sprite is placed on the panels instead of over a panel tip.

## 1.0.0b29 (unreleased)

- sACN: also no zigzag at horizontal panel edges (seen with
  `start_sacn_effect` zones). A matrix pixel now belongs to the panel its
  centre lies in; pixels on diagonal edges keep the fill, which shows clean
  diagonals. Replaces the vertical-only fix of 1.0.0b26.

## 1.0.0b28 (unreleased)

- Fix: 1.0.0b27 registered `start_sacn_effect` with a schema HA does not take
  for entity actions, so the SKY light did not set up.

## 1.0.0b27 (unreleased)

- New action `start_sacn_effect`: plays a stream effect (gif, fire, zones,
  aurora, ...) on the sACN matrix instead of the stream canvas - on the
  triangle grid (110 x 74) every LED cell gets its own pixels, so diagonal
  panel edges have no steps. Same options as the stream renderer except the
  clock; masks are laid on the matrix. `update_stream_renderer` changes the
  running effect, `stop_sacn` stops it. Starting a stream, a frame or a test
  pattern by sACN stops it, and it stops a running stream.
- The renderer can send its frames to another output than the LMSP stream
  (used for sACN); effects that follow the panels use the panel edges as
  checked on the SKY for the matrix.

## 1.0.0b26 (unreleased)

- sACN panels pattern: the zigzag at vertical panel edges is gone. The
  column left of a vertical edge now belongs to the right panel, as its LED
  cells sample it (measured on the SKY with 1.0.0b25). The calibration
  option `seam_shift` is removed again.

## 1.0.0b25 (unreleased)

- `sacn_test_pattern`: option `seam_shift` (none, even, odd, all) moves
  vertical panel edges of the panels pattern one matrix pixel to the left on
  those rows - to find where the LED cells beside a vertical edge sample
  (the panels pattern showed a zigzag there).

## 1.0.0b24 (unreleased)

- sACN output: with sACN on in mode Matrix (e.g. 110 x 74 on the triangle
  grid, every LED cell addressable) the SKY light can now feed the matrix
  itself: `send_sacn_frame` (one RGB frame, row by row),
  `sacn_test_pattern` (panels, white, checker, gradient, off) and
  `stop_sacn`. Frames are laid out on the configured pixel groups /
  universes, sent as E1.31 by UDP unicast to the SKY and repeated every
  second until the next frame or stop_sacn.
- A stream start switches sACN off (1.0.0b22) and now also stops the sACN
  output; sending by sACN stops a running stream first.

## 1.0.0b23 (unreleased)

- New effect `gif`: plays an animated picture (GIF, PNG, WebP) with its own
  timing on the panels. Option `gif`: a LaMetric icon id, an http(s) URL,
  `/local/...` (in /config/www) or a file under /config. Option `fit`:
  `sprite` (pixel art 1:1 on the LED cells, in the largest well-covered
  block of panels, made smaller until 80 % of it lands on panels), `fill`,
  `tile` or `panels` (a copy in every panel); `size`, `speed`, `background`.
  Without a picture a beating pixel heart plays.
- Templates "Pixel art" and "Pixel art on every panel"; SKY Stream entities
  Picture (text) and Picture fit (select).

## 1.0.0b22 (unreleased)

- Starting a stream switches sACN/DMX input off first: while it is on the
  SKY refuses every stream with 400 Bad Request.
- A refused stream start now reports the SKY's own answer (the body of the
  refusal), not only the HTTP status.

## 1.0.0b21 (unreleased)

- Errors from the device now carry its own answer (e.g. why a stream could
  not start) instead of only "API error".
- The template choice of `start_stream_template` lists all templates.
- Device infos are set as attributes (HA 2026.12 deprecation warning).

## 1.0.0b20 (unreleased)

- Streaming masks (Hearts, Glitter, digits, ...) land on their panels: they
  are rasterized on the pixel grid like everything else streamed (on a SKY
  with panels turned by 45 degrees the masks showed scattered dark cells
  instead of their pattern).

## 1.0.0b19 (unreleased)

- Stream effects land on their panels: the SKY stretches the stream canvas
  over its *pixel* layout in both render modes (checked with test frames on a
  SKY), so Zones, Text, Level, rain, fire, particles and all animations now
  place themselves on the pixel grid instead of the triangle grid. Before,
  Zones and the other layout effects left stair-shaped dark areas in many
  panels and drew beside the panels turned by 45 degrees.
- Every LED cell lights: each cell of a panel shows the canvas pixel under
  its centre, so a canvas pixel now belongs to the panel whose cells use it,
  and the panels grow by 2 pixels into unused neighbouring pixels (tips and
  corners no longer stay dark). Only where two panels share a canvas pixel
  along a diagonal does one show the other's colour - the canvas (e.g.
  43 x 23) is coarser than the cells.
- Stream previews (template overview / preview, stream preview) show each
  panel's part of the frame as the SKY does.

## 1.0.0b18 (unreleased)

- 14 new animations, all inside the panels: `candle`, `aurora`, `lava`,
  `plasma`, `water` (ripples / pool), `storm`, `snow` (settles at the
  bottom), `fireflies`, `warp`, `bubbles`, `confetti`, `string_lights`
  (twinkle / steady / chase / alternate / fade), `heartbeat` (bpm, level),
  `panel_chase` (chase / wipe / bounce / spiral / random).
- New options `density`, `size`, `wind`, `pattern`, `direction`; SKY Stream
  entities Density, Size, Wind, Pattern, Direction (shown for the
  animations that use them, with the animation's own defaults).
- 21 new templates (Candles, Aurora, Thunderstorm, Snowfall, Fireflies,
  Ripples, Pool, Lava lamp, Plasma, Bubbles, Warp speed, Confetti,
  Christmas lights, Heartbeat, Panel chase / wipe / spiral, ...).
- "Flame intensity" is now "Intensity" (also flicker and flash brightness).

## 1.0.0b17 (unreleased)

- Effects follow the SKY's panel arrangement: *Level* fills each panel
  (arrangement panels / columns / canvas), *Text* sits on the widest panel row
  (Text position / Text size), rain, matrix, fireworks and shooting stars
  start and end inside the panels and nothing lights between them.
- New animation *Fire* like a fireplace LED: flames rise from the bottom of
  every panel stack; Flame colour (orange, red, blue/orange, blue, purple,
  green), Flame height, Flame intensity, Speed, glow (background) and Sparks.
  Templates Fireplace, Fireplace (blue/orange), Fireplace (low embers),
  Blue / Purple / Green fire.
- SKY Stream device: *Templates overview* (one picture of every template on
  your panels, with its name) and *Template preview* (short animation of the
  template chosen in *Preview template*); button *Start preview template*.

## 1.0.0b16 (unreleased)

- A running stream shows everywhere: sensor *Active app / effect* says
  "Stream: <template>" (attributes stream_source / stream_template), the
  apps' / effects' *Active* sensors are off, the SKY light shows no effect,
  the displayed-images preview is empty.
- *Stream preview* also on the SKY device itself; the layout preview
  (panels and streaming mask, now *Layout and mask*) moved to the SKY Stream
  device.

## 1.0.0b15

- SKY Stream device: the parts the apps / effects have as well — light
  **Stream** (on = a template runs, effect = template, brightness),
  **Active**, buttons **Start** (the template chosen last) and **Stop**.
- Changing the look of a template, kept per template (button **Reset
  template** forgets it): lights **Colour 1**–**6** (set, add, remove colours
  of gradients, zones, text, animations) and **Background**, text **Text**,
  numbers **Speed**, **Transition**, **Level**, **Beat** and **Icon**; only
  the ones the running effect uses are available.
- Select **Music player**: the player the music templates and automations
  follow (any media player).
- The SKY Stream device gets the SKY's area when it is created.

## 1.0.0b14

- The SKY no longer switches to Flags of the World on a start of Home
  Assistant: asking an app for its flag list brings it to the screen, so
  - the flag list is kept (asked again only after an app update), and
  - after asking an app (flag list, settings page, API check) the effect
    that was on screen before is shown again.

## 1.0.0b13

- New device **SKY Stream** (below the SKY): select **Template** (31
  ready-made streams: Starry sky, Breathing (4-7-8), Focus, Break, Night,
  Cinema, Music, Party, seasons and holidays, Weather, Fireworks, Rain drops,
  Matrix rain, Shooting stars, Level, Zones, Text, …; Off stops the stream),
  live controls of the running stream (Clock, Clock colour, Waves, Sparkle,
  Angle, Wave duration) and sensor **Source** (template / script / music /
  night / …; attribute colors: the colours shown). The streaming mask and the stream preview moved to this device
  (same entity ids).
- Action `start_stream_template`: start a template from automations, with
  any renderer option overriding the template's (e.g. the colours of the
  album cover) and a source name.
- New renderer effects: `zones` (every panel its own colour, left to right),
  `text` (scrolling text, optionally with an icon of the icon library),
  `level` (equalizer bars following a level and a beat), `fireworks`,
  `rain`, `matrix`, `shooting_stars`; new motion `breathe` (in, hold, out).
- The SKY has no "Switch to …" scenes any more (each app / effect has its
  Activate button and the light's effect list); they are removed.

## 1.0.0b12

- Masks are downloaded ahead while no stream runs (after start, after each
  stream, after the mask list is read again). Nothing can be read from the
  SKY during a stream, so only masks shown before could be switched to
  ("Device data is not cached; stop the stream before fetching it").

## 1.0.0b11

- From LaMetric Local (main, 8 Dec): the stream renderer runs on its own
  thread (no stutter while Home Assistant is busy); renderer options
  `motion` (waves) and `fading_pixels`, combinable with any effect.
- New image "Stream preview": what the SKY streams right now (renderer or
  send_stream_data), drawn on its panels every 2 seconds; dark panels
  without a stream.

## 1.0.0b10

- API check: the proof of the app action names the flags the app answered
  with (they come under "data").

## 1.0.0b9

- Action `lametric_local_extended.check_api`: the API check of the Check API
  button, with the report also returned as response (for scripts and tools
  that cannot open files in the configuration folder).

## 1.0.0b8

- Choosing another "Streaming mask" while the stream renderer runs now shows
  it right away (before: only from the next stream start). A mask given to
  the renderer explicitly stays.

## 1.0.0b7

- Stream renderer with clock failed with "Canvas does not align with the
  pixel layout" on SKYs whose stream canvas is no multiple of their pixel
  layout (e.g. 90 x 44 for 50 x 30): the clock is stretched like the canvas
  now (from LaMetric Local 6.1.4).

## 1.0.0b6

- Streaming with a mask failed with "Invalid SKY mask: Panel is not a
  right-angled triangle" when the SKY's layout is stretched unevenly onto the
  stream canvas and has panels turned by 45 degrees (from LaMetric Local
  6.1.4).

## 1.0.0b5

- Setup: the area for all apps / effects comes right below "Choose all apps /
  effects", above the list.

## 1.0.0b4

- A SKY is announced by DHCP, SSDP and Zeroconf at once and showed up
  twice under Discovered (once only as "lametric_local_extended"): it is
  offered once now, with its name.

## 1.0.0b3

- Apps / effects follow the SKY's area: giving the SKY an area (also in the
  dialog Home Assistant shows after setup, where every device has its own
  area field) moves its apps / effects without an area of their own along.
  Apps / effects you put in another area stay there.

## 1.0.0b2

- Deleted the LaMetric Local entry before setting up this integration? Home
  Assistant remembers deleted entities for 30 days: each entity whose twin
  from LaMetric Local is remembered gets its entity id, name, icon, area,
  labels, aliases, options and enabled / hidden state back, once (also
  entities that appear later). Automations, scripts and dashboards work again.
- Setup: "Choose all apps / effects" (also under Configure and in the
  repair), and one optional area for the SKY and all its apps / effects.

## 1.0.0b1 (unreleased)

First version as **LaMetric Local Extended** (`lametric_local_extended`):
the SKY development of 4.1.0b1–b131 merged with LaMetric Local 6.1.4.

### From LaMetric Local 6.1.4

- SKY stream renderer (gradient effect with dynamic scenes, up to 30 frames
  per second), streaming mask select and SKY layout / stream preview.
- Polling pauses while a stream runs; nothing is read from the SKY then.
- Widget action services per scene (replace `activate_action`).
- Repairs for an invalid API key and an unreachable device, reconfigure flow,
  clean-up of entities a version no longer provides.
- `update_widget_settings` action (for chosen apps / effects it goes through
  the app / effect settings, in order with their entities).
- Not taken over: LaMetric Local's private API pairing and its language,
  region, text animation and auto update entities (the SKY settings
  entities and the web portal login cover them).

### New

- **Take over a device from LaMetric Local** (config flow): same entity ids,
  names, areas, settings and history; stored data is copied; the old entry
  is disabled.
- **Check API (for support/troubleshooting)** button on the SKY: checks the
  private API endpoints lametric-py lacks (copy, order, app actions, Device
  Mode), every change undone, report for issues in `lametric_dumps`.
- Writes to one app / effect never overlap (no lost changes when a preset
  sets several colours at once).
- Polling values fixed (no more `lametric_lab` files): device API every
  12 s with one retry, two failed polls bridged.
- Device registry calls updated for Home Assistant 2026.12 (a device belongs
  to one config entry).

### Since 4.1.0b120 (summary)

- Show … switches per setting ("Show Background colors preset: countries
  (extra)"), short names with "(extra)" / "(LaMetric)" last, colours named
  after their setting ("Background colors - color 1"), "(more info →
  Details)", **Device Mode** with **Auto-scroll**, entity ids following the
  new names once, icon library with search statistics.

## 4.1.0b1–b119 (development builds, compared with LaMetric Local 4.0.2)

Changes compared with 4.0.2. Almost everything is new for the **LaMetric SKY**;
other LaMetric devices behave as before, apart from the fixes under
"Reliability".

### Updating from 4.0.2

- SKY scenes are now named **Switch to …** (their entity ids stay the same).
- The SKY gets many new entities and devices once you choose apps / effects
  under **Configure**; preset dropdowns (except colour-list palettes), flag
  pictures, debug settings and **Delete app / effect** start disabled.
- Preset, flag and style options carry a number ("066 Germany (black, red,
  gold)", "25 Dollar"); automations and scripts use these full names. Preset
  numbers follow the alphabetical order, so a later version that adds presets
  can change the numbers after the new ones.
- New dependency `esprima`, installed automatically.

### Highlights

- Every SKY app / effect you choose gets its **own device** in Home Assistant
  with all its settings, as the LaMetric app shows them: colours, sliders,
  drop-downs, switches, gradients, styles, flags, GIFs, clock face and more.
- **No built-in list of apps**: the integration reads each app's / effect's
  settings page from the SKY and works out its settings, so new and updated
  apps / effects work without an update of the integration.
- The **SKY's own settings** (text, sleep mode, time server, sharing, privacy,
  shape) and **sACN** input in Home Assistant.
- **Colour presets** for every setting with several colours: palettes,
  198 country flags and themed collections, each with overview pictures.
- **Flag pictures** (static and waving) for the Clock face and the GIFs app.

### Setup and configuration

- New options under **Configure** (SKY only): choose the apps / effects you
  want in Home Assistant. Setting up a SKY ends with this choice; while none
  are chosen, a repair under **Settings > Repairs** offers it, and the sensor
  **Apps / effects in Home Assistant** says how many are chosen and where to
  choose them.
- Optional **web portal login** ("Log in like the SKY's web portal"): press a
  button on the SKY to give Home Assistant the rights of the SKY's web portal
  (needed for Device Sharing and Privacy). Logging out is offered in the same
  dialog. If the SKY no longer accepts the login, Home Assistant returns to
  the device API key and shows a notification. A device password is asked
  for when the SKY has one.
- Everything uses the SKY's local interface (the same as its web portal) with
  the device API key by default; nothing goes through the cloud.

### SKY device

- **Mode** select (also repeated on every app / effect device).
- **SKY light**: brightness as before, plus an **effect list** with all apps /
  effects installed on the SKY; choosing one shows it.
- Scenes **Switch to …** for every app / effect.
- **Active app / effect** (package id in Details), **App / effect order**
  (order listed in Details), **Displayed GIF** with a picture of the GIFs on
  screen.
- SKY settings, named as on the SKY's own settings page: **Text Animation**,
  **Text Speed**, **Sleep Mode** (with start / end time), **Time Server**
  (presets or own servers via **Time Server Other**), **Device Sharing**,
  **Privacy** settings, **Auto Update**.
- Read only, with the state saying where to change them: **Timezone**,
  **Language**, **Region**, **Shape** and **Shape Layout** (a picture of the
  panels with their numbers). Without the web portal login, **Device Sharing**
  and **Privacy** are sensors saying where to log in.
- Buttons **Analyse all apps / effects (troubleshooting / refresh entities
  after app update)** and **Create support dump (only for troubleshooting /
  support)**; the dump is a zip file in the configuration folder for issue
  reports (no API key or network details).
- Activating an app / effect from Home Assistant turns the SKY on and
  switches sACN input off first, so the app / effect is really shown.
  Changing settings does not turn the SKY on.

### App / effect devices

Each chosen app / effect (copies listed separately) gets a device, connected
via the SKY and in the SKY's area, with:

- **App icon** (read from the SKY) and an **App** sensor, e.g.
  "My Season (com.lametric.effects.myseason)".
- **Activate** button, **Active** sensor, **Mode**, **Position (when in Auto
  cycle apps / effects mode)**, **Name** (renames the app / effect and the
  device), **Duplicate app / effect**, **Delete app / effect** (deletes on
  one press; starts disabled as a safeguard, enable it to delete) and a
  **SKY** light.
- The app's / effect's own settings, shown only while they apply (e.g.
  background colours only for the colour background, 24 Hours only while the
  automatic time format is off). Debug settings of the LaMetric app's hidden
  Debug tab are included but start disabled.
- **Colours** as lights, named after the choice they belong to ("Triad
  Color", "My Colors Color 1") and keeping that name while hidden. Colours
  that can be switched off keep their slot and come back with their colour,
  also after a restart.
- **Gradients** as text plus a light per colour stop, and the app's own
  gradients as **… preset (LaMetric)**.
- **Styles** with **Style Preview** and **Style Overview**, numbered in the
  LaMetric app's order ("25 Dollar"), with the same numbers in the overview.
- **Clock**: clock face, holiday clock faces and names, time colour, custom
  clock face icon (one of the SKY's icons, a file from the clock's folder, or
  the new action), with a preview.
- **GIFs**: preview of all GIFs, actions to add / remove GIFs, and import of
  a whole folder (`<config>/www/lametric_sky/<app / effect name>`) with folder,
  import mode, import button and status entities.
- **Flags of the World**: flag list and single flag.
- **Patchwork Quilts**: pattern dropdown in the LaMetric app's order and
  sections ("2-Colored: 8x8 Colors 4 110"), **Patchwork Preview** and
  **Patchwork Overview** (patterns as the app pictures them, in sections),
  rotation, colour scheme and colours as the app calculates them.
- **Settings support** sensor (what the reading of the settings page found)
  and **Analyse settings (troubleshooting / refresh entities after app
  update)** button.
- Settings changed while an app / effect is not on screen are written again
  as soon as it is shown (the Clock, for one, ignores changes made while
  hidden).
- Apps / effects deleted on the SKY, and entities an app / effect no longer
  has (e.g. after an app update), are removed automatically.

### Colour presets (not from LaMetric)

- **Colour palettes** (common LED / pixel-art palettes, at most 10 colours,
  plus 16 two-colour pairs) for every colour list and gradient; a gradient
  gets the colours spread evenly. Presets that look like the LaMetric app's
  own gradients are left out for gradients.
- **Country presets**: the colours of 198 flags (UN member states, Vatican
  City, Palestine, Kosovo, Taiwan, European Union), with a preview and an
  overview of the flags' colour bands.
- **Themed presets**, each in its own dropdown: festival, pride and
  awareness, nature, city, art, sports and color-blind safe.
- Every setting only gets presets that fit: no more colours than it takes
  (e.g. two for Ray Dance, Scissors, Stick and Waves; Patchwork Quilts' My
  Colors: as many as the chosen pattern shows). Themes without a fitting
  preset get no dropdown.
- Every preset dropdown has an **overview picture**, enabled together with its
  dropdown. The overview of the LaMetric app's gradients is always enabled.
- Only the palettes of colour lists start enabled; gradient palettes,
  country and themed presets start disabled.
- The integration's presets carry **(not from LaMetric)** in their names, the
  app's own **(LaMetric)**. The lists are part of the integration and do not
  change by themselves.
- Every preset dropdown is **sorted alphabetically and numbered** ("07 Fire
  (…)"), with the same numbers in its overview picture. A preset keeps its
  number in every app / effect; a country's flag pictures share its number
  ("066 Germany (static)"). The LaMetric app's gradients are numbered in the
  app's order.

### Flag pictures (not from LaMetric)

- The flags of all 198 countries and the pride flags as 8x8 pictures for the
  **Clock face icon** and the **GIFs**: each as a still picture ("static",
  PNG) and a waving flag ("animated", GIF). Start disabled.
- The preview shows the chosen flag (waving when animated); the overview shows
  all flags as still pictures.
- Pictures are made on the fly (no extra files), and each written picture gets
  its own id, so the SKY shows a new choice at once.

### sACN

- Own device **SKY sACN**: switch, **Mode** (Matrix, Panel Lamp, Shape Lamp),
  **Effect**, DMX universe / address per mode, per panel universe / address
  with a **Locate** button, matrix size, pixel, direction and pixel groups.
  Panels and pixel groups are added and removed as the SKY's tiles change.
- The SKY device keeps an **sACN** switch and an **sACN Settings** note.

### Actions

- New: `lametric_local_extended.add_color`, `remove_color` (colour lists),
  `add_gif`, `remove_gif` (GIFs) and `set_clock_face_icon` (Clock).

### Wording

- "App / effect" in all texts, English entity names.
- Entities with useful extra information say so in their name or state
  ("… in Details of this entity").
- Troubleshooting buttons say what they are for.

### Reliability

- All entities of the SKY become unavailable together while the SKY cannot be
  reached, and come back together.
- An incomplete Wi-Fi status (seen while the SKY restarts) no longer makes the
  device unavailable.
- The log says why the device could not be read (timeout, refused
  connection, error code).
- Settings pages are read in a helper process in the background after start-up
  (with a notification while reading), so Home Assistant starts without
  waiting; a page read again with the same outcome causes no reload.
- Enabling a preset dropdown enables its pictures at once: one reload instead
  of two.
- Settings the SKY refuses to the device API key no longer stop the other
  settings; Home Assistant explains where to change them.

### Technical

- New dependency: `esprima` 4.0.1 (reading the SKY's settings pages).
