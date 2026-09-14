from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cache


def unique_permutations(items: Iterable[str]) -> Iterator[tuple[str, ...]]:
    current = sorted(items)
    if not current:
        yield ()
        return
    yield tuple(current)
    while True:
        pivot = len(current) - 2
        while pivot >= 0 and current[pivot] >= current[pivot + 1]:
            pivot -= 1
        if pivot < 0:
            return
        successor = len(current) - 1
        while current[successor] <= current[pivot]:
            successor -= 1
        current[pivot], current[successor] = current[successor], current[pivot]
        current[pivot + 1 :] = reversed(current[pivot + 1 :])
        yield tuple(current)


def permutation_at_rank(items: Iterable[str], rank: int) -> tuple[str, ...]:
    """Return the factoradic permutation used by the CUDA kernel.

    This intentionally supports only distinct occurrences.  It is used by the
    independent CPU verifier to prove that a reported GPU rank maps to the
    mnemonic in the MATCH record, not merely to some mnemonic in the task.
    """

    pool = sorted(items)
    if len(set(pool)) != len(pool):
        raise ValueError("ranked CUDA permutations require distinct occurrences")
    total = math.factorial(len(pool))
    if rank < 0 or rank >= total:
        raise ValueError(f"permutation rank {rank} is outside 0..{total - 1}")
    result: list[str] = []
    remaining_rank = rank
    while pool:
        divisor = math.factorial(len(pool) - 1)
        choice, remaining_rank = divmod(remaining_rank, divisor)
        result.append(pool.pop(choice))
    return tuple(result)


def subtract_occurrences(words: Iterable[str], anchors: dict[int, str]) -> list[str]:
    remaining = list(words)
    for position, word in sorted(anchors.items()):
        try:
            remaining.remove(word)
        except ValueError as exc:
            raise ValueError(
                f"anchor position {position} requires absent occurrence {word!r}"
            ) from exc
    return remaining


def candidate_count(
    words: tuple[str, ...],
    anchors: dict[int, str],
    forbidden_positions: dict[str, tuple[int, ...]],
) -> int:
    remaining = subtract_occurrences(words, anchors)
    open_positions = tuple(position for position in range(1, 13) if position not in anchors)
    counts = Counter(remaining)
    names = tuple(sorted(counts))
    initial = tuple(counts[name] for name in names)
    forbidden = {name: frozenset(forbidden_positions.get(name, ())) for name in names}

    # Unrestricted multisets have a closed-form count. This is the dominant
    # production shape; avoid rebuilding a DP cache for every manifest task.
    if not any(forbidden[name].intersection(open_positions) for name in names):
        total = math.factorial(len(remaining))
        for count in counts.values():
            total //= math.factorial(count)
        return total

    @cache
    def visit(position_index: int, state: tuple[int, ...]) -> int:
        if position_index == len(open_positions):
            return int(not any(state))
        position = open_positions[position_index]
        total = 0
        mutable = list(state)
        for index, name in enumerate(names):
            if mutable[index] == 0 or position in forbidden[name]:
                continue
            mutable[index] -= 1
            total += visit(position_index + 1, tuple(mutable))
            mutable[index] += 1
        return total

    return visit(0, initial)


def iter_candidates(
    words: tuple[str, ...],
    anchors: dict[int, str],
    forbidden_positions: dict[str, tuple[int, ...]],
) -> Iterator[tuple[str, ...]]:
    remaining = subtract_occurrences(words, anchors)
    fixed: list[str | None] = [None] * 12
    for position, word in anchors.items():
        fixed[position - 1] = word
    open_positions = [position for position in range(1, 13) if position not in anchors]
    forbidden = {word: frozenset(positions) for word, positions in forbidden_positions.items()}

    for permutation in unique_permutations(remaining):
        if any(
            position in forbidden.get(word, ())
            for position, word in zip(open_positions, permutation, strict=True)
        ):
            continue
        concrete = fixed.copy()
        for position, word in zip(open_positions, permutation, strict=True):
            concrete[position - 1] = word
        yield tuple(word for word in concrete if word is not None)


@dataclass(frozen=True)
class NativeTask:
    task_id: str
    words: tuple[str, ...]
    anchors: dict[int, str]
    forbidden_positions: dict[str, tuple[int, ...]]
    raw_permutations: int
    expected_orders: int

    @property
    def moving_words(self) -> tuple[str, ...]:
        return tuple(sorted(subtract_occurrences(self.words, self.anchors)))

    @property
    def moving_count(self) -> int:
        return len(self.moving_words)


def native_task(
    task_id: str,
    words: tuple[str, ...],
    anchors: dict[int, str],
    forbidden_positions: dict[str, tuple[int, ...]],
) -> NativeTask:
    moving = subtract_occurrences(words, anchors)
    expected = candidate_count(words, anchors, forbidden_positions)
    return NativeTask(
        task_id=task_id,
        words=words,
        anchors=anchors,
        forbidden_positions=forbidden_positions,
        raw_permutations=math.factorial(len(moving)),
        expected_orders=expected,
    )


def candidate_at_native_rank(
    words: tuple[str, ...],
    anchors: dict[int, str],
    forbidden_positions: dict[str, tuple[int, ...]],
    rank: int,
) -> tuple[str, ...]:
    """Reconstruct and validate the exact candidate represented by a GPU rank."""

    moving = subtract_occurrences(words, anchors)
    occurrence_pool = list(enumerate(sorted(moving)))
    total = math.factorial(len(occurrence_pool))
    if rank < 0 or rank >= total:
        raise ValueError(f"permutation rank {rank} is outside 0..{total - 1}")
    occurrence_permutation: list[tuple[int, str]] = []
    remainder = rank
    while occurrence_pool:
        divisor = math.factorial(len(occurrence_pool) - 1)
        choice, remainder = divmod(remainder, divisor)
        occurrence_permutation.append(occurrence_pool.pop(choice))
    # The CUDA kernel emits one canonical occurrence ordering for each unique
    # word permutation: equal words must retain their sorted occurrence order.
    last_occurrence: dict[str, int] = {}
    for occurrence, word in occurrence_permutation:
        if occurrence < last_occurrence.get(word, -1):
            raise ValueError("GPU rank is a duplicate non-canonical occurrence ordering")
        last_occurrence[word] = occurrence
    permutation = tuple(word for _, word in occurrence_permutation)
    fixed: list[str | None] = [None] * 12
    for position, word in anchors.items():
        fixed[position - 1] = word
    open_positions = [position for position in range(1, 13) if position not in anchors]
    for position, word in zip(open_positions, permutation, strict=True):
        if position in forbidden_positions.get(word, ()):
            raise ValueError("GPU rank maps to a candidate forbidden by the task")
        fixed[position - 1] = word
    if any(word is None for word in fixed):
        raise AssertionError("native candidate reconstruction left an open position")
    return tuple(word for word in fixed if word is not None)
