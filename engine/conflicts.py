"""Advisory first-match checks. Do not run user regexes against synthetic mail."""
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Window:
    """One weekday's inclusive range of dates and half-open range of local times."""
    day: int
    first: int
    last: int
    start: str
    end: str

    def intersects(self, other: "Window") -> bool:
        return (self.day == other.day and max(self.first, other.first) <= min(self.last, other.last)
                and max(self.start, other.start) < min(self.end, other.end))

    def covers(self, other: "Window") -> bool:
        return (self.day == other.day and self.first <= other.first and self.last >= other.last
                and self.start <= other.start and self.end >= other.end)


def _windows(rule: dict) -> list[Window]:
    low = date.fromisoformat(rule["date_start"]).toordinal() if rule.get("date_start") else 1
    high = date.fromisoformat(rule["date_end"]).toordinal() if rule.get("date_end") else date.max.toordinal()
    start, end = rule.get("time_start") or "00:00", rule.get("time_end") or "24:00"
    # The after-midnight segment inherits its start day's weekday and date bounds.
    parts = [(start, end, 0)] if start < end else [(start, "24:00", 0), ("00:00", end, 1)]
    result = []
    for day in rule.get("weekdays") or range(1, 8):
        for left, right, shift in parts:
            # Ordinal one is a Monday. Find the first and last actual occurrence
            # of this weekday, even in a one-day range at a calendar boundary.
            first = low + (day - low) % 7 + shift
            limit = min(high, date.max.toordinal() - shift)
            last = limit - (limit - day) % 7 + shift
            if first <= last and left < right:
                result.append(Window((day + shift - 1) % 7 + 1, first, last, left, right))
    return result


def _words(rule: dict) -> set[str]:
    return {word.strip().casefold() for word in rule.get("body_contains", "").splitlines() if word.strip()}


def _text_covers(early: dict, late: dict) -> bool:
    for field in ("sender", "subject"):
        needle = early.get(field + "_contains", "").casefold()
        if needle not in late.get(field + "_contains", "").casefold():
            return False
        pattern = early.get(field + "_regex")
        if pattern and pattern != late.get(field + "_regex"):
            return False
    # Body lines are OR alternatives. Every later alternative must imply one earlier alternative.
    words = _words(early)
    if not words:
        return True
    later = _words(late)
    return bool(later) and all(any(w in term for w in words) for term in later)


def _related(a: dict, b: dict) -> bool:
    """Flag common or nested triggers, avoiding a prompt on every unrelated text rule."""
    for field in ("sender", "subject"):
        left, right = (rule.get(field + "_contains", "").casefold() for rule in (a, b))
        if left and right and left not in right and right not in left:
            return False
        # Distinct regexes are opaque. Never assert that they are equivalent.
        x, y = a.get(field + "_regex"), b.get(field + "_regex")
        if x and y and x != y:
            return False
    left_words, right_words = _words(a), _words(b)
    return not left_words or not right_words or any(
        left in right or right in left for left in left_words for right in right_words
    )


def conflicts(draft: dict, rules: list[dict]) -> list[dict]:
    """Compare one draft with active rules in the same order as find_rule."""
    if not draft.get("enabled", True):
        return []
    target = _windows(draft)
    # SQLite assigns a new id after every existing id at equal priority.
    order = draft["priority"], draft.get("id") or 2**63
    warnings = []
    for item in rules:
        if item["id"] == draft.get("id") or not item.get("enabled", True):
            continue
        if (draft.get("account_id") and item.get("account_id")
                and draft["account_id"] != item["account_id"]):
            continue
        other = _windows(item)
        if not any(a.intersects(b) for a in target for b in other):
            continue
        before = (item["priority"], item["id"]) < order
        early, late = (item, draft) if before else (draft, item)
        first, second = (other, target) if before else (target, other)
        full = (
            (not early.get("account_id") or early["account_id"] == late.get("account_id"))
            and all(any(a.covers(b) for a in first) for b in second)
            and _text_covers(early, late)
        )
        if full or _related(early, late):
            warnings.append({
                "id": item["id"], "name": item["name"], "priority": item["priority"],
                "before": before, "full": full,
            })
    return sorted(warnings, key=lambda row: (not row["full"], row["priority"], row["id"]))
