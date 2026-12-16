# Real Media & Music Sources (Zero AI Policy)

Pulse Director strictly avoids AI-generated imagery and synthetic MIDI/TTS audio. Every visual asset and music track comes from either the **creator's own authentic assets** or **verified open-access / CC0 / Public Domain archives**.

---

## Visual Media Sources Supported by `scripts/fetch_media.py`

| Source Key | Archive | Best For | License |
|---|---|---|---|
| `cma` | Cleveland Museum of Art Open Access API | Classical engravings, etchings, historical prints, maps, paintings | `CC0 1.0` (Public Domain) |
| `loc` | Library of Congress Prints & Photographs API | Historic documentary photography, architectural plates, vintage posters, newspapers | Public Domain / No Known Restrictions |
| `wikimedia` | Wikimedia Commons API | Documentary photography, historical news, modern architecture, portraits, science, geography | `CC0` / `PD` / `CC-BY` / `CC-BY-SA` (NC/ND rejected by default) |
| `nasa` | NASA Image and Video Library API | Space, orbital Earth photography, rockets, engineering schematics, retro mission control | Public Domain (NASA) |
| `openverse` | Openverse Open-Licensed Media API | Contemporary photography, street scenes, everyday objects, textures, design | `CC0` / `PDM` / `CC-BY` |
| `aic` | Art Institute of Chicago API *(optional)* | Fine art & woodblocks *(Note: IIIF CDN may return HTTP 403 to non-browser clients; prefer `cma` + `loc` first)* | `CC0` / Public Domain |

### Choosing Sources by Visual World
- **Archival / Historical / Mythic**: `cma,loc,wikimedia`
- **Modern Tech / Science / Aerospace**: `nasa,wikimedia,openverse`
- **Documentary / Editorial / Street / Journalism**: `loc,wikimedia,openverse`
- **Design / Architecture / Minimalist**: `loc,cma,wikimedia,openverse`

---

## Music Sources Supported by `scripts/fetch_music.py`

- **Creator-Provided Track (Highest Flexibility)**: Any `.wav`, `.mp3`, `.flac`, `.ogg`, or `.m4a` file the creator owns or holds rights to use.
- **Wikimedia Commons Audio (`CC0` / Public Domain / `CC-BY`)**: Live orchestral recordings (e.g., Musopen / Modena Chamber Orchestra / Fulda Symphonic Orchestra), acoustic solo instruments, historical jazz, percussion, and public-domain compositions.

### Picking Great Music for Beat-Locked Films
- Look for recordings with **clear rhythmic transients** (strings staccato, piano, percussion, plucked acoustic, crisp drums, electronic arpeggios) so the STFT spectral-flux detector locks cleanly onto audible pulses.
- Look for **dynamic contrast** — a track that builds, drops to near-silence or a sparse solo, and then explodes into full instrumentation gives you an effortless 3-act narrative structure.
- Always check `work/CREDITS.md` before publishing: `CC0` / `Public Domain` requires no legal credit (though crediting performers is good etiquette), whereas `CC-BY` / `CC-BY-SA` requires attribution in the video description or end slate.
