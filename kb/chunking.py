"""Part 2a — Chunking.

Two strategies so you can *measure* the difference in the benchmark:

  fixed    - sliding window of N characters (the naive baseline, provided)
  heading  - one chunk per markdown section, prefixed with a breadcrumb
             "Page title > H2 > H3" so a chunk still makes sense out of context (you write it)

Every chunk is a dict:
    {"id": "graph-nexus-features-pdf-export#3", "slug": ..., "title": ..., "section": ...,
     "breadcrumb": "PDF Export > Dependencies", "text": "PDF Export > Dependencies\n\nNone. ..."}
"""
from __future__ import annotations

import re

from .crawl import load_pages

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_FENCE = re.compile(r"^```")


def fixed_chunks(page: dict, size: int = 1200, overlap: int = 200) -> list[dict]:
    """Naive baseline: cut the page body every `size` characters with `overlap`."""
    body = page["markdown"]
    out, start, i = [], 0, 0
    while start < len(body):
        text = body[start:start + size]
        out.append(_chunk(page, i, page["title"], text))
        i += 1
        start += size - overlap
    return out


def heading_chunks(page: dict, max_chars: int = 2000) -> list[dict]:
    """One chunk per section, text prefixed with its breadcrumb.

    Rules:
      * A heading line (`## Foo`) starts a new section. Lines inside ``` code fences are
        never headings (code comments often start with '#').
      * The breadcrumb is the page title followed by the *current* H2/H3/... path, e.g.
        "Combos > Arrangements > Lens". The H1 is the page title, do not repeat it.
      * Skip sections whose body (without the breadcrumb) is empty.
      * If a section is longer than `max_chars`, split it on blank lines into pieces of at
        most ~max_chars, each piece keeping the same breadcrumb.
      * Chunk text = breadcrumb + "\\n\\n" + body. Use _chunk() to build the dict.
    """
    # Part 2 — TODO: walk the lines, track the heading path, flush a chunk per section
    title = page["title"]
    lines = page["markdown"].splitlines()

    in_fence = False
    # Lưu các heading cấp >= 2 theo thứ tự phân cấp: list[tuple[int, str]]
    sub_headings: list[tuple[int, str]] = []
    buf: list[str] = []
    chunks: list[dict] = []
    idx = 0

    def current_breadcrumb() -> str:
        parts = [title] + [h_title for _, h_title in sub_headings]
        return " > ".join(parts)

    def emit_pieces(body: str, breadcrumb: str) -> None:
        nonlocal idx
        cleaned = body.strip()
        if not cleaned:
            return

        prefix = f"{breadcrumb}\n\n"
        # Tách theo các khối ngăn cách bởi dòng trống
        blocks = [b.strip() for b in re.split(r"\n\s*\n", cleaned) if b.strip()]
        if not blocks:
            return

        pieces: list[str] = []
        cur = ""
        for blk in blocks:
            candidate = blk if not cur else f"{cur}\n\n{blk}"
            if len(prefix) + len(candidate) <= max_chars or not cur:
                cur = candidate
            else:
                pieces.append(cur)
                cur = blk
        if cur:
            pieces.append(cur)

        for piece in pieces:
            chunks.append(_chunk(page, idx, breadcrumb, f"{prefix}{piece}"))
            idx += 1

    breadcrumb = title
    for line in lines:
        if _FENCE.match(line.strip()):
            in_fence = not in_fence
            buf.append(line)
            continue

        if not in_fence:
            m = _HEADING.match(line)
            if m:
                emit_pieces("\n".join(buf), breadcrumb)
                buf = []

                level = len(m.group(1))
                h_text = m.group(2).strip()
                if level == 1:
                    sub_headings = []
                else:
                    sub_headings = [(lvl, t) for lvl, t in sub_headings if lvl < level]
                    sub_headings.append((level, h_text))
                breadcrumb = current_breadcrumb()
                continue

        buf.append(line)

    # Flush section cuối cùng của trang
    emit_pieces("\n".join(buf), breadcrumb)
    return chunks


def _chunk(page: dict, i: int, breadcrumb: str, text: str) -> dict:
    return {"id": f"{page['slug']}#{i}", "slug": page["slug"], "title": page["title"],
            "section": page.get("section", ""), "breadcrumb": breadcrumb, "text": text}


def build_chunks(strategy: str = "heading", pages: list[dict] | None = None) -> list[dict]:
    pages = pages if pages is not None else load_pages()
    fn = heading_chunks if strategy == "heading" else fixed_chunks
    return [c for p in pages for c in fn(p)]


if __name__ == "__main__":
    for strategy in ("fixed", "heading"):
        chunks = build_chunks(strategy)
        sizes = sorted(len(c["text"]) for c in chunks)
        print(f"{strategy:8s} {len(chunks):5d} chunks, median {sizes[len(sizes) // 2]} chars, max {sizes[-1]}")
    sample = [c for c in build_chunks("heading") if c["slug"].endswith("pdf-export")][:3]
    for c in sample:
        print("\n---", c["id"], "|", c["breadcrumb"], "\n", c["text"][:300])
