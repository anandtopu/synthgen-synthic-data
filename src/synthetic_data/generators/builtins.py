"""Built-in generators registered with the global registry.

Each generator reads its parameters from `self.params` (populated from the
YAML column entry) and returns one value per call to `generate(ctx)`.
"""

from __future__ import annotations

import datetime as _dt
import re
import string
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from dateutil import parser as date_parser

from synthetic_data.generators.base import Generator, GenerationContext, register


# ---------------------------------------------------------------------------
# Sequences and primitives
# ---------------------------------------------------------------------------


@register("sequence")
class SequenceGenerator(Generator):
    """Monotonic integer sequence — ideal for surrogate keys."""

    def setup(self) -> None:
        self._next = int(self._optional("start", 1))
        self._step = int(self._optional("step", 1))

    def generate(self, ctx: GenerationContext) -> int:
        val = self._next
        self._next += self._step
        return val


@register("integer")
class IntegerGenerator(Generator):
    def setup(self) -> None:
        self.min = int(self._optional("min", 0))
        self.max = int(self._optional("max", 1_000_000))
        if self.min > self.max:
            raise ValueError(f"integer min ({self.min}) > max ({self.max})")

    def generate(self, ctx: GenerationContext) -> int:
        return ctx.rng.randint(self.min, self.max)


@register("numeric_range")
@register("decimal")
@register("float")
class NumericRangeGenerator(Generator):
    def setup(self) -> None:
        self.min = float(self._optional("min", 0.0))
        self.max = float(self._optional("max", 1.0))
        self.precision = int(self._optional("precision", 2))
        if self.min > self.max:
            raise ValueError(f"numeric_range min ({self.min}) > max ({self.max})")

    def generate(self, ctx: GenerationContext) -> float:
        v = ctx.rng.uniform(self.min, self.max)
        if self.precision is None:
            return v
        q = Decimal(10) ** -self.precision
        return float(Decimal(v).quantize(q, rounding=ROUND_HALF_UP))


@register("boolean")
@register("bool")
class BooleanGenerator(Generator):
    def setup(self) -> None:
        self.p_true = float(self._optional("p_true", 0.5))
        if not 0.0 <= self.p_true <= 1.0:
            raise ValueError("boolean p_true must be in [0, 1]")

    def generate(self, ctx: GenerationContext) -> bool:
        return ctx.rng.random() < self.p_true


@register("constant")
class ConstantGenerator(Generator):
    def setup(self) -> None:
        self.value = self._required("value")

    def generate(self, ctx: GenerationContext) -> Any:
        return self.value


@register("null")
class NullGenerator(Generator):
    def generate(self, ctx: GenerationContext) -> None:
        return None


@register("choice")
class ChoiceGenerator(Generator):
    """Pick from `values`, optionally with `weights` of the same length."""

    def setup(self) -> None:
        self.values = list(self._required("values"))
        if not self.values:
            raise ValueError("choice 'values' must be non-empty")
        weights = self._optional("weights")
        if weights is not None:
            if len(weights) != len(self.values):
                raise ValueError("choice 'weights' length must match 'values'")
            self.weights = [float(w) for w in weights]
        else:
            self.weights = None

    def generate(self, ctx: GenerationContext) -> Any:
        if self.weights is None:
            return ctx.rng.choice(self.values)
        return ctx.rng.choices(self.values, weights=self.weights, k=1)[0]


# ---------------------------------------------------------------------------
# Strings
# ---------------------------------------------------------------------------


@register("string")
class StringGenerator(Generator):
    """Length-bounded random string from a configurable alphabet."""

    def setup(self) -> None:
        self.min_len = int(self._optional("min_length", 5))
        self.max_len = int(self._optional("max_length", 12))
        alphabet = self._optional("alphabet", "alnum")
        if alphabet == "alnum":
            self.alphabet = string.ascii_letters + string.digits
        elif alphabet == "alpha":
            self.alphabet = string.ascii_letters
        elif alphabet == "digits":
            self.alphabet = string.digits
        elif alphabet == "upper":
            self.alphabet = string.ascii_uppercase
        else:
            self.alphabet = str(alphabet)

    def generate(self, ctx: GenerationContext) -> str:
        n = ctx.rng.randint(self.min_len, self.max_len)
        return "".join(ctx.rng.choices(self.alphabet, k=n))


