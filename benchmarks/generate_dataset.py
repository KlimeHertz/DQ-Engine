"""
Generates the deterministic benchmark dataset: a realistic column mix at any
row count, written as CSV and Parquet.

    python benchmarks/generate_dataset.py --rows 10000000 --out-dir benchmarks/data

Columns: an int id with ~0.5% injected duplicates, a float amount with ~2%
nulls and ~0.3% strong outliers, a low-cardinality status, an email-like
string with ~2% nulls, and an ISO date. Everything is seeded — the same
--rows always produces byte-identical data, so timings are comparable
run-to-run.
"""
import argparse
import os

import numpy as np
import polars as pl

SEED = 20260712
STATUSES = ["new", "paid", "shipped", "returned", "cancelled"]


def generate(rows: int) -> pl.DataFrame:
    """
    Builds the benchmark DataFrame.
    @param rows : Number of rows to generate.
    @return : The generated DataFrame.
    """
    rng = np.random.default_rng(SEED)

    ids = np.arange(rows, dtype=np.int64)
    dup_count = rows // 200                      # ~0.5% duplicate ids
    if dup_count:
        dup_positions = rng.choice(rows, size=dup_count, replace=False)
        ids[dup_positions] = rng.choice(rows, size=dup_count, replace=True)

    amount = rng.normal(100.0, 25.0, size=rows)
    outlier_count = rows // 300                  # ~0.3% strong outliers
    if outlier_count:
        outlier_positions = rng.choice(rows, size=outlier_count, replace=False)
        amount[outlier_positions] = rng.normal(10_000.0, 500.0, size=outlier_count)
    amount_null_mask = rng.random(rows) < 0.02   # ~2% nulls

    status = rng.choice(np.array(STATUSES), size=rows)

    email_null_mask = rng.random(rows) < 0.02
    user_ids = rng.integers(0, max(rows // 2, 1), size=rows)

    days = rng.integers(0, 365, size=rows)

    df = pl.DataFrame({
        "order_id": ids,
        "amount": amount,
        "status": status,
        "email_user": user_ids,
        "day_offset": days,
    }).with_columns(
        pl.when(pl.Series(amount_null_mask)).then(None).otherwise(pl.col("amount")).alias("amount"),
        pl.when(pl.Series(email_null_mask)).then(None)
          .otherwise("user" + pl.col("email_user").cast(pl.String) + "@example.com").alias("email"),
        (pl.date(2025, 1, 1) + pl.duration(days=pl.col("day_offset"))).cast(pl.String).alias("order_date"),
    ).drop("email_user", "day_offset")
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=10_000_000)
    parser.add_argument("--out-dir", default=os.path.join(os.path.dirname(__file__), "data"))
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    df = generate(args.rows)
    csv_path = os.path.join(args.out_dir, f"bench_{args.rows}.csv")
    parquet_path = os.path.join(args.out_dir, f"bench_{args.rows}.parquet")
    df.write_csv(csv_path)
    df.write_parquet(parquet_path)
    print(f"wrote {csv_path} ({os.path.getsize(csv_path) / 1e6:.0f} MB)")
    print(f"wrote {parquet_path} ({os.path.getsize(parquet_path) / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
