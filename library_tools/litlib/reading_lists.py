"""Reading lists pasted into the app (e.g. from Obsidian)."""
from __future__ import annotations

from .settings import BULLET_RE, HEADING_RE, LINK_RE, STATUS_WORDS, URL_RE
from .text import clean_ws


def parse_reading_list(text):
    """Find the links in a pasted reading list (e.g. an Obsidian note) and their headings.

    Lines that are reading-order words ("Now", "Someday"...) set the reading status of
    the links below them; other headings and link-less bullet points become tags.

    Parameters
    ----------
    text : str
        Markdown or plain text.

    Returns
    -------
    tuple
        ``(items, skipped)``: one dict per link (``text``, ``url``, ``headings``,
        ``section``), and the link-less topics that had no links under them.
    """
    items, topics = [], []
    section, group, bullets = "", "", []  # bullets: [(indent, topic dict)]
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        links = [(clean_ws(t), u) for t, u in LINK_RE.findall(line)]
        links += [("", u) for u in URL_RE.findall(LINK_RE.sub(" ", line))]
        bullet = BULLET_RE.match(line)
        if bullet:
            indent = len(bullet.group(1).expandtabs(4))
            while bullets and bullets[-1][0] >= indent:
                bullets.pop()
            if not links:
                topic = {"name": clean_ws(LINK_RE.sub(" ", bullet.group(2))).strip(":"),
                         "count": 0, "section": section, "group": group}
                topics.append(topic)
                bullets.append((indent, topic))
                continue
        elif not links:
            heading = HEADING_RE.match(line)
            name = clean_ws(heading.group(2) if heading else line).strip(":")
            bullets = []
            if name.lower() in STATUS_WORDS:
                section, group = name, ""
            else:
                group = name
            continue
        context = ([group] if group else []) + [b[1]["name"] for b in bullets]
        for b in bullets:
            b[1]["count"] += len(links)
        for link_text, url in links:
            items.append({"text": link_text, "url": url.rstrip(".,;"),
                          "headings": context, "section": section})
    skipped = [t["name"] for t in topics if t["count"] == 0]
    return items, skipped
