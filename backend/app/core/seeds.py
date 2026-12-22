"""Random-seed ranges (context/system_design.md §12). They must never overlap."""

BENCHMARK_SEEDS = range(1, 1_000)
TRAINING_SEEDS = range(1_000, 2_000)
SHOWCASE_SEEDS = range(2_000, 3_000)
VISITOR_SEEDS = range(10_000, 2**31)
