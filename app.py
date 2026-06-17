"""FrameForge AI — web app.

Describe a video, GLM-5.2 (via Nebius Token Factory) writes a HyperFrames HTML
composition, preview it live in the browser, then render it to MP4.
"""

from __future__ import annotations

from flask import (
    Flask,
    abort,
    jsonify,
    render_template,
    request,
    send_file,
)

from frameforge import config, generator, renderer, research

app = Flask(__name__)


@app.route("/")
def index():
    return render_template(
        "index.html",
        model=config.MODEL,
        base_url=config.BASE_URL,
        ffmpeg=renderer.ffmpeg_available(),
        tavily=config.tavily_available(),
    )


@app.post("/api/generate")
def api_generate():
    data = request.get_json(force=True)
    brief = (data.get("brief") or "").strip()
    if not brief:
        return jsonify({"error": "Please describe the video you want."}), 400

    duration = int(data.get("duration") or 10)
    aspect = data.get("aspect") or "landscape"
    thinking = bool(data.get("thinking", True))
    use_research = bool(data.get("research", False))

    research_context = ""
    sources = []
    if use_research:
        if not config.tavily_available():
            return jsonify({"error": "Web search requested but TAVILY_API_KEY is not set."}), 400
        try:
            rr = research.search(data.get("research_query") or brief)
            research_context = rr.as_context()
            sources = [{"title": s["title"], "url": s["url"]} for s in rr.sources]
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": f"Web search failed: {exc}"}), 502

    try:
        result = generator.generate_composition(
            brief,
            duration=duration,
            aspect=aspect,
            thinking=thinking,
            research_context=research_context,
        )
    except Exception as exc:  # noqa: BLE001 - surface any API error to the UI
        return jsonify({"error": f"Generation failed: {exc}"}), 502

    if "<html" not in result.html.lower():
        return jsonify({"error": "Model did not return valid HTML.", "raw": result.raw}), 502

    project = renderer.create_project(
        result.html,
        brief,
        meta={"model": result.model, "duration": duration, "aspect": aspect, "usage": result.usage},
    )

    return jsonify(
        {
            "slug": project.slug,
            "html": result.html,
            "model": result.model,
            "usage": result.usage,
            "sources": sources,
        }
    )


@app.post("/api/research")
def api_research():
    """Preview the Tavily grounding for a query without generating a video."""
    data = request.get_json(force=True)
    query = (data.get("query") or "").strip()
    if not query:
        return jsonify({"error": "Enter a description to research."}), 400
    if not config.tavily_available():
        return jsonify({"error": "TAVILY_API_KEY is not set."}), 400
    try:
        rr = research.search(query)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": f"Web search failed: {exc}"}), 502
    return jsonify(
        {
            "answer": rr.answer,
            "sources": [
                {"title": s["title"], "url": s["url"], "score": s["score"], "snippet": (s["content"] or "")[:300]}
                for s in rr.sources
            ],
        }
    )


@app.post("/api/save")
def api_save():
    """Persist hand-edited HTML back to a project (used by the editor)."""
    data = request.get_json(force=True)
    slug = data.get("slug")
    html = data.get("html") or ""
    project = renderer.get_project(slug) if slug else None
    if not project:
        return jsonify({"error": "Unknown project."}), 404
    renderer.write_html(project, html)
    return jsonify({"ok": True})


@app.get("/preview/<slug>")
def preview(slug: str):
    """Serve the composition HTML so it can be loaded in a preview iframe."""
    project = renderer.get_project(slug)
    if not project:
        abort(404)
    return project.index_html.read_text(encoding="utf-8")


@app.post("/api/render")
def api_render():
    data = request.get_json(force=True)
    slug = data.get("slug")
    project = renderer.get_project(slug) if slug else None
    if not project:
        return jsonify({"error": "Unknown project."}), 404

    if not renderer.ffmpeg_available():
        return jsonify({"error": "ffmpeg is not installed. Install it to render MP4s."}), 400

    quality = data.get("quality") or "standard"
    fps = int(data.get("fps") or 30)

    result = renderer.render(project, quality=quality, fps=fps)
    if not result.ok:
        return jsonify({"error": "Render failed.", "log": result.log}), 500

    return jsonify(
        {
            "ok": True,
            "video_url": f"/video/{slug}",
            "seconds": round(result.seconds, 1),
            "log": result.log[-4000:],
        }
    )


@app.get("/video/<slug>")
def video(slug: str):
    project = renderer.get_project(slug)
    if not project:
        abort(404)
    mp4 = project.latest_render()
    if not mp4:
        abort(404)
    return send_file(mp4, mimetype="video/mp4")


@app.get("/api/health")
def health():
    return jsonify({"model": config.MODEL, "ffmpeg": renderer.ffmpeg_available()})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5005, debug=True)
