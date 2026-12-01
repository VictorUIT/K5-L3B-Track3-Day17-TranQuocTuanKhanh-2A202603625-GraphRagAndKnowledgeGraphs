"""Part 6 — GraphRAG: answer by walking the knowledge graph, not by ranking chunks.

    seeds     entities/symbols named in the question  +  pages BM25 likes best
    expand    breadth-first walk up to `hops`, skipping structural edges and hub nodes
    textualize  typed facts  "head -[REL]-> tail  (source; evidence)"  + best chunk per reached page

Global/community summaries (Edge et al., 2024) are a stretch goal; this is the *local* variant.

    python -m kb.graph_rag "Can I use the 3D view together with map mode?"
    python -m kb.graph_rag --related "map mode"
"""
from __future__ import annotations

import argparse
import re
from collections import deque
from functools import lru_cache

from . import llm
from .flat_rag import generate
from .graph_build import canon, load
from .retriever import get_retriever, tokenize

SKIP_RELATIONS = {"IN_SECTION", "NEXT", "MEMBER_OF"}   # structural: they connect everything to everything
HUB_DEGREE = 40                                        # do not expand *through* nodes busier than this
MAX_FACTS = 40
MAX_PAGES = 6


@lru_cache(maxsize=1)
def graph():
    return load()


def _label(g, n: str) -> str:
    return g.nodes[n].get("label", n)


# --------------------------------------------------------------------------- seeds
def _has_phrase_match(haystack: str, needle: str) -> bool:
    if not needle:
        return False
    parts = needle.split()
    if len(parts) == 1 and len(needle) < 4:
        return False
    pattern = r"(?<![a-z0-9_])" + r"\s+".join(re.escape(w) for w in parts) + r"(?![a-z0-9_])"
    return re.search(pattern, haystack) is not None

def seeds(question: str, g=None, k_pages: int = 3) -> list[str]:
    """Return seed node ids for the question, most specific first, no duplicates:
      1. every Symbol / Entity node whose canonical label occurs in the question
         (match whole words; for single-word labels require length >= 4 to avoid noise),
      2. the pages of the top-`k_pages` BM25 chunks for the question ("page:<slug>").
    """
    g = g or graph()
    # Part 6 — TODO: label match in the question + BM25 page seeds
    g = g or graph()
    q_norm = re.sub(r"\s+", " ", question.lower()).strip()

    matched: list[tuple[int, str]] = []
    for n, d in g.nodes(data=True):
        ntype = d.get("type")
        if ntype != "Symbol" and not n.startswith("ent:"):
            continue
        c_label = canon(d.get("label", ""))
        if _has_phrase_match(q_norm, c_label):
            matched.append((-len(c_label), n))

    matched.sort(key=lambda item: (item[0], item[1]))

    result: list[str] = []
    seen: set[str] = set()

    for _, nid in matched:
        if nid in g and nid not in seen:
            seen.add(nid)
            result.append(nid)

    retriever = get_retriever()
    for ch in retriever.search(question, k_pages):
        slug = ch.get("slug")
        if not slug:
            continue
        pid = f"page:{slug}"
        if pid in g and pid not in seen:
            seen.add(pid)
            result.append(pid)

    return result


# --------------------------------------------------------------------------- expand
def expand(g, start: list[str], hops: int = 2) -> tuple[set[str], list[tuple]]:
    """Breadth-first walk from the seeds over edges in BOTH directions (g.out_edges and
    g.in_edges), up to `hops` steps. Ignore edges whose relation is in SKIP_RELATIONS.
    A node with total degree > HUB_DEGREE may be reached but is not expanded further
    (seeds are always expanded). Returns (visited nodes, list of traversed edges as
    (u, v, data) tuples, each edge once)."""
    # Part 6 — TODO: BFS over in+out edges with relation filter and hub cut-off
    visited: set[str] = set()
    queue: deque[tuple[str, int]] = deque()

    for s in start:
        if s in g and s not in visited:
            visited.add(s)
            queue.append((s, 0))

    traversed: list[tuple] = []
    seen_edges: set[tuple[str, str, str, str]] = set()

    while queue:
        node, depth = queue.popleft()
        if depth >= hops:
            continue
        if depth > 0 and g.degree(node) > HUB_DEGREE:
            continue

        incident = list(g.out_edges(node, keys=True, data=True)) + list(
            g.in_edges(node, keys=True, data=True)
        )
        for u, v, k, d in incident:
            if d.get("relation") in SKIP_RELATIONS:
                continue
            ekey = (u, v, str(k), str(d.get("relation", "")))
            if ekey not in seen_edges:
                seen_edges.add(ekey)
                traversed.append((u, v, d))
            for nxt in (u, v):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append((nxt, depth + 1))

    return visited, traversed


