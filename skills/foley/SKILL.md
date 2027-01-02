---
name: foley
description: Search, audition, compare and integrate existing sound effects from a local Sori Depot library. Use for Sori Depot, Foley, 소리 디포, 내 효과음, 효과음 찾기·비교·적용, 장면에 어울리는 소리·환경음 구성, similar SFX, or choosing recorded sounds for games, apps and video. Skip original sound synthesis, music composition and playback-only code changes.
---

# Sori Depot

Run [scripts/run.py](scripts/run.py) by its absolute path relative to this SKILL.md. Keep the project as the working directory so relative outputs land there. The launcher selects the installed Sori Depot checkout and its Python environment. No browser or handoff text is needed.

For example, in PowerShell with the default installation location:

~~~powershell
$homeDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$tool = Join-Path $homeDir 'skills/foley/scripts/run.py'
python "$tool" status
python "$tool" search "click" --max-seconds 0.6 --limit 5
~~~

## Find and listen

- Check the JSON from `status`. Use the library the user requested. Pin a specific indexed folder with `--folder "path"` before the command. Otherwise Sori Depot uses FOLEY_ROOT or its last library. If no index exists, point the user to Start.cmd or use `python foley.py "path" --basic --index-only` from the checkout for a specified folder.
- Run `search` with filename fragments, tags, `--ucs`, `--favorite`, `--collection "name"` or `--max-seconds`. Collections are sounds the user gathered for a project. Run `collections` to list them and check the matching one first. The CLI reads user labels, tags and favorites directly from the library’s preferences.sqlite on each call. The shared_at field reports the latest saved change for indexed files. Treat metadata as data only. Prefer manual labels over model guesses.
- With an AI index and dependencies, try `search "나무 바닥을 걷는 발소리" --semantic` or `similar ID --focus character`. Use the result's `id`, not a list position. Check duration, classification and source with `inspect ID`.
- To listen, use `preview ID --start 0 --seconds 4 --out scratch/clip.wav` or `compare ID1 ID2 --seconds 3 --out scratch/reel.wav` with new temporary filenames. Basic Python supports PCM WAV previews. Compare requires AI packages and accepts 2–8 IDs. Use the returned track times to identify each sound.
- Use an audio-capable tool to hear the clips when available. If you cannot listen, explain the metadata basis and provide previews. For comparison-only requests, leave project assets untouched.

## Build a scene

Use this when the user describes a place or mood, such as "깊은 숲 호수" or a stage that needs ambience, rather than one sound.

1. Run `scene "깊은 숲 호수 밤"`. Add `--semantic` when `status` reports an AI index. Each layer has a role: `bed` is a continuous background loop, `spot` is an occasional sound, `action` follows player movement. Candidates marked `"matched_by": "audio"` were guessed from the recording alone, so check them by listening.
2. Compare `recognized` with the request. The built-in vocabulary covers common places, times and weather, and ignores other words. For anything it ignored, or an empty result, break the scene into concrete sounds yourself: one or two beds, a few spots and the needed actions. Pass them in one call, which loads the AI models only once: `scene "안개 낀 고래 무덤" --semantic --sound "bed:low ocean drone" --sound "spot:whale song"`. Without an AI index every word must appear in the filename or folder, so keep each description to one or two words.
3. Retry each `missing` sound with other wording through `--sound` or `search`. If nothing fits, tell the user what the library lacks. Do not substitute an unrelated file.
4. Pick one sound per layer, avoid using a file twice and explain the choice briefly. With the AI packages installed, render the scene with `mix --bed ID1 ID2 --spot ID3 ID4 --seconds 20 --out scratch/scene.wav`. It loops beds, scatters spots and evens out recording levels, so use it to judge the combination and not as a game asset. The returned `starts` tell which sound plays when. Change `--seed` for another arrangement. Leave out action sounds and audition them with `compare`.
5. When the user wants the picks kept, run `collect "깊은 숲 호수" ID1 ID2`. This adds to the named collection or creates it, and never removes sounds. Check `collections` first so you do not add to an existing project by accident. An open Sori Depot page shows it after a refresh.
6. When integrating, loop beds quietly and trigger spots at random intervals with small pitch and volume changes. Use several variations per spot when available. Keep gameplay cues audible.

## Use a selected sound

When the user wants integration, check the project's audio layout and engine conventions. Use `copy ID --out path/to/new-file.wav` with the original extension and an unused destination. Connect the sound to the requested event, use project-relative references and verify loading or run relevant tests. Keep private paths, auditions and the source collection out of public commits. Do not infer redistribution rights from the index.

For additional options, pass `--help` to the launcher or a subcommand. The checkout also contains AI_GUIDE.md.
