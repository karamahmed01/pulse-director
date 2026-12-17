# Real Media & Music Sources & License Policy

Pulse Director defaults to authentic real imagery and real musical recordings (avoiding AI-generated images and robotic TTS), while giving the creator **full freedom** to pull any archive media, direct HTTP(S) URLs, or local files they want to use.

---

## License Policy (`--license-mode`)

Both `fetch_media.py` and `fetch_music.py` default to `--license-mode any`:
- **`any` (default)**: Downloads any matching archive result or direct URL (`--urls` / `--url`) without blocking the creator, while logging each asset's true license status in `work/CREDITS.md` and `manifest.json`.
- **`open-nc`**: Restricts archive results to open licenses including `CC-BY-NC` (rejects `ND` and copyrighted works).
- **`open` (`--strict-open`)**: Strictly filters to commercial-safe open licenses (`CC0`, `Public Domain`, `PDM`, `CC-BY`, `CC-BY-SA`).

---

## Visual Media Sources (`scripts/fetch_media.py`)

| Source Key | Archive | Best For |
|---|---|---|
| `cma` | Cleveland Museum of Art Open Access API | Classical engravings, etchings, historical prints, maps, paintings |
| `loc` | Library of Congress Prints & Photographs API | Historic documentary photography, architectural plates, posters, newspapers |
| `wikimedia` | Wikimedia Commons API | Documentary photography, news, architecture, portraits, science |
| `nasa` | NASA Image and Video Library API | Space, orbital Earth photography, rockets, schematics, mission control |
| `openverse` | Openverse Open-Licensed Media API | Contemporary photography, street scenes, everyday objects, textures |
| `aic` | Art Institute of Chicago API *(optional)* | Fine art & woodblocks *(IIIF CDN may return HTTP 403 to non-browsers; prefer `cma` + `loc`)* |
| `--urls` | Direct HTTP(S) URLs | Any creator-supplied image URL (`--urls "https://...,https://..."`) |

---

## Music Sources (`scripts/fetch_music.py`)

- **Creator-Provided Track**: Any local `.wav`, `.mp3`, `.flac`, `.ogg`, or `.m4a` file, or any direct URL via `--url`.
- **Wikimedia Commons Audio**: Live orchestral recordings (e.g., Musopen / Modena Chamber Orchestra), solo acoustic instruments, percussion, historical jazz.
- **Openverse Audio**: Creative Commons and public-domain tracks from Jamendo, Freesound, and Wikimedia archives.

### Picking Great Music
- Prefer recordings with **clear rhythmic transients** (staccato strings, piano, percussion, plucked acoustic, drums, synth arpeggios) so the `2.67ms` STFT flux detector locks cleanly.
- Prefer **dynamic contrast** — tracks that build, drop to near-silence, and hit a loud climax give an effortless 3-act narrative structure.
- Review `work/CREDITS.md` before commercial distribution to confirm attribution or rights requirements for chosen assets.