@register("regex")
class RegexGenerator(Generator):
    """Very small regex generator — supports literals, classes, quantifiers.

    Intentionally restricted; for complex needs, use `faker` providers.
    Supported: [abc], [a-z], \\d \\w \\s, ., quantifiers {n}, {n,m}, ?, *, +
    """

    _CLASS = {"\\d": string.digits, "\\w": string.ascii_letters + string.digits + "_", "\\s": " "}

    def setup(self) -> None:
        self.pattern = str(self._required("pattern"))
        self.max_repeat = int(self._optional("max_repeat", 8))
        self._tokens = self._tokenise(self.pattern)

    def _tokenise(self, pattern: str) -> list[tuple[str, Any, tuple[int, int]]]:
        i = 0
        out: list[tuple[str, Any, tuple[int, int]]] = []
        while i < len(pattern):
            c = pattern[i]
            if c == "\\" and i + 1 < len(pattern):
                cls = pattern[i:i + 2]
                chars = self._CLASS.get(cls, cls[1])
                i += 2
                kind, val = "class", chars
            elif c == "[":
                j = pattern.index("]", i)
                body = pattern[i + 1:j]
                chars = self._expand_class(body)
                i = j + 1
                kind, val = "class", chars
            elif c == ".":
                kind, val = "class", string.ascii_letters + string.digits
                i += 1
            else:
                kind, val = "lit", c
                i += 1
            lo, hi = 1, 1
            if i < len(pattern):
                q = pattern[i]
                if q == "?":
                    lo, hi = 0, 1; i += 1
                elif q == "*":
                    lo, hi = 0, self.max_repeat; i += 1
                elif q == "+":
                    lo, hi = 1, self.max_repeat; i += 1
                elif q == "{":
                    j = pattern.index("}", i)
                    spec = pattern[i + 1:j]
                    if "," in spec:
                        a, b = spec.split(",", 1)
                        lo, hi = int(a), int(b) if b else self.max_repeat
                    else:
                        lo = hi = int(spec)
                    i = j + 1
            out.append((kind, val, (lo, hi)))
        return out

    @staticmethod
    def _expand_class(body: str) -> str:
        out = []
        i = 0
        while i < len(body):
            if i + 2 < len(body) and body[i + 1] == "-":
                a, b = body[i], body[i + 2]
                out.extend(chr(c) for c in range(ord(a), ord(b) + 1))
                i += 3
            else:
                out.append(body[i])
                i += 1
        return "".join(out)

    def generate(self, ctx: GenerationContext) -> str:
        parts = []
        for kind, val, (lo, hi) in self._tokens:
            n = ctx.rng.randint(lo, hi)
            if kind == "lit":
                parts.append(val * n)
            else:
                parts.append("".join(ctx.rng.choices(val, k=n)))
        return "".join(parts)


@register("faker")
class FakerGenerator(Generator):
    """Delegate to a Faker provider method named in `method`.

    Any extra params are passed to the faker method, e.g.
    `method: date_between`, `start_date: -2y`, `end_date: today`.
    """

    def setup(self) -> None:
        self.method = str(self._required("method"))
        self.kwargs = {k: v for k, v in self.params.items() if k != "method"}

    def generate(self, ctx: GenerationContext) -> Any:
        fn = getattr(ctx.faker, self.method, None)
        if fn is None:
            raise AttributeError(f"Faker has no method '{self.method}'")
        return fn(**self.kwargs)


# ---------------------------------------------------------------------------
# Dates / timestamps
# ---------------------------------------------------------------------------


def _to_date(v: Any) -> _dt.date:
    if isinstance(v, _dt.date) and not isinstance(v, _dt.datetime):
        return v
    if isinstance(v, _dt.datetime):
        return v.date()
    return date_parser.parse(str(v)).date()