# --------------------------------------------------------------------------- textualize
def _edge_score(d: dict, question_tokens: set[str], g, u, v) -> float:
    """Prefer semantic (llm) edges and edges whose endpoints share words with the question."""
    words = set(tokenize(_label(g, u) + " " + _label(g, v)))
    return {"llm": 3.0, "derived": 1.0}.get(d.get("layer"), 0.5) + len(words & question_tokens)


def textualize(g, question: str, nodes: set[str], edges: list[tuple]) -> tuple[str, list[str]]:
    """Turn the subgraph into LLM context. Returns (context text, page slugs used).

    * Facts: keep llm-layer and RELATED/LINKS_TO/MENTIONS edges, rank them with _edge_score,
      keep the top MAX_FACTS, one line each:
          Chart.layout -[REQUIRES]-> chart.load   [graph-nexus-api-chart-layout] "evidence..."
      (llm edges carry an evidence quote; other edges just the source slug).
    * Passages: for the reached pages (page:<slug> nodes), rank them by how many kept facts
      cite them, keep MAX_PAGES, and add the best BM25 chunk *from that page* for the question.
      Format passages as "[slug] text" so generate() can cite them.
    """
    # Part 6 — TODO: rank + format facts, then attach one passage per top page
    q_tokens = set(tokenize(question))
    allowed_rels = {"RELATED", "LINKS_TO", "MENTIONS"}

    candidate_edges: list[tuple] = []
    seen_pairs: set[tuple[str, str, str, str]] = set()
    for u, v, d in edges:
        layer = d.get("layer")
        rel = d.get("relation", "")
        if layer == "llm" or rel in allowed_rels:
            sig = (u, v, rel, str(d.get("source", "")))
            if sig not in seen_pairs:
                seen_pairs.add(sig)
                candidate_edges.append((u, v, d))

    candidate_edges.sort(
        key=lambda item: (-_edge_score(item[2], q_tokens, g, item[0], item[1]), item[0], item[1])
    )
    kept_edges = candidate_edges[:MAX_FACTS]

    fact_lines: list[str] = []
    page_fact_counts: dict[str, int] = {}

    def _bump_page(slug: str | None) -> None:
        if slug:
            page_fact_counts[slug] = page_fact_counts.get(slug, 0) + 1

    for u, v, d in kept_edges:
        rel = d.get("relation", "")
        h_lbl = _label(g, u)
        t_lbl = _label(g, v)
        src = d.get("source")

        if not src:
            if isinstance(u, str) and u.startswith("page:"):
                src = u.removeprefix("page:")
            elif isinstance(v, str) and v.startswith("page:"):
                src = v.removeprefix("page:")

        if d.get("layer") == "llm":
            ev = str(d.get("evidence") or "").replace('"', "'").strip()
            src_tag = f"[{src}]" if src else ""
            ev_tag = f' "{ev}"' if ev else ""
            fact_lines.append(f"{h_lbl} -[{rel}]-> {t_lbl}   {src_tag}{ev_tag}".rstrip())
            _bump_page(src)
        else:
            src_tag = f"[{src}]" if src else ""
            fact_lines.append(f"{h_lbl} -[{rel}]-> {t_lbl}   {src_tag}".rstrip())
            if rel == "LINKS_TO":
                _bump_page(src)
                if isinstance(v, str) and v.startswith("page:"):
                    _bump_page(v.removeprefix("page:"))
            else:
                _bump_page(src)

    reached_slugs = {
        n.removeprefix("page:")
        for n in nodes
        if isinstance(n, str) and n.startswith("page:")
    }
    for slug in reached_slugs:
        page_fact_counts.setdefault(slug, 0)

    retriever = get_retriever()
    # BM25 seed pages (same query and k as seeds()) go first: ranking by fact count alone let
    # hub pages full of RELATED/LINKS_TO edges push the best text match out of the top MAX_PAGES
    # (q13 lost timeline-js-migration, q11 lost integrations-third-party-libraries).
    seed_slugs = [s for s in dict.fromkeys(c["slug"] for c in retriever.search(question, 3))
                  if s in reached_slugs]
    by_facts = sorted(
        (s for s in reached_slugs if s not in seed_slugs),
        key=lambda s: (-page_fact_counts.get(s, 0), s),
    )
    ranked_slugs = (seed_slugs + by_facts)[:MAX_PAGES]

    all_chunks = getattr(retriever, "chunks", None) or []
    q_tok_list = tokenize(question)

    passage_lines: list[str] = []
    used_pages: list[str] = []

    for slug in ranked_slugs:
        page_chunks = [c for c in all_chunks if c.get("slug") == slug]
        best_chunk = None
        if page_chunks:
            best_chunk = max(
                page_chunks,
                key=lambda c: sum(1 for tok in q_tok_list if tok in set(tokenize(c.get("text", "")))),
            )
        else:
            hits = [c for c in retriever.search(question, 20) if c.get("slug") == slug]
            if hits:
                best_chunk = hits[0]

        if best_chunk and best_chunk.get("text"):
            passage_lines.append(f"[{slug}] {best_chunk['text'].strip()}")
            used_pages.append(slug)

    sections: list[str] = []
    if fact_lines:
        sections.append("Graph facts:\n" + "\n".join(fact_lines))
    if passage_lines:
        sections.append("Page passages:\n" + "\n\n".join(passage_lines))

    return "\n\n".join(sections), used_pages

