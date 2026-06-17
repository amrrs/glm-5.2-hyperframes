"""Manage generated composition projects and drive the HyperFrames CLI."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import config

HYPERFRAMES_JSON = {
    "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
    "registry": "https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry",
    "paths": {
        "blocks": "compositions",
        "components": "compositions/components",
        "assets": "assets",
    },
}


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug[:40] or "video").rstrip("-")


@dataclass
class Project:
    slug: str
    path: Path

    @property
    def index_html(self) -> Path:
        return self.path / "index.html"

    @property
    def meta_path(self) -> Path:
        return self.path / "frameforge.json"

    @property
    def renders_dir(self) -> Path:
        return self.path / "renders"

    def latest_render(self) -> Path | None:
        if not self.renders_dir.exists():
            return None
        mp4s = sorted(self.renders_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
        return mp4s[-1] if mp4s else None

    def load_meta(self) -> dict:
        if self.meta_path.exists():
            return json.loads(self.meta_path.read_text())
        return {}


def create_project(html: str, brief: str, meta: dict | None = None) -> Project:
    """Write the generated HTML into a fresh HyperFrames project directory."""
    slug = _slugify(brief)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = f"{stamp}-{slug}"
    path = config.PROJECTS_DIR / folder
    path.mkdir(parents=True, exist_ok=True)

    (path / "index.html").write_text(html, encoding="utf-8")
    (path / "hyperframes.json").write_text(json.dumps(HYPERFRAMES_JSON, indent=2))

    record = {"brief": brief, "created_at": stamp, **(meta or {})}
    (path / "frameforge.json").write_text(json.dumps(record, indent=2))

    return Project(slug=folder, path=path)


def get_project(slug: str) -> Project | None:
    path = config.PROJECTS_DIR / slug
    if path.is_dir() and (path / "index.html").exists():
        return Project(slug=slug, path=path)
    return None


def list_projects() -> list[Project]:
    projects = []
    for child in sorted(config.PROJECTS_DIR.iterdir(), reverse=True):
        if child.is_dir() and (child / "index.html").exists():
            projects.append(Project(slug=child.name, path=child))
    return projects


def _hyperframes_cmd() -> list[str]:
    """Resolve the hyperframes CLI invocation (prefer a local install)."""
    local = shutil.which("hyperframes")
    if local:
        return [local]
    return ["npx", "--yes", "hyperframes@latest"]


def write_html(project: Project, html: str) -> None:
    project.index_html.write_text(html, encoding="utf-8")


def lint(project: Project) -> tuple[bool, str]:
    cmd = _hyperframes_cmd() + ["lint", str(project.path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    output = (proc.stdout + "\n" + proc.stderr).strip()
    return proc.returncode == 0, output


@dataclass
class RenderResult:
    ok: bool
    output_path: Path | None
    log: str
    seconds: float


def render(
    project: Project,
    quality: str = "standard",
    fps: int = 30,
    fmt: str = "mp4",
    timeout: int = 1200,
) -> RenderResult:
    """Render the project's index.html to a video via the HyperFrames CLI."""
    project.renders_dir.mkdir(exist_ok=True)
    out_name = f"render-{datetime.now().strftime('%H%M%S')}.{fmt}"
    out_path = project.renders_dir / out_name

    cmd = _hyperframes_cmd() + [
        "render",
        str(project.path),
        "-o",
        str(out_path),
        "-q",
        quality,
        "-f",
        str(fps),
        "--format",
        fmt,
    ]

    start = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        return RenderResult(False, None, f"Render timed out after {timeout}s\n{exc}", time.time() - start)

    elapsed = time.time() - start
    log = (proc.stdout + "\n" + proc.stderr).strip()
    ok = proc.returncode == 0 and out_path.exists()
    return RenderResult(ok=ok, output_path=out_path if ok else None, log=log, seconds=elapsed)


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None
