# FrameForge AI

**Describe a video in plain English → [GLM-5.2](https://tokenfactory.nebius.com/models?model-id=zai-org/GLM-5.2) on Nebius Token Factory writes a [HyperFrames](https://github.com/heygen-com/hyperframes) HTML composition → preview it live → render it to MP4.**

FrameForge is a thin, focused tool that wires two pieces together:

| Piece | Role |
| --- | --- |
| **Nebius Token Factory — `zai-org/GLM-5.2`** | The reasoning model that turns a prompt into a valid, seekable HyperFrames HTML composition. |
| **HyperFrames CLI** | Renders that HTML to a deterministic MP4 with headless Chrome + FFmpeg. |
| **Tavily** (optional) | Web search that grounds the on-screen copy in real, current facts (product names, taglines, numbers). |

Because a HyperFrames composition is just an HTML file that plays as-is in a browser, the **preview is instant** (an `<iframe>`), and rendering is a one-shot CLI call.

---

## How it works

```
prompt ──▶ [Tavily web search] ──▶ GLM-5.2 (Nebius Token Factory)
              (optional, grounds copy)  │  system prompt teaches HyperFrames format
                                         ▼
                              index.html  (paused GSAP timeline, data-* timing attrs)
                                         │
                                  ┌──────┴───────┐
                                  ▼              ▼
                            live preview    hyperframes render ──▶ MP4
                            (browser iframe)  (headless Chrome + ffmpeg)
```

---

## Requirements

- **Python 3.9+**
- **Node.js 22+** (the HyperFrames CLI runs via `npx`)
- **FFmpeg** (`brew install ffmpeg`) — only needed for rendering, not for preview
- A **Nebius Token Factory API key** ([get one here](https://tokenfactory.nebius.com/))

## Quick start

```bash
# 1. install
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. add your keys
cp .env.example .env        # then edit .env and paste your key(s)

# 3. run the web app
python app.py               # open http://127.0.0.1:5005
```

Only **secrets** go in `.env` (it's gitignored):

```env
NEBIUS_TOKEN_FACTORY_API_KEY=your_key_here   # required
TAVILY_API_KEY=your_tavily_key_here          # optional, enables web-search grounding
```

The model name and API base URL are **not** in `.env` — they live in
`frameforge/config.py` (`DEFAULT_MODEL` / `DEFAULT_BASE_URL`). Edit them there, or
optionally override with `NEBIUS_MODEL` / `NEBIUS_BASE_URL` env vars.

## Run the web app

```bash
python app.py
# open http://127.0.0.1:5005
```

1. Describe your video, pick a duration + aspect ratio.
2. Optionally enable **Ground with web search** to pull real facts via Tavily first.
3. Hit **Generate** — GLM-5.2 writes the composition (it reasons first; toggle **Fast mode** to skip reasoning for a quicker, lower-effort draft).
4. **Preview** it live, inspect/edit the **HTML**, then **Render to MP4**.

## Use the CLI

```bash
# generate only
.venv/bin/python cli.py "A 10s neon intro for a synthwave album called NIGHTDRIVE"

# generate + lint + render to MP4
.venv/bin/python cli.py "Quarterly revenue bar chart race" --duration 12 --lint --render

# fast (no reasoning), portrait, high quality
.venv/bin/python cli.py "Promo for a coffee shop" --aspect portrait --fast --render -q high

# ground the copy in live web search (Tavily) before composing
.venv/bin/python cli.py "GLM 5.2 launch promo on Nebius Token Factory" --research --render

# use a custom research query different from the brief
.venv/bin/python cli.py "Launch promo" --research "Nebius Token Factory GLM 5.2 features pricing"

# verify grounding quality only — print the exact context sent to GLM-5.2, then exit
.venv/bin/python cli.py "GLM 5.2 launch promo on Nebius Token Factory" --research-only
```

In the web app, click **Preview** next to "Ground with web search" to see the
ranked sources (with relevance scores + snippets) before generating.

CLI flags: `--duration`, `--aspect {landscape,portrait,square}`, `--fast`, `--research [QUERY]`, `--lint`, `--render`, `-q {draft,standard,high}`, `-f <fps>`.

Generated projects (HTML + renders) are written to `projects/<timestamp>-<slug>/`.

---

## Why a thinking model matters here

GLM-5.2 is a hybrid reasoning model. HyperFrames compositions must use a **single
paused GSAP timeline** keyed by absolute time positions so each frame can be
seeked deterministically. Letting the model reason first produces far more
coherent, correctly-timed timelines. The trade-off is latency, so the budget is
raised to fit both the reasoning and the full HTML, and **Fast mode** is provided
for quick iteration.

## Project layout

```
app.py                 Flask web app (generate / preview / render)
cli.py                 Command-line interface
frameforge/
  config.py            Model + base URL (in code) and secret loading from .env
  generator.py         GLM-5.2 client + HyperFrames system prompt
  research.py          Tavily web search + context formatting
  renderer.py          Project management + HyperFrames CLI wrapper
templates/index.html   Web UI
static/                style.css, app.js
.env.example           Template for your keys (copy to .env)
projects/              Generated compositions + rendered MP4s (gitignored)
```

### What gets committed

Only source code, `.env.example`, and config are committed. The following are
gitignored so you can safely push to GitHub: `.env` (your real keys),
`projects/` (generated HTML + MP4s), `.venv/`, `node_modules/`, and caches.

## Notes & limitations

- The generator avoids external assets (web fonts, video/audio files) because
  remote requests fail in the sandboxed renderer; it uses system font stacks and
  CSS/GSAP-only visuals. Run `--lint` (or the CLI `hyperframes lint`) to catch
  composition issues.
- First render downloads a Chrome build via the HyperFrames CLI and can take a
  minute; subsequent renders are fast.
- This is a demo: keys live in `.env` (gitignored) and the Flask server is for
  local use only — don't deploy it as-is.
