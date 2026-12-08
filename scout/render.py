"""Inject the SCOUT_DATA object into the HTML template (brace-matched)."""
import json

import os


def render(template_path, out_path, data):
    html = open(template_path, encoding="utf-8").read()
    marker = "window.SCOUT_DATA = {"
    i = html.index(marker)
    start = html.index("{", i)
    depth = 0
    end = None
    for k in range(start, len(html)):
        if html[k] == "{":
            depth += 1
        elif html[k] == "}":
            depth -= 1
            if depth == 0:
                end = k + 1
                break
    if end is None:
        raise ValueError("SCOUT_DATA object not closed in template")
    payload = json.dumps(data, indent=6, ensure_ascii=False)
    out = html[:start] + payload + html[end:]
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    open(out_path, "w", encoding="utf-8").write(out)
    return out_path
