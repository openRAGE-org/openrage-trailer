# OpenRAGE trailer

English promo trailer for [OpenRAGE](https://github.com/Two-Play/openrage), 1920×1080, 30 fps.
The picture is generated with Pillow; the timing of every scene is set per cut in `CUTS` in `render.py`.

| Video | Cut | Length | Music |
|---|---|---|---|
| `openrage-trailer-v1.mp4` | `classic` | 53 s | synth-pop pulse, A minor (`music_v1.py`, synthesised) |
| `openrage-trailer-v2.mp4` | `classic` | 53 s | dark cinematic / trap, D minor (`music_v2.py`, synthesised) |
| `openrage-trailer-fluctuation-60s.mp4` | `long` | 60 s | "Fluctuation 5 (60)", Audio Network (licensed library track, not in the repo) |
| `openrage-trailer-fluctuation-30s.mp4` | `short` | 30 s | the same track, 0–22.2 s crossfaded into its ending from 51.8 s |
| `openrage-trailer-gta6-30s.mp4` | `gta6` | 30 s | "Neutrality 7 (30)", Audio Network (GB-FFM-26-07530), with a GTA VI highlight |

The synthesised tracks need no licence. "Fluctuation 5" is production music from Audio Network
(ISRC GB-FFM-26-02476); publishing a video with it needs a matching Audio Network licence.

## Build

Needs Python 3 with Pillow and NumPy, `ffmpeg` and the Inter font
(`/usr/share/fonts/rsms-inter-fonts/`).

```sh
python3 music_v1.py out/music-v1.wav
python3 music_v2.py out/music-v2.wav
python3 render.py out/openrage-trailer-v1.mp4 out/music-v1.wav --cut classic
python3 render.py out/openrage-trailer-v2.mp4 out/music-v2.wav --cut classic

# own track (here: Audio Network "Fluctuation 5 (60)", 120 BPM, 2 s bars)
ffmpeg -i TRACK.mp3 out/music-fluctuation-60.wav
ffmpeg -i TRACK.mp3 -filter_complex "[0:a]atrim=0:22.2,asetpts=PTS-STARTPTS[a];[0:a]atrim=51.8:60,asetpts=PTS-STARTPTS[b];[a][b]acrossfade=d=0.4:c1=tri:c2=tri" out/music-fluctuation-30.wav
python3 render.py out/openrage-trailer-fluctuation-60s.mp4 out/music-fluctuation-60.wav --cut long
python3 render.py out/openrage-trailer-fluctuation-30s.mp4 out/music-fluctuation-30.wav --cut short

python3 render.py out/preview --preview --cut short    # a few stills, no video
```

Texts are in `FEATURES` and `RAPID`, the timing of each cut in `CUTS` (all in seconds). For a new track,
find its bar length and section changes and add a cut whose scene boundaries fall on bar lines.
Renders go to `out/`, which is not tracked.

## Assets

`assets/screenshots/` and `assets/logo.svg` are copied from the OpenRAGE repository (`docs/images/`,
`crates/openrage-gui/ui/logo.svg`). The screenshots show OpenRAGE displaying files from the author's
own copy of the game.

OpenRAGE is an independent community project, not affiliated with or endorsed by Rockstar Games,
Take-Two Interactive or the OpenIV team.