# --------------------------------------------------------------------------- answer
def answer(question: str, hops: int = 2, hybrid: bool = False) -> dict:
    """GraphRAG answer. hybrid=True also appends the flat-RAG top-4 chunks (graph + text)."""
    g = graph()
    start = seeds(question, g)
    nodes, edges = expand(g, start, hops)
    context, pages = textualize(g, question, nodes, edges)
    if hybrid:
        extra = [c for c in get_retriever().search(question, 4) if c["slug"] not in pages]
        context += "\n\n" + "\n\n".join(f"[{c['slug']}] {c['text']}" for c in extra)
        pages += list(dict.fromkeys(c["slug"] for c in extra))
    return {"answer": generate(question, context), "pages": pages, "seeds": start[:10],
            "subgraph": {"nodes": len(nodes), "edges": len(edges)},
            "context_tokens": llm.approx_tokens(context)}


def related(entity: str, g=None) -> list[str]:
    """Every semantic (llm-layer) edge touching an entity, for exploration in class."""
    g = g or graph()
    key = canon(entity)
    nodes = [n for n, d in g.nodes(data=True) if canon(d.get("label", "")) == key]
    out = []
    for n in nodes:
        for u, v, d in list(g.out_edges(n, data=True)) + list(g.in_edges(n, data=True)):
            if d.get("layer") == "llm":
                out.append(f"{_label(g, u)} -[{d['relation']}]-> {_label(g, v)}  [{d['source']}]")
    return sorted(set(out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="*")
    ap.add_argument("--related")
    ap.add_argument("--hybrid", action="store_true")
    args = ap.parse_args()
    if args.related:
        print("\n".join(related(args.related)) or "(no semantic edges: did you build with the LLM layer?)")
    else:
        q = " ".join(args.question) or "Can I use the 3D view together with map mode?"
        out = answer(q, hybrid=args.hybrid)
        print(out["answer"], "\n\npages:", ", ".join(out["pages"]))
        print("seeds:", out["seeds"], "| subgraph:", out["subgraph"])