def _to_datetime(v: Any) -> _dt.datetime:
    if isinstance(v, _dt.datetime):
        return v
    if isinstance(v, _dt.date):
        return _dt.datetime.combine(v, _dt.time())
    return date_parser.parse(str(v))


@register("date_range")
@register("date")
class DateRangeGenerator(Generator):
    def setup(self) -> None:
        self.start = _to_date(self._optional("start", "1970-01-01"))
        self.end = _to_date(self._optional("end", _dt.date.today().isoformat()))
        if self.start > self.end:
            raise ValueError(f"date_range start ({self.start}) > end ({self.end})")
        self._span_days = (self.end - self.start).days

    def generate(self, ctx: GenerationContext) -> _dt.date:
        offset = ctx.rng.randint(0, self._span_days)
        return self.start + _dt.timedelta(days=offset)


@register("datetime_range")
@register("timestamp")
class DateTimeRangeGenerator(Generator):
    def setup(self) -> None:
        self.start = _to_datetime(self._optional("start", "1970-01-01T00:00:00"))
        self.end = _to_datetime(self._optional("end", _dt.datetime.utcnow().isoformat()))
        if self.start > self.end:
            raise ValueError(f"datetime_range start ({self.start}) > end ({self.end})")
        self._span_seconds = int((self.end - self.start).total_seconds())

    def generate(self, ctx: GenerationContext) -> _dt.datetime:
        offset = ctx.rng.randint(0, max(self._span_seconds, 0))
        return self.start + _dt.timedelta(seconds=offset)


# ---------------------------------------------------------------------------
# Cross-row / cross-table
# ---------------------------------------------------------------------------


@register("foreign_key")
@register("fk")
class ForeignKeyGenerator(Generator):
    """Sample a value from another table's column that has already been generated."""

    def setup(self) -> None:
        ref = self._optional("references") or {}
        self.ref_table = ref.get("table") or self._optional("table")
        self.ref_column = ref.get("column") or self._optional("column")
        if not self.ref_table or not self.ref_column:
            raise ValueError(
                f"foreign_key on '{self.column_name}' needs references.table and references.column"
            )
        self.allow_nulls = bool(self._optional("allow_nulls", False))
        self.distinct = bool(self._optional("distinct", False))
        self._used: set[Any] = set()

    def generate(self, ctx: GenerationContext) -> Any:
        rows = ctx.produced.get(self.ref_table)
        if not rows:
            raise RuntimeError(
                f"foreign_key '{self.column_name}' -> '{self.ref_table}.{self.ref_column}': "
                f"parent table not yet generated. Check relationship declaration."
            )
        if self.distinct:
            remaining = [r[self.ref_column] for r in rows if r[self.ref_column] not in self._used]
            if not remaining:
                if self.allow_nulls:
                    return None
                raise RuntimeError(
                    f"foreign_key '{self.column_name}' distinct=True exhausted parent keys "
                    f"in '{self.ref_table}.{self.ref_column}'"
                )
            v = ctx.rng.choice(remaining)
            self._used.add(v)
            return v
        return ctx.rng.choice(rows)[self.ref_column]


@register("composite")
class CompositeGenerator(Generator):
    """Build a value by combining other columns of the same row.

    Params:
      template: Python format string with `{col_name}` placeholders.
      columns:  explicit list of columns required (for clarity / validation).
    """

    _PLACEHOLDER = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")

    def setup(self) -> None:
        self.template = str(self._required("template"))
        declared = self._optional("columns")
        found = self._PLACEHOLDER.findall(self.template)
        self.columns = list(declared) if declared else found

    def generate(self, ctx: GenerationContext) -> str:
        row = ctx.extras.get("current_row", {})
        missing = [c for c in self.columns if c not in row]
        if missing:
            raise RuntimeError(
                f"composite '{self.column_name}' needs columns {missing} which are not yet "
                f"generated. Declare them before this column in the table."
            )
        return self.template.format(**row)
