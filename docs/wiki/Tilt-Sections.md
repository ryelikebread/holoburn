# Tilt sections

A normal [Tilt](Tilt.md) disc keeps up to four pictures in one place. **Tilt sections** put a separate tilt set at each of up to four spots on the disc: 12, 3, 6 and 9 o'clock. That is up to 16 pictures on one DVD-R.

Experimental. The layout works through the unchanged engine, but it has not been checked on a burned disc yet. Burn the [test set](#try-it-first) before you spend a good picture on it.

## How it works

The patterns on a disc run along the track, and a picture lights up when you tip the disc across the track. The tracks are circles, so the direction changes around the disc:

| Spot | The tracks run | Tip the disc |
|---|---|---|
| 12 and 6 o'clock | left to right | **left or right** |
| 3 and 9 o'clock | up and down | **towards you or away from you** |

So the spots on the same line (12 and 6, or 3 and 9) light **together**, at the same tilt. The spots on different lines never light together: tip the other way to switch. Inside a spot, picture 1 lights first (about 15°), then 2 (about 23°), 3 (about 31°) and 4 (about 40°).

HoloBurn builds each of the four engine pictures as one canvas that holds picture *k* of every spot, so no spot shares its dots with another. They are not dimmer than a normal tilt disc.

## Make one

1. Import the pictures in the [Asset Library](Asset-Library.md).
2. Send them with `POST /api/generate/tilt` and a `sections` field, or with `holoburn generate tilt --section`:

```bash
holoburn generate tilt --name sections \
  --section 12=ID1,ID2 --section 3=ID3,ID4 --section 6=ID5,ID6 --section 9=ID7,ID8
```

`sections` is a JSON list. Each spot takes:

| Field | Default | What it does |
|---|---|---|
| `position` | | `12`, `3`, `6` or `9` (also `top`, `right`, `bottom`, `left`). |
| `angle` | | Instead of `position`: degrees clockwise from 12 o'clock, for example `45`. |
| `library_item_ids` | | 1–4 image IDs in tilt order, or one Tilt Set ID. Or give `sample_images` (names of the built-in samples). |
| `width` | 36 mm | The longer side of the pictures. |
| `radius` | 40 mm | How far from the centre the middle of the picture is. |
| `rotate` | 0° | Turns the pictures, clockwise. |

Spots with fewer pictures stay dark at the higher tilts. `--set sections=JSON` sets `width`, `radius` and `rotate` from the command line. An AI assistant uses `generate_tilt` with `sections`.

Next to the ISO you get `sections-guide.txt`, with the viewing steps for this disc. The output's `meta.json` lists the spots, which way each one tips, and any warnings.

## Look at it

Use one small light in a dark room, close to your head. Hold the disc flat so that you see the light's reflection in the hub: you are then looking straight down at it. Tip it slowly **left and right** for the 12 and 6 spots, then **towards and away** for the 3 and 9 spots.

Look from above, not from in front. From in front, the 3 and 9 spots are already far from their starting angle while the disc is flat, so as you tip it towards you they can light from the last picture to the first.

## Limits

- **DVD-R only.** BD-R is refused until it is checked on a real disc.
- **Not with vertical parallax.** Sections already use both directions, so leave **Parallax** on horizontal.
- **Keep each picture near its 12/3/6/9 line.** Towards the diagonals both tilts work, so the picture shows at two tilts. HoloBurn warns when a picture reaches further than about 30° off its line.
- **The spots must not overlap.** The check uses the square that holds each picture, so a narrow picture may be refused where it would just fit: make it a little smaller. A picture too close to the hub or the rim gives a warning.
- **There is no tab for it yet.** Use the API, the command line or an assistant.
- A [Mixtape](Mixtape.md) ring is kept clear of every spot.

## Try it first

`scripts/make_sections_test_set.py` makes sixteen labelled pictures: the clock number in big digits and one bar per tilt level.

```bash
python scripts/make_sections_test_set.py ./sections-test --levels 2
```

Import them, build a disc with the four spots, burn it and check:

1. Tipping left and right lights 12 and 6, and leaves 3 and 9 dark.
2. Tipping towards and away lights 3 and 9, and leaves 12 and 6 dark.
3. Level 2 comes at a bigger tilt than level 1.

If the 3 and 9 spots stay dark, please report it as a [disc report](https://github.com/Tymec/holoburn/issues/new?template=disc_report.yml): then only 12 and 6 work, and the quarter-turn [vertical](Vertical-Parallax.md) disc is the way to the other direction.
