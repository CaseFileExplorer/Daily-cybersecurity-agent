"""Checks an episode (one script file from queue/) before the video is made.

Returns two lists: `errors` stop the run (the video would be broken), `warnings` are printed only.
"""

SCENE_KINDS = ["date", "headline", "stat", "list", "contrast", "quote", "question"]
REQUIRED = ["topic", "title", "description", "tags", "hook_keywords", "thumbnail", "scenes", "sources"]


def check(ep, target_seconds):
    errors, warnings = [], []
    for k in REQUIRED:
        if k not in ep:
            errors.append(f"missing field '{k}'")
    if errors:
        return errors, warnings
    scenes = ep["scenes"]
    if not 3 <= len(scenes) <= 14:
        errors.append("use 3 to 14 scenes")
    for i, s in enumerate(scenes, 1):
        k = s.get("kind")
        if k not in SCENE_KINDS:
            errors.append(f"scene {i}: kind must be one of {', '.join(SCENE_KINDS)}")
            continue
        if not s.get("narration", "").strip():
            errors.append(f"scene {i}: empty narration")
        if k in ("date", "headline", "stat", "quote", "question") and not s.get("big"):
            errors.append(f"scene {i} ({k}) needs 'big'")
        if k == "list" and not 2 <= len(s.get("items", [])) <= 5:
            errors.append(f"scene {i} (list) needs 2 to 5 items")
        if k == "contrast" and not (s.get("left") and s.get("right")):
            errors.append(f"scene {i} (contrast) needs 'left' and 'right'")
        if len(s.get("big", "")) > 60:
            warnings.append(f"scene {i}: 'big' is long ({len(s['big'])} characters); it will be shrunk to fit")
    if not ep["thumbnail"].get("top") or not ep["thumbnail"].get("highlight"):
        errors.append("thumbnail needs 'top' and 'highlight'")
    if len(ep["title"]) > 100:
        errors.append("title is longer than 100 characters (YouTube's limit)")
    words = sum(len(s.get("narration", "").split()) for s in scenes)
    lo, hi = int(target_seconds * 2.0), int(target_seconds * 2.8)
    if not lo <= words <= hi:
        warnings.append(f"narration has {words} words; about {lo}-{hi} gives a ~{target_seconds}s video")
    if scenes and scenes[-1].get("kind") != "question":
        warnings.append("the last scene is usually a question to the viewer (kind=question)")
    if len(ep["sources"]) < 2:
        warnings.append("fewer than 2 sources listed")
    return errors, warnings
