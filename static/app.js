const $ = (sel) => document.querySelector(sel);

const state = {
  slug: null,
  html: "",
  aspect: "landscape",
};

const els = {
  brief: $("#brief"),
  duration: $("#duration"),
  aspect: $("#aspect"),
  fast: $("#fast"),
  research: $("#research"),
  previewResearch: $("#previewResearch"),
  sources: $("#sources"),
  generate: $("#generate"),
  render: $("#render"),
  renderControls: $("#renderControls"),
  quality: $("#quality"),
  fps: $("#fps"),
  status: $("#status"),
  usage: $("#usage"),
  code: $("#code"),
  previewFrame: $("#previewFrame"),
  previewWrap: $("#previewWrap"),
  resultVideo: $("#resultVideo"),
  videoTab: $("#videoTab"),
  saveCode: $("#saveCode"),
  copyCode: $("#copyCode"),
};

const DIMS = {
  landscape: [1920, 1080],
  portrait: [1080, 1920],
  square: [1080, 1080],
};

function setStatus(msg, kind = "idle", html = false) {
  els.status.className = `status ${kind}`;
  els.status[html ? "innerHTML" : "textContent"] = msg;
}

function showView(name) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  document.querySelectorAll(".view").forEach((v) => (v.hidden = v.dataset.view !== name));
}

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    showView(tab.dataset.tab);
    if (tab.dataset.tab === "preview") scalePreview();
  });
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    els.brief.value = chip.dataset.prompt;
    els.brief.focus();
  });
});

function scalePreview() {
  const [w, h] = DIMS[state.aspect] || DIMS.landscape;
  els.previewFrame.style.width = w + "px";
  els.previewFrame.style.height = h + "px";
  const wrap = els.previewWrap.getBoundingClientRect();
  const pad = 24;
  const scale = Math.min((wrap.width - pad) / w, (wrap.height - pad) / h, 1);
  els.previewFrame.style.transform = `scale(${scale})`;
}

window.addEventListener("resize", scalePreview);

function loadPreview() {
  els.previewFrame.src = `/preview/${state.slug}?t=${Date.now()}`;
  setTimeout(scalePreview, 60);
}

async function generate() {
  const brief = els.brief.value.trim();
  if (!brief) {
    setStatus("Please describe the video first.", "error");
    return;
  }
  state.aspect = els.aspect.value;
  els.generate.disabled = true;
  els.generate.querySelector(".btn-label").innerHTML = '<span class="spinner"></span>Generating…';
  const thinking = !els.fast.checked;
  const research = els.research && els.research.checked;
  els.sources.hidden = true;
  els.sources.innerHTML = "";
  setStatus(
    research
      ? "Searching the web with Tavily, then GLM-5.2 will compose…"
      : thinking
      ? "GLM-5.2 is reasoning about and writing your HyperFrames composition… (this can take a couple minutes)"
      : "GLM-5.2 is writing your HyperFrames composition…",
    "working"
  );
  els.usage.textContent = "";

  try {
    const res = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ brief, duration: Number(els.duration.value), aspect: state.aspect, thinking, research }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Generation failed");

    state.slug = data.slug;
    state.html = data.html;
    els.code.value = data.html;
    els.renderControls.hidden = false;
    els.videoTab.hidden = true;

    if (data.usage && data.usage.total_tokens) {
      els.usage.textContent = `${data.model} · ${data.usage.total_tokens} tokens (${data.usage.completion_tokens} out)`;
    } else {
      els.usage.textContent = data.model;
    }

    if (data.sources && data.sources.length) {
      els.sources.hidden = false;
      els.sources.innerHTML =
        '<div class="sources-title">Grounded on ' +
        data.sources.length +
        " web sources</div>" +
        data.sources
          .map((s) => `<a href="${s.url}" target="_blank" rel="noopener">${s.title || s.url}</a>`)
          .join("");
    }

    setStatus("Composition ready. Previewing live — switch to HTML to inspect or edit.", "success");
    showView("preview");
    loadPreview();
  } catch (err) {
    setStatus(String(err.message || err), "error");
  } finally {
    els.generate.disabled = false;
    els.generate.querySelector(".btn-label").textContent = "Generate composition";
  }
}

async function saveEdits() {
  if (!state.slug) return;
  state.html = els.code.value;
  els.saveCode.textContent = "Saving…";
  try {
    await fetch("/api/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug: state.slug, html: state.html }),
    });
    loadPreview();
    setStatus("Edits saved and preview refreshed.", "success");
  } finally {
    els.saveCode.textContent = "Save edits";
  }
}

async function render() {
  if (!state.slug) return;
  els.render.disabled = true;
  els.render.innerHTML = '<span class="spinner"></span>Rendering…';
  setStatus("Rendering with HyperFrames (headless Chrome + ffmpeg). This can take a while…", "working");
  try {
    const res = await fetch("/api/render", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug: state.slug, quality: els.quality.value, fps: Number(els.fps.value) }),
    });
    const data = await res.json();
    if (!res.ok) {
      const detail = data.log ? `\n\n${data.log.slice(-1500)}` : "";
      throw new Error((data.error || "Render failed") + detail);
    }
    els.videoTab.hidden = false;
    els.resultVideo.src = `${data.video_url}?t=${Date.now()}`;
    showView("video");
    setStatus(`Rendered in ${data.seconds}s. Use the video controls to play or right-click to save.`, "success");
  } catch (err) {
    setStatus(String(err.message || err), "error");
  } finally {
    els.render.disabled = false;
    els.render.textContent = "Render to MP4";
  }
}

async function previewResearch() {
  const query = els.brief.value.trim();
  if (!query) {
    setStatus("Enter a description first, then preview the research.", "error");
    return;
  }
  els.previewResearch.textContent = "Searching…";
  els.previewResearch.disabled = true;
  els.sources.hidden = true;
  try {
    const res = await fetch("/api/research", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Search failed");

    els.sources.hidden = false;
    const summary = data.answer
      ? `<div class="sources-summary"><b>Tavily summary (background):</b> ${data.answer}</div>`
      : "";
    const list = (data.sources || [])
      .map(
        (s) =>
          `<a href="${s.url}" target="_blank" rel="noopener" title="${(s.snippet || "").replace(/"/g, "'")}">` +
          `<span class="score">${s.score != null ? s.score.toFixed(2) : "–"}</span> ${s.title || s.url}</a>`
      )
      .join("");
    els.sources.innerHTML =
      `<div class="sources-title">Grounding preview · ${(data.sources || []).length} sources</div>` +
      summary +
      list;
    setStatus("Research preview loaded. Sources are sorted by relevance — hover for snippets.", "success");
  } catch (err) {
    setStatus(String(err.message || err), "error");
  } finally {
    els.previewResearch.textContent = "Preview";
    els.previewResearch.disabled = false;
  }
}

if (els.previewResearch) {
  els.previewResearch.addEventListener("click", () => {
    els.research.checked = true;
    previewResearch();
  });
}

els.generate.addEventListener("click", generate);
els.render.addEventListener("click", render);
els.saveCode.addEventListener("click", saveEdits);
els.copyCode.addEventListener("click", async () => {
  await navigator.clipboard.writeText(els.code.value);
  els.copyCode.textContent = "Copied!";
  setTimeout(() => (els.copyCode.textContent = "Copy"), 1200);
});

els.brief.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === "Enter") generate();
});
