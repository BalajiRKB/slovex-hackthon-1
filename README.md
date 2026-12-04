# Lumina Learn AI

Create locally narrated 3D educational films from a topic and school grade. Story and storyboard remain internal; the main output is a playable downloadable MP4.

## Run

Apple Silicon macOS, Python 3.11+, Node 20+, FFmpeg (including its rubberband filter) and Ollama are required.

```bash
brew install node ffmpeg ollama
ollama serve
# Another terminal:
ollama pull qwen3:4b
./start.sh
```

Open http://127.0.0.1:5173. API: http://127.0.0.1:8003. `VITE_API_URL` overrides the frontend API origin. Keep frontend port 5173 for local CORS.

Setup installs dependencies and downloads the English Piper Amy voice once. Story generation, review, speech synthesis, 3D rendering and video encoding then run locally. No cloud inference or paid services.

After setup, start independently:

```bash
.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8003
# Another terminal:
cd frontend && npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

## Rendering and voice

- 3D is the default. Panda3D's TinyDisplay CPU renderer uses real triangle meshes, normals, three lights, a perspective camera, depth-buffered occlusion and animated objects. A moving camera reveals depth. It works without a GPU/display server. The [official engine configuration documentation](https://docs.panda3d.org/1.10/python/programming/configuration/configuring-panda3d) describes the TinyDisplay backend.
- Local Qwen qwen3:4b generates grade-adapted structured scenes, then reviews the lesson for factual accuracy and natural narration. It uses `think:false` and validated JSON. Model errors are explicit; there is no canned-story fallback.
- The voice is a generic youthful approximation: stock local Piper Amy with a modest 1.12 pitch/formant lift. It is not a recording or clone of a child. Piper synthesizes at normal pace; FFmpeg keeps tempo exactly 1.0. Each scene adds about 0.65 seconds of quiet pause. We no longer slow syllables to fill the requested duration.
- The length selector is a target. Story word budget follows it, but final duration follows natural speech plus pauses. The API records `duration` (requested) and `actual_duration`; the UI displays the actual duration for completed videos.
- 2D remains selectable and uses the same improved narration policy. Older saved videos keep their original 2D label.

Output is H.264/AAC MP4 at 960×540, 24fps, with captions and topic labels. Native browser controls provide playback, seeking/fullscreen, and download. The local worker serializes jobs; duplicate generation returns 409. Refreshing the UI reconnects to an active job; API restart marks interrupted jobs failed so they can be retried.

## Data and inspection

`data/lumina.sqlite3` stores projects. `data/videos/<project-id>/` contains:

- `lesson.mp4` and `poster.jpg`
- `narration-timing.json`: raw speech lengths, short pauses, words, constant tempo and pitch settings
- `render3d.json`: 3D engine, projection, lighting, camera movement and mesh/triangle counts
- `scene3d.bam`: an inspectable snapshot of the final 3D scene, with camera/lights/mesh geometry. Animation is driven procedurally by `scene3d.py`.

`LUMINA_DATA_DIR` can select another directory; install the voice into its `voices/` subdirectory. English-only generation is enabled for now. Tamil generation is paused and absent from the UI; existing Tamil files are preserved. Install/reinstall the English voice with:

```bash
.venv/bin/python -m piper.download_voices --download-dir data/voices en_US-amy-medium
```

## Practical limits

This is procedural 3D educational animation, using reusable meshes and scene families (plants, molecules, water cycle, planets, circuits and concept characters). It does not synthesize arbitrary new 3D assets, realistic humans or lip-sync. Other topics use an animated 3D concept diagram. Grade adaptation and factual review are local model judgments, not certified curriculum alignment; review content before classroom use.

Blender was tested on this machine; its Metal initialization crashed before Python execution. The working generation path uses Panda3D CPU rendering instead. No Blender installation is needed.

Piper follows its [official Python API](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/API_PYTHON.md) and has GPL-3.0 licensing; review voice model/dataset terms before redistribution. Amy model provenance: [model card](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/amy/medium/MODEL_CARD). Runtime is local-only and intended for personal loopback use, without public hosting or authentication.

## Verify

```bash
.venv/bin/pytest -q backend/tests
cd frontend && npm run build
```

Tests cover model failure, JSON generation settings, scene timing/nonempty narration, API validation/restart recovery, real 3D meshes/camera/lights/motion and the regression preventing one second of speech from being stretched into a long video slot. Also generate and play an actual MP4 for end-to-end verification.

## Fast post-video quiz

English-only lessons are currently enabled. The UI and API do not offer Tamil generation; previously completed media is preserved on disk.

Each new lesson creates exactly five multiple-choice learning checks as soon as the final narrated story is fixed, alongside video rendering. When the story has enough distinct concepts, a deterministic source-bound recall builder selects literal concept phrases from that video's narration/labels, covers multiple scenes and attaches the full source sentence. This takes milliseconds and requires no second LLM call. Questions ask learners to complete a taught idea with one of four distinct source-derived choices. Short wording adapts to grade. A validated local-model path is retained for unusual lessons without enough usable concepts. No unrelated canned quiz is substituted.

The quiz opens automatically when the video ends and can be opened from a saved/replayed video. It includes answer selection, immediate feedback/explanation and a quoted video excerpt, score out of five, retry and topic-related plant/water/space/electricity art. The movie remains the primary result.

Questions persist in SQLite per project, bound to a SHA-256 fingerprint of the final narration, grade and language. Regenerating or editing a lesson invalidates its quiz; unchanged saved videos reuse it immediately. The backend scores answers; answer keys are not sent with unattempted questions. Browser localStorage preserves attempts by project and quiz version.

The API's project `timings` reports story/review seconds, rendering/voice seconds, quiz seconds, video-ready seconds and overall elapsed seconds. Voice/video rendering runs on a worker thread, keeping the API responsive. A completed movie is available while a rare slower quiz path finishes. Quiz failure preserves the video and offers a retry.
