"""Canonical ordinal model for the two-sided expanded ordered rail."""

from __future__ import annotations

import hashlib
import itertools
import json
from functools import cache
from typing import Any

BLOG = (
    "dutch",
    "cattle",
    "forest",
    "wood",
    "only",
    "because",
    "there",
    "fiber",
    "like",
    "rib",
    "roast",
    "dinner",
    "fresh",
    "have",
    "have",
    "sponsor",
    "please",
    "video",
    "there",
    "word",
    "seed",
    "phrase",
    "hidden",
    "there",
    "hidden",
    "this",
    "video",
    "title",
    "video",
    "this",
    "post",
    "expect",
    "easy",
    "this",
    "address",
    "address",
    "season",
    "market",
    "fork",
    "round",
)
VIDEO = (
    "update",
    "winter",
    "follow",
    "chat",
    "original",
    "post",
    "update",
    "account",
    "share",
    "this",
    "video",
    "more",
    "great",
    "tiny",
    "you",
    "this",
    "address",
    "seed",
    "hidden",
    "this",
    "video",
    "title",
    "video",
    "this",
    "video",
    "hidden",
    "original",
    "post",
    "this",
    "task",
    "will",
    "unlock",
    "claim",
    "expect",
    "easy",
    "there",
    "will",
    "fog",
    "lake",
    "also",
    "you",
    "more",
    "parrot",
)
TOTAL_PATHS = 807_288_405


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def _subsequences(
    stream: tuple[str, ...],
    required: frozenset[str],
    *,
    first: str | None = None,
    last: str | None = None,
) -> tuple[tuple[str, ...], ...]:
    result: set[tuple[str, ...]] = set()
    for indices in itertools.combinations(range(len(stream)), 6):
        words = tuple(stream[index] for index in indices)
        if not required.issubset(words):
            continue
        if first is not None and words[0] != first:
            continue
        if last is not None and words[-1] != last:
            continue
        result.add(words)
    return tuple(sorted(result))


def _patterns() -> tuple[tuple[bool, ...], ...]:
    result = []
    for blog_positions in itertools.combinations(range(12), 6):
        selected = frozenset(blog_positions)
        if 0 in selected and 4 not in selected and 11 not in selected:
            result.append(tuple(position in selected for position in range(12)))
    return tuple(result)


@cache
def model() -> tuple[
    tuple[tuple[str, ...], ...],
    tuple[tuple[str, ...], ...],
    tuple[tuple[bool, ...], ...],
    tuple[tuple[int, int], ...],
]:
    blogs = _subsequences(BLOG, frozenset({"dutch", "fiber", "fork"}), first="dutch")
    videos = _subsequences(VIDEO, frozenset({"fog", "parrot"}), last="parrot")
    patterns = _patterns()
    fog_ordinals = [video.index("fog") for video in videos]
    pattern_fog_ordinals = [
        sum(not from_blog for from_blog in pattern[:5]) - 1 for pattern in patterns
    ]
    pairs = tuple(
        (video_index, pattern_index)
        for video_index, fog_ordinal in enumerate(fog_ordinals)
        for pattern_index, pattern_ordinal in enumerate(pattern_fog_ordinals)
        if fog_ordinal == pattern_ordinal
    )
    if len(blogs) * len(pairs) != TOTAL_PATHS:
        raise AssertionError("ordered rail count drift")
    return blogs, videos, patterns, pairs


def decode(ordinal: int) -> tuple[str, ...]:
    blogs, videos, patterns, pairs = model()
    if not 0 <= ordinal < TOTAL_PATHS:
        raise ValueError("ordered rail ordinal out of range")
    blog_index, pair_index = divmod(ordinal, len(pairs))
    video_index, pattern_index = pairs[pair_index]
    blog = iter(blogs[blog_index])
    video = iter(videos[video_index])
    candidate = tuple(
        next(blog) if from_blog else next(video) for from_blog in patterns[pattern_index]
    )
    if candidate[0] != "dutch" or candidate[4] != "fog" or candidate[11] != "parrot":
        raise AssertionError("ordered rail anchor drift")
    return candidate


def model_descriptor() -> dict[str, Any]:
    blogs, videos, patterns, pairs = model()
    core = {
        "schema": "puzzlegpu.ordered-rail/v1",
        "enumeration": "blog-major; admissible (video-index, pattern-index) lexicographic",
        "blog_stream": BLOG,
        "video_stream": VIDEO,
        "required": {"blog": ["dutch", "fiber", "fork"], "video": ["fog", "parrot"]},
        "anchors": {"1": "dutch", "5": "fog", "12": "parrot"},
        "counts": {
            "blog_subsequences": len(blogs),
            "video_subsequences": len(videos),
            "merge_patterns": len(patterns),
            "admissible_pairs": len(pairs),
            "total_paths": TOTAL_PATHS,
        },
    }
    return {**core, "model_id": "rail_" + canonical_sha256(core)[:24]}
