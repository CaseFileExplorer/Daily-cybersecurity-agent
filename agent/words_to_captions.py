#!/usr/bin/env python3
"""Turn word-level timestamps into readable SRT and styled ASS captions.

Input: a JSON file in one of these shapes
  * [{"word": "Bonjour", "start": 0.0, "end": 0.42}, ...]          (generic)
  * {"segments": [{"words": [{"word", "start", "end"}, ...]}, ...]}  (faster-whisper / openai-whisper)
  * [{"text": " Bonjour", "startMs": 0, "endMs": 420}, ...]         (Remotion Caption[])
  * {"characters": [...], "character_start_times_seconds": [...],
     "character_end_times_seconds": [...]}                           (ElevenLabs alignment)

Output: <out>.srt and <out>.ass (and optionally <out>.captions.json in Remotion format).

Styles for the ASS file:
  clean    one or two lines, no animation (documentaries, tutorials)
  karaoke  whole cue visible, each word lights up as it is spoken
  pop      short cues (1-3 words), current word highlighted and scaled (Shorts/Reels)

Standard library only.
"""
import argparse, json, re, sys
from pathlib import Path

NBSP = "\u00a0"
NNBSP = "\u202f"

# ---------------------------------------------------------------- loading
def load_words(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    words = []
    if isinstance(data, dict) and "characters" in data:  # ElevenLabs alignment
        chars = data["characters"]; st = data["character_start_times_seconds"]; en = data["character_end_times_seconds"]
        cur, cs = "", None
        for c, s, e in zip(chars, st, en):
            if c.isspace():
                if cur:
                    words.append({"word": cur, "start": cs, "end": pe})
                cur, cs = "", None
            else:
                if cs is None: cs = s
                cur += c; pe = e
        if cur: words.append({"word": cur, "start": cs, "end": pe})
        return words
    if isinstance(data, dict) and "segments" in data:
        for seg in data["segments"]:
            for w in seg.get("words", []) or []:
                words.append({"word": w["word"], "start": float(w["start"]), "end": float(w["end"])})
        return clean(words)
    if isinstance(data, dict) and "words" in data:
        data = data["words"]
    for w in data:
        if "startMs" in w:
            words.append({"word": w["text"], "start": w["startMs"] / 1000, "end": w["endMs"] / 1000})
        else:
            words.append({"word": w.get("word", w.get("text", "")), "start": float(w["start"]), "end": float(w["end"])})
    return clean(words)

def clean(words):
    out = []
    for w in words:
        t = w["word"].strip()
        if not t: continue
        if w["end"] <= w["start"]: w["end"] = w["start"] + 0.05
        out.append({"word": t, "start": w["start"], "end": w["end"]})
    out.sort(key=lambda w: w["start"])
    return out

# ---------------------------------------------------------------- typography
def french_spacing(text):
    text = re.sub(r"\s*([;:!?»])", lambda m: (NNBSP if m.group(1) in ";!?" else NBSP) + m.group(1), text)
    text = re.sub(r"«\s*", "«" + NBSP, text)
    return text

def join_words(ws, lang):
    s = ""
    for w in ws:
        t = w["word"]
        if not s: s = t
        elif re.match(r"^[,.;:!?»)\]…]", t) or s.endswith(("'", "’", "(", "«", "-")): s += t
        else: s += " " + t
    return french_spacing(s) if lang == "fr" else s

def split_lines(ws, max_chars, max_lines, lang):
    """Break a cue into at most max_lines balanced lines; returns list of word lists."""
    if max_lines == 1 or len(join_words(ws, lang)) <= max_chars:
        return [ws]
    best, best_score = [ws], 1e9
    for i in range(1, len(ws)):
        a, b = join_words(ws[:i], lang), join_words(ws[i:], lang)
        if len(a) > max_chars or len(b) > max_chars: continue
        score = abs(len(a) - len(b))
        if ws[i - 1]["word"][-1:] in ",;:": score -= 6       # break after punctuation
        if ws[i]["word"].lower() in ("de", "du", "des", "la", "le", "les", "un", "une", "the", "a", "an", "of", "to"):
            score -= 2                                          # prefer breaking before small words
        if score < best_score: best, best_score = [ws[:i], ws[i:]], score
    return best

# ---------------------------------------------------------------- grouping
def group(words, max_chars, max_lines, max_dur, max_words, gap):
    cues, cur = [], []
    limit = max_chars * max_lines
    for w in words:
        if cur:
            text_len = sum(len(x["word"]) + 1 for x in cur) + len(w["word"])
            if (text_len > limit or len(cur) >= max_words
                    or w["start"] - cur[-1]["end"] > gap
                    or w["end"] - cur[0]["start"] > max_dur
                    or re.search(r"[.!?…]$", cur[-1]["word"])):
                cues.append(cur); cur = []
        cur.append(w)
    if cur: cues.append(cur)
    return cues

def timings(cues, min_dur, lead_out):
    out = []
    for i, c in enumerate(cues):
        start, end = c[0]["start"], c[-1]["end"] + lead_out
        nxt = cues[i + 1][0]["start"] if i + 1 < len(cues) else None
        if end - start < min_dur: end = start + min_dur
        if nxt is not None and end > nxt - 0.04: end = max(c[-1]["end"], nxt - 0.04)
        out.append((start, end))
    return out

# ---------------------------------------------------------------- writers
def srt_t(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def ass_t(t):
    cs = int(round(t * 100)); h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"

def ass_color(hex_rgb, alpha=0):
    h = hex_rgb.lstrip("#"); r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()

def esc(t):
    return t.replace("\\", "\\\\").replace("{", "(").replace("}", ")")

def write_srt(path, cues, times, args):
    blocks = []
    for i, (c, (s, e)) in enumerate(zip(cues, times), 1):
        lines = [join_words(l, args.lang) for l in split_lines(c, args.max_chars, args.max_lines, args.lang)]
        blocks.append(f"{i}\n{srt_t(s)} --> {srt_t(e)}\n" + "\n".join(lines) + "\n")
    Path(path).write_text("\n".join(blocks), encoding="utf-8")

def write_ass(path, cues, times, args):
    W, H = (1080, 1920) if args.vertical else (1920, 1080)
    size = args.font_size or ((96 if args.style == "pop" else 80) if args.vertical else 60)
    margin_v = args.margin_v if args.margin_v is not None else (int(H * 0.28) if args.vertical else 70)
    emph = {e.lower() for e in (args.emphasis or [])}
    hi, base = args.highlight, args.color
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{args.font},{size},{ass_color(base)},{ass_color(hi) if args.style != 'karaoke' else ass_color(base, 0)},{ass_color(args.outline)},{ass_color('000000', 0x80)},-1,0,0,0,100,100,0,0,{3 if args.box else 1},{args.outline_width},{0 if args.box else 2},2,80,80,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    def word_txt(w, active):
        t = esc(w["word"])
        if args.uppercase: t = t.upper()
        is_emph = re.sub(r"[^\w]", "", w["word"].lower()) in emph
        if active and args.style == "pop":
            return "{\\c%s\\fscx118\\fscy118}%s{\\c%s\\fscx100\\fscy100}" % (ass_color(hi), t, ass_color(base))
        if is_emph:
            return "{\\c%s}%s{\\c%s}" % (ass_color(args.emphasis_color), t, ass_color(base))
        return t
    for c, (s, e) in zip(cues, times):
        lines = split_lines(c, args.max_chars, args.max_lines, args.lang)
        intro = "{\\fad(60,40)}" if args.style == "clean" else "{\\fscx92\\fscy92\\t(0,90,\\fscx100\\fscy100)}"
        if args.style == "clean":
            txt = "\\N".join(" ".join(word_txt(w, False) for w in l) for l in lines)
            ev.append((s, e, intro + txt))
        elif args.style == "karaoke":
            # \kf sweeps PrimaryColour over SecondaryColour; we invert so spoken words take the highlight colour.
            parts, prev = [], s
            for li, l in enumerate(lines):
                seg = []
                for w in l:
                    pre = max(0, int(round((w["start"] - prev) * 100)))
                    dur = max(1, int(round((w["end"] - w["start"]) * 100)))
                    if pre: seg.append("{\\k%d}" % pre)
                    seg.append("{\\kf%d}%s " % (dur, esc(w["word"].upper() if args.uppercase else w["word"])))
                    prev = w["end"]
                parts.append("".join(seg).rstrip())
            style = "{\\1c%s\\2c%s}" % (ass_color(hi), ass_color(base))
            ev.append((s, e, intro + style + "\\N".join(parts)))
        else:  # pop: one event per active word
            flat = [w for l in lines for w in l]
            for k, w in enumerate(flat):
                ws = w["start"] if k else s
                we = flat[k + 1]["start"] if k + 1 < len(flat) else e
                txt = "\\N".join(" ".join(word_txt(x, x is w) for x in l) for l in lines)
                ev.append((ws, we, (intro if k == 0 else "") + txt))
    body = "".join(f"Dialogue: 0,{ass_t(s)},{ass_t(e)},Default,,0,0,0,,{t}\n" for s, e, t in ev)
    Path(path).write_text(header + body, encoding="utf-8")

def write_remotion(path, words):
    caps = [{"text": (" " if i else "") + w["word"], "startMs": round(w["start"] * 1000), "endMs": round(w["end"] * 1000),
             "timestampMs": round((w["start"] + w["end"]) * 500), "confidence": None} for i, w in enumerate(words)]
    Path(path).write_text(json.dumps(caps, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("words_json"); p.add_argument("-o", "--out", required=True, help="output path without extension")
    p.add_argument("--style", choices=["clean", "karaoke", "pop"], default="clean")
    p.add_argument("--vertical", action="store_true", help="1080x1920 canvas (Shorts/Reels)")
    p.add_argument("--lang", default="fr", help="'fr' applies French non-breaking spaces before : ; ! ? and inside « »")
    p.add_argument("--max-chars", type=int, default=None, help="per line (default 42, pop 18, vertical 24)")
    p.add_argument("--max-lines", type=int, default=None, help="default 2 (pop: 1)")
    p.add_argument("--max-words", type=int, default=None, help="default 14 (pop: 3)")
    p.add_argument("--max-dur", type=float, default=6.0); p.add_argument("--min-dur", type=float, default=0.8)
    p.add_argument("--gap", type=float, default=0.6, help="pause (s) that forces a new cue")
    p.add_argument("--font", default="Montserrat"); p.add_argument("--font-size", type=int)
    p.add_argument("--color", default="FFFFFF"); p.add_argument("--highlight", default="FFD400")
    p.add_argument("--outline", default="000000"); p.add_argument("--outline-width", type=float, default=4)
    p.add_argument("--box", action="store_true", help="opaque box behind text instead of outline")
    p.add_argument("--margin-v", type=int); p.add_argument("--uppercase", action="store_true")
    p.add_argument("--emphasis", nargs="*", help="words to colour with --emphasis-color (hook keywords)")
    p.add_argument("--emphasis-color", default="FF3B30")
    p.add_argument("--remotion", action="store_true", help="also write <out>.captions.json (Remotion Caption[])")
    a = p.parse_args()
    pop = a.style == "pop"
    a.max_chars = a.max_chars or (18 if pop else (24 if a.vertical else 42))
    a.max_lines = a.max_lines or (1 if pop else 2)
    a.max_words = a.max_words or (3 if pop else 14)
    words = load_words(a.words_json)
    if not words: sys.exit("no words found in input")
    cues = group(words, a.max_chars, a.max_lines, a.max_dur, a.max_words, a.gap)
    times = timings(cues, a.min_dur, 0.15 if not pop else 0.0)
    write_srt(a.out + ".srt", cues, times, a)
    write_ass(a.out + ".ass", cues, times, a)
    if a.remotion: write_remotion(a.out + ".captions.json", words)
    cps = max(sum(len(w["word"]) + 1 for w in c) / max(0.01, e - s) for c, (s, e) in zip(cues, times))
    print(f"{len(words)} words -> {len(cues)} cues; max reading speed {cps:.1f} chars/s"
          + ("  (above 20 cps: consider slowing the voice or shortening the text)" if cps > 20 else ""))
    print(f"wrote {a.out}.srt and {a.out}.ass" + (f" and {a.out}.captions.json" if a.remotion else ""))

if __name__ == "__main__":
    main()
