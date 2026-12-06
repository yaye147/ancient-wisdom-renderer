# Ancient Wisdom renderer

A network-capable development environment for editing documentaries with FFmpeg. This repository contains code only; keep private media, manifests, credentials and exports outside Git.

## Open the configured development workspace

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/yaye147/ancient-wisdom-renderer?quickstart=1)

1. Use the link to create or resume your own Codespace. Check the included compute allowance first. Use Codespaces only to develop and test the renderer; run production workloads in a suitable authorised editing environment.
2. The dev container installs Python 3, FFmpeg and fonts. Run `python worker.py --help` and `python worker.py self-test`.
3. Copy your private project source manifest into `private/sources.json`. Run `python worker.py ingest private/sources.json`.
4. Prepare an ordered edit timeline in `private/timeline.json`, using the schema in `examples/timeline.json`. Render only after actual source media, rights, and expert excerpts have been checked.
5. Run `python worker.py assemble private/timeline.json --resolution 4k` to produce a working master. Then inspect the whole film, verify every credit and review the audio. Use `python worker.py export exports/workprint_4k.mp4 --expected-seconds ACTUAL_DURATION` for the two delivery resolutions. A lower-resolution source remains lower-resolution even on a 4K canvas.

## Editorial standards

Moving footage first. At least ten distinct fresh moving-video sources, aiming for 20+; no slide-dominated chapters. At least 180 seconds of other visual storytelling between full-screen reading blocks. Preserve genuine interview voices, original narration, source credits and synchronised golden reading animations. No automated publication. Technical validation is not the same as editorial approval.

This is a development tool, not an unattended render farm. GitHub Actions, if configured, are only for small synthetic software tests, not documentary production. Stop Codespaces when idle. Keep production footage and credentials in private storage and use an authorised production environment for long-form renders.
