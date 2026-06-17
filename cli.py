#!/usr/bin/env python3
"""FrameForge AI — command line interface.

Generate a HyperFrames composition from a prompt with GLM-5.2, then optionally
render it to MP4.

Examples:
    python cli.py "A 10s neon intro for a synthwave album called NIGHTDRIVE"
    python cli.py "Quarterly revenue bar chart race" --duration 12 --render
    python cli.py "Portrait promo for a coffee shop" --aspect portrait --render -q high
"""

from __future__ import annotations

import argparse
import sys

from frameforge import config, generator, renderer, research


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate HyperFrames videos with GLM-5.2.")
    parser.add_argument("brief", help="Natural-language description of the video.")
    parser.add_argument("-d", "--duration", type=int, default=10, help="Target duration in seconds.")
    parser.add_argument(
        "-a",
        "--aspect",
        choices=["landscape", "portrait", "square"],
        default="landscape",
        help="Aspect ratio.",
    )
    parser.add_argument("--render", action="store_true", help="Render to MP4 after generating.")
    parser.add_argument("-q", "--quality", default="standard", choices=["draft", "standard", "high"])
    parser.add_argument("-f", "--fps", type=int, default=30)
    parser.add_argument("--lint", action="store_true", help="Run hyperframes lint after generating.")
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Skip GLM-5.2 reasoning for a much faster (lower-effort) generation.",
    )
    parser.add_argument(
        "--research",
        nargs="?",
        const="",
        default=None,
        metavar="QUERY",
        help="Ground the copy with a Tavily web search (defaults to the brief; "
        "pass a custom query to override).",
    )
    parser.add_argument(
        "--research-only",
        action="store_true",
        help="Just run the Tavily search and print the grounding context, then exit "
        "(useful for verifying grounding quality).",
    )
    args = parser.parse_args()

    research_context = ""
    if args.research is not None or args.research_only:
        query = (args.research or "") or args.brief
        print(f"→ Researching with Tavily: {query!r}")
        rr = research.search(query)
        research_context = rr.as_context()
        if rr.answer:
            print(f"\n  Tavily summary (background): {rr.answer}\n")
        if rr.sources:
            print(f"  {len(rr.sources)} sources (sorted by relevance):")
            for s in rr.sources:
                score = f"{s['score']:.2f}" if s.get("score") is not None else "  - "
                print(f"   [{score}] {s['title']} — {s['url']}")
        print()
        if args.research_only:
            print("=== Grounding context that would be sent to GLM-5.2 ===\n")
            print(research_context)
            return 0

    mode = "fast" if args.fast else "thinking"
    print(f"→ Asking {config.MODEL} ({mode}) to compose: {args.brief!r}")
    result = generator.generate_composition(
        args.brief,
        duration=args.duration,
        aspect=args.aspect,
        thinking=not args.fast,
        research_context=research_context,
    )

    if "<html" not in result.html.lower():
        print("✗ Model did not return valid HTML. Raw output:\n", result.raw[:1000], file=sys.stderr)
        return 1

    project = renderer.create_project(
        result.html,
        args.brief,
        meta={"model": result.model, "duration": args.duration, "aspect": args.aspect},
    )
    print(f"✓ Composition written to {project.index_html}")
    if result.usage:
        print(f"  tokens: {result.usage.get('total_tokens')} ({result.usage.get('completion_tokens')} out)")

    if args.lint:
        ok, output = renderer.lint(project)
        print("\n— lint —")
        print(output)
        print("lint:", "passed" if ok else "issues found")

    if args.render:
        if not renderer.ffmpeg_available():
            print("✗ ffmpeg not found. Install it (brew install ffmpeg) to render.", file=sys.stderr)
            return 1
        print("\n→ Rendering with HyperFrames… (first run downloads Chrome)")
        rr = renderer.render(project, quality=args.quality, fps=args.fps)
        if rr.ok:
            print(f"✓ Rendered in {rr.seconds:.1f}s → {rr.output_path}")
        else:
            print("✗ Render failed:\n", rr.log[-2000:], file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
