"""
The safe expression grammar for cross_column_consistency rules.

A consistency rule is ONE comparison, written in a deliberately tiny language
that compiles to a polars expression — never evaluated as Python:

    expr    := operand op operand
    op      := ">=" | "<=" | ">" | "<" | "==" | "!="
    operand := column | column ("+"|"-") number | number | quoted string

Examples: "end_date >= start_date", "total >= subtotal + 0.0",
"quantity > 0", "status != 'cancelled'", "ship_date <= order_date + 30".

Every column referenced must be listed in the rule's column_ids (checked at
parse time) and exist in the dataset (checked when the rule evaluates).
Unary minus, arithmetic between columns, function calls and boolean chaining
are intentionally not supported — arbitrary logic belongs in a programmatic
custom_rule, not in YAML.

Null semantics: a comparison involving a null value is NOT valid (the row
counts as a failure), consistent with the strictness of the other rate rules.
"""
import operator
import re
from dataclasses import dataclass

import polars as pl

OPERATORS = {
    ">=": operator.ge,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    "<": operator.lt,
}

_TOKEN = re.compile(r"""
    \s*(?:
        (?P<op>>=|<=|==|!=|>|<)
      | (?P<number>\d+(?:\.\d+)?)
      | (?P<string>'[^']*'|"[^"]*")
      | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
      | (?P<sign>[+\-])
      | (?P<junk>\S)
    )""", re.VERBOSE)


@dataclass(frozen=True)
class Operand:
    """One side of the comparison: a column (with an optional numeric offset)
    or a literal number/string."""
    column: "str | None" = None
    offset: "float | None" = None
    literal: "object | None" = None

    def toPolars(self) -> pl.Expr:
        """
        @return : The polars expression of this operand.
        """
        if self.column is None:
            return pl.lit(self.literal)
        expr = pl.col(self.column)
        if self.offset is not None:
            expr = expr + pl.lit(self.offset)
        return expr


@dataclass(frozen=True)
class ConsistencyExpression:
    """A parsed consistency rule: left op right."""
    left: Operand
    op: str
    right: Operand
    source: str

    @property
    def columns(self) -> tuple:
        """
        @return : The columns the expression references, left to right.
        """
        return tuple(o.column for o in (self.left, self.right) if o.column is not None)

    def toPolars(self) -> pl.Expr:
        """
        @return : The polars boolean expression of the comparison (null where
                  either side is null — the rate rule counts those as failures).
        """
        return OPERATORS[self.op](self.left.toPolars(), self.right.toPolars())


def _tokenize(text: str) -> list:
    tokens = []
    pos = 0
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        if match is None:
            break
        pos = match.end()
        for kind in ("op", "number", "string", "ident", "sign", "junk"):
            value = match.group(kind)
            if value is not None:
                if kind == "junk":
                    raise ValueError(f"unexpected character {value!r} in expression {text!r}")
                tokens.append((kind, value))
                break
    return tokens


def _parseOperand(tokens: list, text: str) -> Operand:
    if not tokens:
        raise ValueError(f"expression {text!r} ends unexpectedly — expected a column, "
                         f"number or quoted string")
    kind, value = tokens.pop(0)
    if kind == "number":
        return Operand(literal=float(value) if "." in value else int(value))
    if kind == "string":
        return Operand(literal=value[1:-1])
    if kind == "ident":
        if tokens and tokens[0][0] == "sign":
            sign = tokens.pop(0)[1]
            if not tokens or tokens[0][0] != "number":
                raise ValueError(f"expected a number after '{value} {sign}' in {text!r}")
            number = tokens.pop(0)[1]
            offset = float(number) if "." in number else int(number)
            return Operand(column=value, offset=offset if sign == "+" else -offset)
        return Operand(column=value)
    raise ValueError(f"expected a column, number or quoted string in {text!r}, got {value!r}")


def parseConsistencyExpression(text: object, column_ids: object) -> ConsistencyExpression:
    """
    Parses a consistency_rule string into a ConsistencyExpression. The inputs
    come straight from YAML, so their types are validated here too.

    @param text : The rule text, e.g. "end_date >= start_date".
    @param column_ids : The rule's declared columns; every column the
                        expression references must be listed here, so the
                        report's column attribution stays honest.
    @return : The parsed expression.
    @raise ValueError : On any grammar violation, unknown token, chained
                        comparison, wrong input type, or column missing from
                        column_ids.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("consistency_rule must be a non-empty string")
    if column_ids is not None and not isinstance(column_ids, (list, tuple)):
        raise ValueError("column_ids must be a list of column names")

    tokens = _tokenize(text)
    left = _parseOperand(tokens, text)
    if not tokens or tokens[0][0] != "op":
        raise ValueError(f"expected a comparison operator ({', '.join(OPERATORS)}) in {text!r}")
    op = tokens.pop(0)[1]
    right = _parseOperand(tokens, text)
    if tokens:
        extra = " ".join(v for _, v in tokens)
        raise ValueError(f"unexpected trailing input {extra!r} in {text!r} — "
                         f"a consistency rule is exactly one comparison")

    expression = ConsistencyExpression(left=left, op=op, right=right, source=text)
    if not expression.columns:
        raise ValueError(f"expression {text!r} references no column")
    declared = set(column_ids or ())
    undeclared = [c for c in expression.columns if c not in declared]
    if undeclared:
        raise ValueError(
            f"column(s) {undeclared} used in {text!r} are not listed in column_ids {sorted(declared)}"
        )
    return expression
