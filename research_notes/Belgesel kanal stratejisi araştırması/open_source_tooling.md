# Open-source tooling for an automated motion-graphics + archive-photo documentary pipeline (research as of Dec 2026)

Note: the GitHub pages fetched via WebFetch did not show commit dates; "last activity" below comes from third-party snapshots where available, otherwise marked as gap. Verify with `gh api repos/<owner>/<repo>` before committing to anything.

## 1. Motion graphics engines (Remotion, Motion Canvas, Manim, Revideo, others)

### Takeaway
Remotion is free for individuals and for-profit companies of up to 3 employees (commercial use allowed), so the existing Remotion project can stay; the license text says it "will change slightly in Remotion 5.0", so re-check on upgrade. Motion Canvas and Revideo are MIT alternatives but with smaller ecosystems; Manim was not verified in this research.

### Cited Findings
- Remotion Free License covers individuals, for-profits with up to 3 employees, non-profits, and evaluation; Free License holders may use it commercially to create videos; you may not sell/relicense a derivative of Remotion itself; Company License is needed beyond that; license "will change slightly in Remotion 5.0" — [Remotion LICENSE.md](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md)
- Remotion renders React code in headless Chromium frame by frame; any CSS/SVG/web font works; headless Chrome is memory-intensive — [PkgPulse comparison](https://www.pkgpulse.com/guides/remotion-vs-motion-canvas-vs-revideo-programmatic-video-2026)
- Motion Canvas: MIT, generator-function animation, browser editor, server rendering is browser-only, smaller ecosystem; Revideo: MIT, Motion Canvas fork with Node `renderVideo()` API and variable-based templates for batch generation, smallest community — [PkgPulse](https://www.pkgpulse.com/guides/remotion-vs-motion-canvas-vs-revideo-programmatic-video-2026)
- Revideo ~4,066 stars, last push Jul 15 2026; Motion Canvas ~19,187 stars, last push Jul 2 2026 (single third-party table, secondhand) — [search snapshot of 2026 comparison](https://capitalandcompute.net/md/claude-motion-graphics-tools.md); a libhunt commenter asked whether Motion Canvas is abandoned (undated, anecdotal) — [libhunt](https://www.libhunt.com/r/motion-canvas); older ecosyste.ms data shows Motion Canvas last push Feb 2025 (stale) — [ecosyste.ms](https://awesome.ecosyste.ms/projects/github.com%2Fmotion-canvas%2Fmotion-canvas)
- Remotion star count reported as 21K+ — [PkgPulse](https://www.pkgpulse.com/guides/remotion-vs-motion-canvas-vs-revideo-programmatic-video-2026)

### Inferences
- With an existing Remotion project, a solo channel is within the free tier; switching engines has no license upside. JSON-driven templates map naturally to Remotion compositions with `inputProps`/`calculateMetadata` (my reasoning, not cited).
- Revideo's "variables" model is the closest alternative if Remotion's Chromium memory use becomes a problem on 16 GB RAM, but it also needs a headless browser.

### Gaps
- Manim / ManimCE: not researched (no search). Python-native, math-oriented; likely poor fit for newspaper reveals/photo Ken Burns. Unverified.
- Exact last-commit dates for Remotion, Motion Canvas, Revideo from GitHub itself were not retrieved.
- Other engines (e.g. editly, MoviePy, FFmpeg-only) not evaluated.

## 2. Maps, charts, timelines inside Remotion

### Takeaway
Remotion has official docs for map animation (MapLibre/Mapbox + Turf.js), but MapLibre needs tile sources and a browser GL context; the no-account route is SVG maps via d3-geo/topojson (react-simple-maps style). No ready Remotion template combining these was found.

### Cited Findings
- Remotion docs cover map animations with MapLibre GL JS and Turf.js (older docs: Mapbox GL JS); Remotion skills repo also covers MapTiler and CesiumJS — [Remotion maps docs](https://www.remotion.dev/docs/maps), [skills.sh remotion-maps](https://www.skills.sh/remotion-dev/skills/remotion-maps)
- react-simple-maps is MIT, built on d3-geo and topojson-client, SVG-based; canonical repo zcreativelabs/react-simple-maps (several forks exist) — [npm react-simple-maps](https://npmjs.com/package/react-simple-maps)
- Remotion's "Watercolor Map" store element is listed as no longer available for purchase — [Remotion store](https://www.remotion.dev/store/watercolor-map)
- No result showed react-simple-maps used inside Remotion — same search ([search results above](https://www.remotion.dev/docs/maps))

### Inferences
- Plan: compute SVG paths with d3-geo `geoPath` + world-atlas/Natural Earth TopoJSON in a Remotion component, animate with `useCurrentFrame()` (zoom via projection scale/translate, route lines via stroke-dashoffset or `@remotion/paths` `evolvePath`). Zero tiles, zero API keys, deterministic rendering. Not verified by a working example.
- react-simple-maps maintenance status is unverified (the canonical repo has been quiet in my prior knowledge); using d3-geo directly avoids the dependency.

### Gaps
- Animated chart libraries (d3, visx, Recharts, Chart.js inside Remotion) and timeline components: not searched. Remotion docs have a charts/d3 guidance but I did not fetch it.
- react-simple-maps last-commit date not retrieved.

## 3. Local TTS for long-form English narration (6 GB VRAM)

### Takeaway
Kokoro-82M (Apache-2.0, tiny, fast) is the safest default for a monetized channel. Chatterbox (MIT) is good but the README says it is retired and unmaintained as of Aug 2026. Qwen3-TTS (Apache-2.0) is promising but 6 GB VRAM fit and Windows support are unconfirmed. XTTS-v2 and F5-TTS weights are non-commercial: disqualified.

### Cited Findings
- Kokoro: Apache-2.0, ~10.7k stars, 82M params, needs espeak-ng, preset voices only (no cloning), runs faster than realtime on CPU per secondary sources — [hexgrad/kokoro](https://github.com/hexgrad/kokoro), [roundup](https://andrew.ooo/answers/best-open-source-text-to-speech-models-2026/)
- Chatterbox: MIT, ~28.6k stars; variants Turbo (350M, English, paralinguistic tags), Nano (110M, English, CPU ~3x realtime on 8 cores), Multilingual V3 (500M, 23+ languages); README: "As of August 2026, Chatterbox is retired research and is no longer maintained"; all output carries Resemble's Perth watermark (imperceptible) — [resemble-ai/chatterbox](https://github.com/resemble-ai/chatterbox)
- Qwen3-TTS: Apache-2.0, ~15k stars, 0.6B and 1.7B models (release 2026.1.22), 3-second voice cloning with reference audio + transcript, VRAM not stated, setup shown with conda/Linux shell, Windows not stated — [QwenLM/Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS); one roundup lists "Yes (6GB+)" GPU need — [roundup](https://andrew.ooo/answers/best-open-source-text-to-speech-models-2026/)
- F5-TTS: code MIT but official weights CC-BY-NC-4.0 (non-commercial) per secondary sources — [roundup](https://andrew.ooo/answers/best-open-source-text-to-speech-models-2026/), [DEV article](https://dev.to/creeta/101k-stars-and-cant-do-long-form-moneyprinterturbos-limit-26jk)
- XTTS-v2 weights: Coqui Public Model License, non-commercial only, revenue-generating use excluded; Coqui reportedly shut down Jan 2024 (blog claim, unconfirmed) so no commercial license is purchasable — [HF XTTS-v1 LICENSE](https://huggingface.co/coqui/XTTS-v1/raw/main/LICENSE), [localaimaster](https://localaimaster.com/blog/xtts-coqui-commercial-license)
- Piper reportedly moved to GPL-3.0 (piper1-gpl) — [DEV article](https://dev.to/creeta/101k-stars-and-cant-do-long-form-moneyprinterturbo-limit-26jk) (single source; GPL affects distributing derived software, less so generated audio)
- Roundups recommend Kokoro for English narration/audiobooks and Chatterbox if cloning needed — [roundup](https://andrew.ooo/answers/best-open-source-text-to-speech-models-2026/)

### Inferences
- Kokoro with sentence-level chunking (a few sentences per call, concatenate with pauses) fits a 6 GB GPU with room for other work, and even CPU. This chunking design is my recommendation, not a cited result.
- Because Chatterbox is unmaintained, build the TTS stage behind an interface so Kokoro can be swapped for Qwen3-TTS later after a local quality/VRAM test.
- Narrator quality "documentary feel" is a listening test the owner must do; no objective benchmark was retrieved.

### Gaps
- StyleTTS2 not researched (license of weights/phonemizer unverified).
- Actual VRAM/RTF of Qwen3-TTS 1.7B on an RTX 3050 6 GB: not found.
- Kokoro commit dates and Python 3.13 compatibility not confirmed (repo page pins Python 3.9 in an example only).
- Long-form drift/stability data (10-minute narration) not found for any model.

## 4. Word-level timing / forced alignment

### Takeaway
Since the script is known, forcing alignment of the generated audio to the script is best done with WhisperX (BSD-2-Clause) or stable-ts `align()` (MIT, but archived). faster-whisper (MIT) is only transcription.

### Cited Findings
- WhisperX: BSD-2-Clause, ~26.6k stars; faster-whisper backend needs <8 GB VRAM for large-v2 beam 5 (reducible via smaller model/int8); wav2vec2 alignment, default models for en/fr/de/es/it; words with characters missing from the dictionary (e.g. "2014.", "£13.60") get no timing; CUDA 12.8 recommended; diarization needs gated HF model — [m-bain/whisperX](https://github.com/m-bain/whisperx)
- stable-ts: MIT, ~2.3k stars; `align()` matches a known text to audio at word level without transcribing; repo archived/read-only May 30 2026, "indefinitely paused" — [jianfch/stable-ts](https://github.com/jianfch/stable-ts)
- faster-whisper: MIT, CTranslate2; its built-in word timestamps are attention-based estimates; WhisperX forced alignment more precise — [DEV faster-whisper vs WhisperX](https://dev.to/jovan_chan_9500711396d4e6/faster-whisper-vs-whispercpp-vs-whisperx-2026-o29)

### Inferences
- Normalise script text for alignment (spell out numbers/currency) before WhisperX to avoid un-timed tokens; this follows from the cited limitation.
- Because TTS output is clean single-speaker audio, alignment is the easy case; skip diarization (avoids gated models).

### Gaps
- aeneas and Montreal Forced Aligner: not researched (MFA is conda/Kaldi-based, likely awkward on Windows — unverified).
- WhisperX last release date and Python 3.13 support not confirmed.

## 5. Existing end-to-end "AI video" pipelines

### Takeaway
They are keyword-to-stock-footage compositors aimed at Shorts; nothing orchestrates multi-minute narrative structure, which is why output reads as slop. Reuse ideas (caption styling, QA checks, orchestration manifests), not the generators.

### Cited Findings
- MoneyPrinterTurbo: MIT (code only; stock footage has its own terms), ~112k stars and 16,984 forks (Aug 20 2026 snapshot), v1.3.4 released Aug 12 2026 — [wavect review](https://wavect.io/blog/moneyprinterturbo-review-2026.md), [ossinsight](https://ossinsight.io/analyze/harry0703/MoneyPrinterTurbo)
- MoneyPrinterTurbo "generates a script, matches stock footage, adds subtitles and music, renders with FFmpeg"; "nothing orchestrates act structure or pacing across sequential minutes"; gallery built for Shorts — [DEV: 101k stars and can't do long-form](https://dev.to/creeta/101k-stars-and-cant-do-long-form-moneyprinterturbos-limit-26jk)
- ShortGPT: MIT, ~8.3k stars; engines for shorts and longer videos (ContentVideoEngine), editing markup language in JSON, EdgeTTS/ElevenLabs, Pexels/Bing footage, Gradio UI, local run needs Docker; maintenance status unclear (74 open issues) — [RayVentura/ShortGPT](https://github.com/RayVentura/ShortGPT); described as a framework to fork rather than a turnkey app, MoviePy v2 API changes need attention — [DEV article](https://dev.to/creeta/101k-stars-and-cant-do-long-form-moneyprinterturbos-limit-26jk)
- OpenMontage (MIT) offers pipeline manifests, budget caps, per-action approval and post-render QA (ffprobe validation, slideshow-risk scoring); it uses Remotion — [DEV article](https://dev.to/creeta/101k-stars-and-cant-do-long-form-moneyprinterturbos-limit-26jk) (single secondary source; repo not verified)
- PySceneDetect (shot detection), auto-editor (silence removal) listed as reusable — same DEV article

### Inferences
- "Slop" drivers (my synthesis from the above): generic stock b-roll unrelated to claims, no source-grounded script, no pacing structure, synthetic voice with no editing. A pipeline using sourced archive photos + data graphics + fact-checked script attacks exactly these.
- The post-render "slideshow-risk" QA idea from OpenMontage is worth copying conceptually.

### Gaps
- Reddit/HN discussion on YouTube monetization policy ("inauthentic content") toward automated channels was not searched; important risk for this strategy.
- Last-commit dates for ShortGPT and OpenMontage not retrieved. Auto-YouTube-Shorts makers and text-to-documentary projects not individually evaluated.

## 6. Research / fact-card pipelines

### Takeaway
GPT-Researcher (Apache-2.0, active mid-2026) is the most practical citation-producing agent; STORM is outline/article oriented; LangChain open_deep_research is MIT. All depend on an LLM/search API (cost not evaluated).

### Cited Findings
- GPT-Researcher: ~28.9k stars (one source says 25.8k), Apache-2.0, last push Jul 18 2026, web + local documents — [digitalapplied guide](https://www.digitalapplied.com/blog/open-source-deep-research-agents-2026-guide), [skillbench](https://skillbench.vercel.app/solutions/gpt-researcher), [repo](https://github.com/assafelovic/gpt-researcher)
- STORM (stanford-oval/storm): ~28k stars, pre-writing system producing outlines/Wikipedia-style articles with citations; license not verified — [skillbench](https://skillbench.vercel.app/solutions/storm-stanford), [digitalapplied guide](https://www.digitalapplied.com/blog/open-source-deep-research-agents-2026-guide)
- langchain-ai/open_deep_research: ~12.5k stars, MIT — [digitalapplied guide](https://www.digitalapplied.com/blog/open-source-deep-research-agents-2026-guide)

### Inferences
- For "fact cards" (claim, quote, URL, date, confidence), a custom thin step (LLM + search + structured JSON, source URLs mandatory) likely beats adopting a large framework; use GPT-Researcher's retrieval/citation approach as reference. Human verification of each card remains necessary regardless.

### Gaps
- Actual citation accuracy, API cost per report, and local-LLM feasibility (6 GB VRAM) not researched.
- STORM license and last activity not verified.

## 7. Shorts auto-clipping and 9:16 reframing

### Takeaway
Open tools exist (SupoClip, OpenShorts, OpenClipper, ClippedAI), but they are built around talking-head footage with speaker/face tracking; for motion-graphics content, re-rendering a 9:16 Remotion composition from the same JSON is more reliable than cropping.

### Cited Findings
- Candidates: SupoClip (FujiwaraChoki, ~1.1k stars), OpenShorts (mutonby, MIT), OpenClipper (GrepCut, Windows-focused, face/action tracking reframe), ClippedAI (built on clipsai), clippyme (fralapo), AI-Youtube-Shorts-Generator (Anil-matcha; hosted API paid) — [search results listing](https://github.com/topics/opus-clip), [SupoClip](https://github.com/FujiwaraChoki/supoclip), [OpenShorts](https://github.com/mutonby/openshorts), [OpenClipper](https://github.com/GrepCut/OpenClipper)

### Inferences
- Face-tracking reframe has no value for archive photos/charts. Better: a second Remotion composition at 1080x1920 using the same scene JSON, with highlight selection by LLM over the aligned transcript. Not tested.

### Gaps
- Licenses (other than OpenShorts MIT), last commit dates and real quality of each tool not verified; descriptions are repo/marketing copy.

## 8. Thumbnail generation helpers

### Takeaway
Nothing was researched for this question.

### Cited Findings
- None found.

### Inferences
- Likely cheapest approach: render thumbnails as a Remotion still (`renderStill`) from a template with the same fonts/palette, using archive photo + text; avoids new dependencies. Not verified.

### Gaps
- No search was done on thumbnail tools (image-gen models on 6 GB VRAM such as SD/FLUX variants and their licenses, Pillow/Satori templating). Needs a follow-up.
