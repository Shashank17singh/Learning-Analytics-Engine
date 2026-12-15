"""Check generated questions before a timed test starts. No provider or UI dependencies."""

import hashlib
import math
import operator
import re
from decimal import Decimal, InvalidOperation

import placement

ROUND_TYPES = {
    "Aptitude Round": ("single_mcq", "numerical"),
    "Technical MCQ Round": ("single_mcq",),
    "Coding Round": ("coding",),
    "System Design Round": ("system_design",),
    "HR & Behavioural Round": ("written",),
    "Group Discussion & Writing": ("written",),
}
OBJECTIVE = ("single_mcq", "multi_mcq", "numerical")
BATCH_SIZE = 8
EXTRA_REQUESTS = 2


def exam_preset(exams, *labels):
    """Match whole exam names, including ones which end with a parenthesis."""
    for label in labels:
        for name in exams:
            if re.search(
                r"(?<!\w)" + re.escape(name) + r"(?!\w)", label, re.IGNORECASE
            ):
                return name
    return None


def is_mock(*labels):
    return any(re.search(r"\bmocks?\b", label, re.IGNORECASE) for label in labels)


_WORDS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
]
_OPERATIONS = {
    "+": operator.add,
    "plus": operator.add,
    "-": operator.sub,
    "−": operator.sub,
    "minus": operator.sub,
    "*": operator.mul,
    "×": operator.mul,
    "times": operator.mul,
    "/": operator.truediv,
    "÷": operator.truediv,
    "divided by": operator.truediv,
}
_NUMBER = r"([+-]?\d{1,12}(?:\.\d{1,10})?|" + "|".join(_WORDS) + ")"
_EXPRESSION = re.compile(
    r"(?:what is |calculate |evaluate |solve )?"
    + _NUMBER
    + r"\s*("
    + "|".join(map(re.escape, _OPERATIONS))
    + r")\s*"
    + _NUMBER
    + r"\s*=?\s*[?.]?"
)


def _number(value):
    return _WORDS.index(value) if value in _WORDS else float(value)


def _arithmetic_matches(stem, answer):
    """Cross-check only standalone two-operand expressions with a numeric answer."""
    match = _EXPRESSION.fullmatch(stem)
    if not match:
        return True
    left, op, right = match.groups()
    try:
        expected = _OPERATIONS[op](_number(left), _number(right))
    except ZeroDivisionError:
        return False
    try:
        return math.isclose(_number(answer.casefold()), expected, abs_tol=1e-9)
    except ValueError:
        # A symbolic answer or a unit would require a more general verifier.
        return True


def _normal(text):
    return " ".join(text.casefold().split())


# Strip item labels only when they are separated from the actual question.
_ITEM_PREFIX = re.compile(
    r"^(?:(?:question|q|item)\s*#?\s*)?\d{1,4}[.):]\s+", re.IGNORECASE
)


def stem_key(text):
    return _ITEM_PREFIX.sub("", _normal(text), count=1).rstrip("? ")


def _option_key(value):
    try:
        number = Decimal(value)
    except InvalidOperation:
        # Capitalisation can be the point of a spelling or programming question.
        return ("text", " ".join(value.split()))
    return ("number", number) if number.is_finite() else ("text", value)


def _validated(question, kinds):
    kind = question["type"]
    stem = question["ques"]
    key = question.get("correct")
    if kind not in kinds or not isinstance(stem, str):
        return None
    if kind in placement.WRITTEN_TYPES:
        if not isinstance(key, str) or not key.strip():
            return None
        return dict(question, options={})
    if kind == "numerical":
        answer = str(key).strip()
        try:
            if not math.isfinite(float(answer)):
                return None
        except ValueError:
            return None
        question.update(correct=answer, options={})
    else:
        options = question["options"]
        if len(options) != 4 or any(
            type(v) not in (str, int, float) for v in options.values()
        ):
            return None
        normalized = {
            str(k).strip().lower(): str(v).strip() for k, v in options.items()
        }
        if set(normalized) != set("abcd") or not all(normalized.values()):
            return None
        if len({_option_key(v) for v in normalized.values()}) != 4:
            return None
        question["options"] = {k: normalized[k] for k in "abcd"}
        if kind == "multi_mcq":
            values = key if isinstance(key, list) else str(key).split(",")
            keys = [str(k).strip().lower() for k in values]
            if (
                len(set(keys)) < 2
                or len(keys) != len(set(keys))
                or not set(keys) <= set(normalized)
            ):
                return None
            return dict(question, correct=",".join(sorted(keys)))
        key = str(key).strip().lower()
        if key not in normalized:
            return None
        question["correct"] = key
        answer = normalized[key]
    return question if _arithmetic_matches(stem_key(stem), answer) else None


def prepare(
    generate,
    topic,
    count,
    difficulty,
    *,
    kinds=OBJECTIVE,
    context=None,
    exam_format="Standard",
    instructions=None,
    draft=None,
    scope=None,
):
    """Return a complete set or []. Keep only approved items in the caller's session."""
    if draft is None:
        draft = {}
    signature = (
        scope,
        topic,
        count,
        difficulty,
        kinds,
        exam_format,
        instructions,
        hashlib.sha256((context or "").encode()).digest(),
    )
    if draft.get("signature") != signature:
        draft.clear()
        draft.update(signature=signature, items=[])
    items = draft["items"]
    seen = {stem_key(q["ques"]) for q in items}
    requests = math.ceil((count - len(items)) / BATCH_SIZE) + EXTRA_REQUESTS
    stalled = False
    for _ in range(requests):
        needed = min(BATCH_SIZE, count - len(items))
        prior = [q["ques"][:100] for q in items]
        before = len(items)
        raw = generate(
            topic,
            needed,
            difficulty,
            context=context,
            exam_format=exam_format,
            round_instructions=instructions,
            avoid=prior,
        )
        if not raw:
            # Empty responses can indicate missing credentials or rate limits.
            break
        for candidate in placement.clean_questions(raw):
            q = _validated(candidate, kinds)
            if q is None:
                continue
            stem = stem_key(q["ques"])
            if not stem or stem in seen:
                continue
            seen.add(stem)
            items.append(dict(q, qno=len(items) + 1))
            if len(items) == count:
                draft.clear()
                return items
        if len(items) == before:
            # A persistent format mismatch should not consume the entire exam budget.
            if stalled:
                break
            stalled = True
        else:
            stalled = False
    return []


def retry_message(draft, count):
    ready = len(draft.get("items", ()))
    return (
        f"Prepared {ready} of {count} questions. The timer has not started. "
        "Retry with the same settings in this session to request only the missing questions."
    )
