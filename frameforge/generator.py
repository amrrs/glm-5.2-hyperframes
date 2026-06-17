"""Generate HyperFrames HTML compositions with Nebius Token Factory GLM-5.2."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from openai import OpenAI

from . import config

SYSTEM_PROMPT = r"""You are a senior motion designer who writes HyperFrames compositions.

HyperFrames turns a single HTML file into a deterministic MP4. The renderer loads
the HTML in headless Chrome, then SEEKS a GSAP timeline frame-by-frame. It never
plays in real time, so every animation MUST be expressed on a single PAUSED GSAP
timeline keyed by absolute time positions in seconds.

OUTPUT CONTRACT (critical — follow exactly):
- Output ONE complete, self-contained HTML document and NOTHING else.
- No markdown, no code fences, no commentary before or after the HTML.
- Start with <!doctype html> and end with </html>.

REQUIRED STRUCTURE:
1. Load GSAP in <head>:
   <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
2. <body> and <html> must be sized to the canvas and hide overflow:
   html, body { margin:0; padding:0; width:1920px; height:1080px; overflow:hidden; }
3. A single root stage element:
   <div id="stage"
        data-composition-id="main"
        data-width="1920" data-height="1080"
        data-start="0" data-duration="<TOTAL_SECONDS>">
   ...all visual layers go inside...
   </div>
4. A single <script> at the END of the stage that builds ONE paused timeline and
   registers it on window.__timelines under the SAME id as data-composition-id:
     const tl = gsap.timeline({ paused: true });
     // tl.from(...) / tl.to(...) / tl.fromTo(...) with explicit position params
     window.__timelines = window.__timelines || {};
     window.__timelines["main"] = tl;

ANIMATION RULES:
- Every tween MUST have an explicit position argument (the 3rd arg), e.g.
  tl.from("#title", { opacity: 0, y: 60, duration: 0.8, ease: "power3.out" }, 0.4);
  This makes the timeline seekable and frame-accurate.
- Set initial states for frame 0 with CSS (e.g. opacity:0) OR with gsap.set(...).
- Prefer transform/opacity for smooth, GPU-friendly motion.
- Use eases like power2.out, power3.out, back.out(1.7), expo.out, sine.inOut.
- The LAST tween's (position + duration) must be <= data-duration.
- Do NOT use setTimeout, requestAnimationFrame, CSS @keyframes for primary motion,
  video/audio files, or any external assets that need downloading.

CRITICAL — AVOID THESE RENDER-BREAKING MISTAKES:
- NEVER load web fonts (no Google Fonts <link>, no @import, no remote @font-face).
  External font requests FAIL in the sandboxed renderer. Use ONLY these font
  families (others are not auto-resolved and trigger lint errors):
  system-ui, sans-serif, serif, monospace, Arial, Helvetica, Georgia,
  "Times New Roman", "Courier New", Verdana, "Trebuchet MS", Impact.
  Do NOT use -apple-system, "Segoe UI", Roboto, Inter, Outfit, etc.
  A good stack is: font-family: system-ui, Arial, sans-serif;
  Heavy weights (700-900) and letter-spacing make system fonts look premium.
- NEVER use Math.random(), Date.now(), or any non-deterministic value in scripts —
  renders must be identical every frame. For scattered particles/stars, hardcode
  their positions (inline style or a literal array of {x,y}) or use a seeded PRNG
  like mulberry32 with a fixed seed.
- NEVER put a CSS `transform` (e.g. translateX(-50%), scale, rotate) on an element
  that GSAP also animates — GSAP overwrites the whole transform and centering breaks.
  To center, use one of:
    * fl/grid container centering, or left/top + margins, OR
    * GSAP transform props instead: gsap.set("#el",{xPercent:-50,yPercent:-50}) and
      animate with tl.fromTo("#el",{xPercent:-50},{xPercent:-50, y:..., ...}, pos).
  If an element is centered with transform in CSS, do NOT also tween it with GSAP.

DESIGN RULES:
- 1920x1080 unless the user clearly asks for portrait (1080x1920) or square (1080x1080).
  Keep html/body/stage data-width/data-height all consistent with that choice.
