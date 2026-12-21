"""Daily YouTube agent: next script from queue/ -> voice -> captions -> animation -> upload.

  python agent/main.py                    full run (needs YT_TOKEN_JSON)
  python agent/main.py --dry-run          everything except the upload; the script stays in the queue
  python agent/main.py --episode FILE     use this script file instead of the queue
  python agent/main.py --fake-voice       test without a Piper voice model

Scripts are JSON files in queue/, written in the Claude app with PROMPT.md. They are used in
alphabetical order (name them 001-..., 002-... or 2027-01-05-...). After a successful upload the file
moves to state/published/.
"""
import argparse
import datetime as dt
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import words_to_captions as wtc  # noqa: E402
from episode_check import check  # noqa: E402
from render import Video, thumbnail  # noqa: E402
from voice import make_voiceover  # noqa: E402

QUEUE = ROOT / "queue"
PUBLISHED = ROOT / "state" / "published"


def step(name):
    print(f"\n=== {name} ===", flush=True)
    return time.time()


def next_in_queue():
    files = sorted(p for p in QUEUE.glob("*.json") if not p.name.startswith("_"))
    return files[0] if files else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--episode", help="use this script file instead of the queue")
    ap.add_argument("--fake-voice", action="store_true")
    ap.add_argument("--voices-dir", default=str(ROOT / "voices"))
    a = ap.parse_args()

    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    today = dt.date.today().isoformat()
    out = ROOT / "out" / today
    out.mkdir(parents=True, exist_ok=True)

    t = step("1. Today's script")
    src = Path(a.episode) if a.episode else next_in_queue()
    if src is None:
        sys.exit("The queue is empty: no video today. Add script files to queue/ (see PROMPT.md).")
    try:
        episode = json.loads(src.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        sys.exit(f"{src.name} is not valid JSON ({e}). Fix or remove it; the queue is stuck until then.")
    errors, warnings = check(episode, cfg["video"]["target_seconds"])
    for w in warnings:
        print(f"  note: {w}")
    if errors:
        sys.exit(f"{src.name} has problems; fix them (the queue is stuck until then):\n- " + "\n- ".join(errors))
    (out / "episode.json").write_text(json.dumps(episode, indent=2, ensure_ascii=False), encoding="utf-8")
    remaining = len(list(QUEUE.glob("*.json"))) - (1 if not a.episode else 0)
    print(f"  file: {src.name}\n  title: {episode['title']}\n  scripts left after this one: {max(0, remaining)}")

    t = step("2. Voiceover")
    timings = make_voiceover(episode, out, cfg, a.voices_dir, fake=a.fake_voice)
    print(f"  {timings['duration']:.1f}s of audio, {len(timings['words'])} words  ({time.time() - t:.0f}s)")

    t = step("3. Captions")
    words = [{"word": w["word"], "start": w["start"], "end": w["end"]} for w in timings["words"]]
    (out / "words.json").write_text(json.dumps(words), encoding="utf-8")
    cues = wtc.group(words, 42, 2, 6.0, 14, 0.6)
    times = wtc.timings(cues, 0.8, 0.15)

    class Args: lang = cfg["channel"]["language"]; max_chars = 42; max_lines = 2
    wtc.write_srt(out / "captions.srt", cues, times, Args)
    print(f"  {len(cues)} captions  ({time.time() - t:.0f}s)")

    t = step("4. Animation + encoding")
    video = Video(episode, timings, cfg)
    video.still(min(2.0, timings["duration"] / 2), out / "check.png")
    video.render(out / "voice.wav", out / "video.mp4")
    thumbnail(episode, out / "thumbnail.png")
    print(f"  video.mp4 + thumbnail.png  ({time.time() - t:.0f}s)")

    if a.dry_run:
        print("\n(dry run: not uploading; the script stays in the queue)")
        return

    t = step("5. Upload to YouTube")
    from upload import upload
    video_id = upload(episode, out / "video.mp4", out / "captions.srt", out / "thumbnail.png", cfg)
    print(f"  ({time.time() - t:.0f}s)")

    if not a.episode:  # move the script out of the queue so tomorrow takes the next one
        PUBLISHED.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(PUBLISHED / f"{today}-{src.name}"))
    hist_path = ROOT / "state" / "history.json"
    history = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.exists() else []
    history.append({"date": today, "topic": episode["topic"], "title": episode["title"], "video_id": video_id})
    hist_path.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nDone.")


if __name__ == "__main__":
    main()
