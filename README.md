# Ancient Wisdom renderer

A network-capable development environment for editing documentaries with FFmpeg. This repository contains code only; keep private media, manifests, credentials and exports outside Git.

## Open the configured development workspace

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/yaye147/ancient-wisdom-renderer?quickstart=1)

1. Use the link to create or resume your own Codespace. Check the included compute allowance first. Use Codespaces only to develop and test the renderer; run production workloads in a suitable authorised editing environment.
2. The dev container installs Python 3, FFmpeg and fonts. Run `python worker.py --help` and `python worker.py self-test`.
3. Copy your private project source manifest into `private/sources.json`. Run `python worker.py ingest private/sources.json`.
4. Prepare an ordered edit timeline in `private/timeline.json`, using the preview example in `examples/timeline.json`. Run `python worker.py validate private/timeline.json` for a no-render preflight. Render only after actual source media, rights, and expert excerpts have been checked.
5. Run `python worker.py assemble private/timeline.json --resolution 4k` to produce a working master. Then inspect the whole film, verify every credit and review the audio. Use `python worker.py export exports/workprint_4k.mp4 --expected-seconds ACTUAL_DURATION` for the two delivery resolutions. A lower-resolution source remains lower-resolution even on a 4K canvas.

## Editorial standards

For `scope: "documentary"` (the default), the body is all visual running time minus the single approved 45-second `intro` after the 15–30-second hook and an optional last `ending`. Only `moving` and `interview` count as authentic. `animated_photo`, `illustration`, `graphic`, `reading` and `ai` remain in the body denominator. The accepted authentic band is 70–80%; aim for 75%. Tag assets honestly: the validator checks declared timings and categories, not provenance or rights. Plan two to four relevant expert sources (use `expert_id` to identify a speaker across clips). If cleared interviews are unavailable, set `interview_minimum` to the feasible count and record an `interview_fallback_reason` referring to the sourced narration alternative.

For a representative 60–90-second excerpt, use `scope: "preview"`. It reports the authentic mix and counts without applying the full-documentary mix and sourcing gates. It still checks credits, interview audio and the 180-second reading separation. Use `python -m unittest discover -s tests` for the editorial gate tests.

Moving footage first. At least ten distinct fresh moving-video sources, aiming for 20+; no slide-dominated chapters. At least 180 seconds of other visual storytelling between full-screen reading blocks. Preserve genuine interview voices, original narration, source credits and synchronised golden reading animations. No automated publication. Technical validation is not the same as editorial approval.

This is a development tool, not an unattended render farm. GitHub Actions, if configured, are only for small synthetic software tests, not documentary production. Stop Codespaces when idle. Keep production footage and credentials in private storage and use an authorised production environment for long-form renders.