- Make it look premium: strong typography, good spacing, layered depth, gradients,
  subtle shadows, tasteful color palettes. Fill the whole frame.
- Use absolute positioning for layers; center key elements.
- Keep text large and legible (titles 80-160px), heavy font weights for impact.

Return only the HTML document."""

USER_TEMPLATE = """Create a HyperFrames composition for this video:

{brief}

Target duration: about {duration} seconds.
Aspect ratio: {aspect}.
{research}
Remember: respond with ONLY the complete HTML document, no code fences."""

RESEARCH_BLOCK = """
GROUNDING — use the web research below to make the on-screen copy accurate and current:
- Pull real product names, taglines, capabilities, and figures ONLY from the
  "Source excerpts". The "Approximate summary" is background context — never quote
  specific numbers, prices, discounts, dates, or offers from it.
- Use ONLY facts that clearly concern this video's subject. IGNORE any excerpt that
  is off-topic, about a different product, or unrelated (e.g. market/finance noise).
- Do NOT invent prices, percentages, discounts, dates, or promotional offers. If a
  concrete figure is not present in a relevant source or the brief, omit it.
- Prefer short, punchy, verifiable phrases (names, taglines, capabilities) over claims.

{context}
"""

ASPECT_DIMS = {
    "landscape": (1920, 1080),
    "portrait": (1080, 1920),
    "square": (1080, 1080),
}


@dataclass
class GenerationResult:
    html: str
    model: str
    prompt: str
    raw: str = ""
    usage: dict = field(default_factory=dict)


def _client() -> OpenAI:
    return OpenAI(api_key=config.get_api_key(), base_url=config.BASE_URL)


def _extract_html(text: str) -> str:
    """Pull a clean HTML document out of the model response."""
    text = text.strip()

    # Strip a fenced block if the model wrapped the output despite instructions.
    fence = re.search(r"```(?:html)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()

    # Trim anything before the doctype/<html> and after </html>.
    lower = text.lower()
    start = lower.find("<!doctype")
    if start == -1:
        start = lower.find("<html")
    if start > 0:
        text = text[start:]

    end = text.lower().rfind("</html>")
    if end != -1:
        text = text[: end + len("</html>")]

    return text.strip()


def generate_composition(
    brief: str,
    duration: int = 10,
    aspect: str = "landscape",
    temperature: float = 0.7,
    max_tokens: int = 32000,
    thinking: bool = True,
    research_context: str = "",
) -> GenerationResult:
    """Ask GLM-5.2 to write a HyperFrames HTML composition for ``brief``.

    GLM-5.2 is a hybrid reasoning model. With ``thinking=True`` it plans the
    composition before writing (higher quality, slower). ``thinking=False``
    skips reasoning for a much faster response. ``research_context`` is optional
    web-research text (e.g. from Tavily) used to ground the copy in real facts.
    """
    if aspect not in ASPECT_DIMS:
        aspect = "landscape"

    research = RESEARCH_BLOCK.format(context=research_context.strip()) if research_context.strip() else ""
    user_msg = USER_TEMPLATE.format(
        brief=brief.strip(), duration=duration, aspect=aspect, research=research
    )

    extra_body = {}
    if not thinking:
        extra_body["chat_template_kwargs"] = {"enable_thinking": False}

    client = _client()
    completion = client.chat.completions.create(
        model=config.MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
        extra_body=extra_body or None,
    )

    choice = completion.choices[0]
    raw = choice.message.content or ""
    if not raw.strip():
        reason = choice.finish_reason
        hint = (
            " The token budget was consumed by reasoning before any HTML was produced; "
            "try Fast mode or a higher token limit." if reason == "length" else ""
        )
        raise RuntimeError(f"Model returned no content (finish_reason={reason}).{hint}")
    html = _extract_html(raw)

    usage = {}
    if completion.usage:
        usage = {
            "prompt_tokens": completion.usage.prompt_tokens,
            "completion_tokens": completion.usage.completion_tokens,
            "total_tokens": completion.usage.total_tokens,
        }

    return GenerationResult(
        html=html,
        model=config.MODEL,
        prompt=brief,
        raw=raw,
        usage=usage,
    )
