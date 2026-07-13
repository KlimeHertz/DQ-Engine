"""
Single home for the polars streaming-collect call.

polars 1.42's `collect(engine="streaming")` runs the streaming engine and
transparently falls back to in-memory execution for operators it does not
support — correctness is preserved either way, only peak memory changes.
Centralizing the call here means a future polars bump (or engine-argument
change) is a one-line fix, and the benchmark suite is what proves the
streaming path actually engages for the hot paths.
"""
import polars as pl


def collectStreaming(lf: pl.LazyFrame) -> pl.DataFrame:
    """
    Collects a LazyFrame with the streaming engine.
    @param lf : The LazyFrame to materialize.
    @return : The collected DataFrame.
    """
    return lf.collect(engine="streaming")


def toLazy(data: "pl.DataFrame | pl.LazyFrame") -> pl.LazyFrame:
    """
    Normalizes DataFrame/LazyFrame input to a LazyFrame, so engines accept
    both (connectors return LazyFrames; tests and programmatic callers often
    hold eager frames).
    @param data : A DataFrame or LazyFrame.
    @return : The equivalent LazyFrame.
    """
    return data.lazy() if isinstance(data, pl.DataFrame) else data
