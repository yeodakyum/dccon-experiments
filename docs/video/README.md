# Project video

A 7-minute narrated presentation of *Read the Room*. The slides are manim scenes (`scenes.py`, one per slide), the
narration is Gemini 3.8 Flash TTS called through OpenRouter, and the demo segment is recorded from the real demo page
(`experiments/chat/index.html`) with the saved BGE-M3 responses in `experiments/results/chat/dev-cases-bge-m3.jsonl`
replayed in place of the backend.

Outputs go to `build/out/` (ignored by git):

- `read-the-room.mp4`: clean video with a soft English subtitle track
- `read-the-room-captions.mp4`: the same video with burned-in captions
- `read-the-room.en.srt`: captions for upload sites

## Edit and rebuild

The script lives in `narration.py`, one beat per sentence: `text` is the caption, `say` is what the voice reads when a
name needs respelling, and `slide`/`step` pick the scene and the build step shown during the sentence. Each scene in
`scenes.py` has methods `s0`, `s1`, … for its build steps; their timing comes from `build/timeline.json`.

```sh
pip install manim soundfile pillow numpy playwright qrcode faster-whisper   # Python 3.13; Playwright drives the installed Chrome
python assets.py          # stickers and QR code the slides show (needs data/week/)
python tts.py             # narration audio + build/timeline.json (needs OPENROUTER_API_KEY; VOICE=Charon by default)
python demo_capture.py    # build/demo/*.png from the real demo page
python compose.py --plan  # check the demo typing/loading fits the narration (raise `hold` in narration.py if slack < 0)
python render_manim.py    # build/manim/slides.mp4 (python render_manim.py Dev renders one scene again)
python compose.py         # encode build/out/*
```

`tts.py` caches each sentence under `build/audio/`, so only changed sentences call the API. With faster-whisper
installed it transcribes each clip, places the mid-sentence build steps on the spoken words, and prints the sentences
whose transcript differs most from the script.

`FAST=1 manim -ql -s scenes.py Dev` saves the final state of one scene for a quick look (`UPTO=2` stops after step 2).
`python compose.py --stills 12.5 330` writes single frames of the composed video.
