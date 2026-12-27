---
name: benchmarking-tools
description: Benchmarking tools including custom decorators and pytest-benchmark for performance testing
category: performance
tags: [benchmarking, testing, performance, pytest-benchmark]
dependencies: []
estimated_tokens: 173
---

# Benchmarking Tools

Tools and techniques for benchmarking Python code performance.

## Custom Benchmark Decorator

```python
import time
from functools import wraps

def benchmark(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = func(*args, **kwargs)
        elapsed = time.perf_counter() - start
        print(f"{func.__name__}: {elapsed:.6f}s")
        return result
    return wrapper

@benchmark
def my_function():
    # Code to benchmark
    pass
```

## pytest-benchmark

```python
# Install: pip install pytest-benchmark

def test_list_comprehension(benchmark):
    result = benchmark(lambda: [i**2 for i in range(10000)])
    assert len(result) == 10000

# Run: pytest --benchmark-compare
```

## Tell a Change from Noise

Two timings always differ. Before reporting a speedup, measure how much the
same code differs from itself:

1. Run the old version several times, and note the spread between runs.
2. Run the new version as many times, alternating with the old one so that
   a busy machine slows both.
3. Compare the medians. A difference smaller than the spread is no result.

```bash
# --benchmark-autosave keeps each run, and compare prints the spread
# (StdDev, IQR) next to the medians.
pytest --benchmark-autosave
pytest --benchmark-compare --benchmark-compare-fail=median:10%
```

Give the run count and the spread with the number: "median 41 ms to 33 ms,
10 runs each, spread 2 ms". A single `time.perf_counter()` pair, as in the
decorator above, shows where time goes and cannot support a comparison.
