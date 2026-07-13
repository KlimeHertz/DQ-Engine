import duckdb

from source.core.polars_compat import collectStreaming, toLazy
from source.core.validation_engine.backends.avalidator import AValidator
from source.core.validation_engine.rules import RULE_SPECS, Rule, columnIdOf
from source.core.validation_engine.types import RuleOutcome, ValidationResults

# The rules this backend evaluates: the rate rules that translate to plain SQL
# aggregations. Scalar/schema rules, date parsing and type casting stay on the
# polars backend for now — supports() reports exactly this set, and the
# pipeline's supports-guard rejects rule files that need more.
#
# Dialect note: `regex` uses DuckDB's regexp_matches (RE2), while the polars
# backend uses Rust's regex crate. The common subset (character classes,
# anchors, quantifiers, alternation) behaves identically; neither supports
# backreferences. Exotic patterns may differ — validate rule files against the
# backend that will run them.
SUPPORTED_RULES = frozenset({
    "not_null", "regex", "allowed_values", "range", "min_length", "max_length",
    "unique", "unique_combination", "duplicate_rate_below",
})


class duckdb_validator(AValidator):
    """
    Validation backend running the rate rules as one SQL statement over the
    dataset registered as an Arrow table in an in-process DuckDB connection.
    Proves the supports()/validate() contract with a second engine; the
    natural next step is pointing the same SQL at data that already lives in
    a warehouse instead of moving it.
    """

    def __init__(self, data):
        """
        @param data : The dataset to validate — a DataFrame or a LazyFrame
                      (materialized once and registered with DuckDB).
        """
        lf = toLazy(data)
        self.dataSchema = lf.collect_schema()
        self.columns = self.dataSchema.names()
        self.con = duckdb.connect()
        self._arrow = collectStreaming(lf).to_arrow()
        self.con.register("dataset", self._arrow)

    def supports(self, rule: Rule) -> bool:
        """
        @param rule : A parsed Rule object.
        @return : True when this backend can evaluate the rule.
        """
        spec = RULE_SPECS.get(rule.name)
        return spec is not None and spec.implemented and rule.name in SUPPORTED_RULES

    def validate(self, rules) -> ValidationResults:
        """
        Evaluates every rule in one SQL statement and returns the same
        RuleOutcome shapes as the polars backend.
        @param rules : The parsed Rule objects (all must be supported).
        @return : The ValidationResults.
        @raise ValueError : If a rule is not supported by this backend.
        """
        if not rules:
            return ValidationResults(expression_results=[], scalar_results=[])

        selects = ["count(*) AS __total"]
        params: list = []
        metas = []
        for i, rule in enumerate(rules):
            if not self.supports(rule):
                raise ValueError(f"Rule '{rule.name}' is not supported by the duckdb backend.")
            fragment, fragment_params, threshold = self.__ruleFragment(rule)
            selects.append(f"{fragment} AS r{i}")
            params.extend(fragment_params)
            metas.append((rule, threshold))

        row = self.con.execute(
            f"SELECT {', '.join(selects)} FROM dataset", params
        ).fetchone()

        total = row[0]
        outcomes = []
        for i, (rule, threshold) in enumerate(metas):
            valid_count = int(row[i + 1] or 0)
            valid_rate = valid_count / total if total else 0.0
            outcomes.append(RuleOutcome(
                rule_name=rule.name,
                valid_count=valid_count,
                invalid_count=total - valid_count,
                valid_rate=valid_rate,
                threshold=threshold,
                is_valid=valid_rate >= threshold,
                column_id=rule.column_id,
                rule_id=getattr(rule, "rule_id", None),
                severity=getattr(rule, "severity", "medium"),
                weight=getattr(rule, "weight", 1.0),
            ))
        return ValidationResults(expression_results=outcomes, scalar_results=[])

    # ------------------------------------------------------------------ private

    def __ruleFragment(self, rule: Rule) -> tuple:
        """
        private
        Builds the SQL fragment counting the rule's valid rows.
        @return : (sql_fragment, parameters, effective_threshold).
        """
        p = rule.params
        threshold = float(p["threshold"])

        if rule.name == "not_null":
            return (f"count(*) FILTER (WHERE {self.__col(p['column_id'])} IS NOT NULL)",
                    [], threshold)
        if rule.name == "regex":
            return (f"count(*) FILTER (WHERE regexp_matches({self.__col(p['column_id'])}, ?))",
                    [p["regex_pattern"]], threshold)
        if rule.name == "allowed_values":
            values = list(p["allowed_values"])
            placeholders = ", ".join("?" for _ in values)
            return (f"count(*) FILTER (WHERE {self.__col(p['column_id'])} IN ({placeholders}))",
                    values, threshold)
        if rule.name == "range":
            return (f"count(*) FILTER (WHERE {self.__col(p['column_id'])} BETWEEN ? AND ?)",
                    [p["min_value"], p["max_value"]], threshold)
        if rule.name == "min_length":
            return (f"count(*) FILTER (WHERE length({self.__col(p['column_id'])}) >= ?)",
                    [p["min_length"]], threshold)
        if rule.name == "max_length":
            return (f"count(*) FILTER (WHERE length({self.__col(p['column_id'])}) <= ?)",
                    [p["max_length"]], threshold)
        if rule.name == "unique":
            return (self.__uniqueFragment([p["column_id"]]), [], threshold)
        if rule.name == "unique_combination":
            return (self.__uniqueFragment(list(p["column_ids"])), [], threshold)
        if rule.name == "duplicate_rate_below":
            # mirror of the polars backend: valid_rate = unique-row rate,
            # compared against 1 - threshold
            return (self.__uniqueFragment([p["column_id"]]), [], 1.0 - threshold)
        raise ValueError(f"Rule '{rule.name}' is not supported by the duckdb backend.")

    def __uniqueFragment(self, column_ids: list) -> str:
        """
        private
        Counts the rows whose value (combination) occurs exactly once — the
        SQL equivalent of polars is_unique (GROUP BY treats NULLs as equal,
        matching polars' null handling).
        """
        cols = ", ".join(self.__col(c) for c in column_ids)
        return (f"(SELECT count(*) FROM (SELECT 1 AS __one FROM dataset "
                f"GROUP BY {cols} HAVING count(*) = 1))")

    def __col(self, column_id) -> str:
        """
        private
        Quotes a column identifier, validated against the dataset schema so a
        rule file can never inject SQL through a column name.
        """
        if column_id not in self.columns:
            raise ValueError(f"Column '{column_id}' does not exist in the dataset.")
        escaped = str(column_id).replace('"', '""')
        return f'"{escaped}"'


# re-exported for parity tests and callers that want the shared helper
__all__ = ["duckdb_validator", "SUPPORTED_RULES", "columnIdOf"]
