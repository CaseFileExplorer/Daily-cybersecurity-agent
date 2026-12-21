# Writing a week of scripts in the Claude app (free)

Once a week: open a new chat at claude.ai, turn on **web search** if your plan has it, paste the prompt
below, and fill in the two bracketed parts. Then save each script Claude gives you as a file in `queue/`.

---

## The prompt (copy everything between the lines)

---

You are the head writer of my faceless YouTube channel.

- Niche: real cybersecurity incidents, data leaks and hacks, explained simply
- Audience: curious beginners aged 18-35, no technical background needed
- Tone: clear, punchy documentary narration; no hype, no fear-mongering
- Length: about 90 seconds per video (180-250 words of narration)

Topics already covered (never repeat one):
[PASTE THE CONTENTS OF state/history.json HERE, OR WRITE "none yet"]

Write [7] episodes, one per story. For each one:

1. Pick a well-documented story that is not in the list above.
2. Research it. Check every date, number and name against at least two reliable sources. If sources
   disagree, say less, not more. Only cite pages you actually opened.
3. Write it as a JSON file in exactly the format below.

Writing rules:
- Scene 1 is the hook: the most striking fact in the first 5 seconds.
- The narration is read by a text-to-speech voice: short sentences, plain words. Write "1.2 terabits per
  second", not "1.2Tbps".
- On-screen text (big, heading, small, items) is short and must match what the voice says in that scene.
  "big" is at most 60 characters.
- Never include personal data, leaked passwords or content from a leak. Never accuse a named person of
  something not established by court records or official statements.
- The last scene is kind "question": a question to the viewer.
- Scene kinds: date (a date in "big"), headline (a short headline in "big"), stat (a number with unit in
  "big", e.g. "100,000" or "1.2 Tbps"), list (2-5 "items"), contrast ("left" vs "right"), quote (a short
  line in "big"), question (the question in "big").

Format (one JSON object per episode, nothing else in the file):

```json
{
  "topic": "Short name of the story",
  "title": "YouTube title, max 90 characters, honest",
  "description": "2-3 short paragraphs for YouTube. No links (sources are added automatically).",
  "tags": ["tag one", "tag two", "tag three"],
  "hook_keywords": ["2-5 single words from the narration to emphasise"],
  "thumbnail": {"top": "1-3 WORDS", "highlight": "2-4 WORDS ON THE RED BAND", "small": "a date or place"},
  "scenes": [
    {"kind": "date", "heading": "small label", "big": "21.10.2016", "small": "US East Coast",
     "narration": "What the voice says during this scene, 1-4 sentences."},
    {"kind": "stat", "heading": "The weapon", "big": "100,000", "small": "hacked cameras",
     "narration": "..."},
    {"kind": "list", "heading": "How it worked", "items": ["step one", "step two", "step three"],
     "narration": "..."},
    {"kind": "contrast", "heading": "The result", "left": "Nothing stolen", "right": "Internet unreachable",
     "narration": "..."},
    {"kind": "question", "big": "Which device at home still has its factory password?",
     "narration": "..."}
  ],
  "sources": [
    {"title": "Publication: article title", "url": "https://..."},
    {"title": "Publication: article title", "url": "https://..."}
  ]
}
```

Give me each episode as a separate JSON code block, titled with a file name like
`002-short-topic-name.json` (numbers continue from the highest file name I already have: [001]).

---

## Saving the scripts

**From the GitHub website (easiest):** open your repository → `queue` folder → **Add file → Create new
file** → name it (e.g. `002-equifax-breach.json`) → paste one JSON block → **Commit changes**.
Repeat for each episode.

**On your PC:** save each block as a `.json` file in `queue/`, then `git add queue`, `git commit -m "Scripts"`,
`git push` (one line at a time in PowerShell).

Files are used in alphabetical order, one per day. Before saving, read each script once: check the dates,
numbers and sources. That review is the quality control of your channel.

**Keep the queue full.** When it is empty, the daily run stops and GitHub emails you that it failed:
that email is your reminder to add more scripts.
