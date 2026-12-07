---
name: stokastisk
description: >-
  Python 3.13 SDK around a bundled vLLM 0.25.1 for Kaggle's dual NVIDIA Tesla T4 (SM75, CUDA 13.0) with Triton attention.
  Use when writing Python code that uses the stokastisk package.
license: Apache-2.0
compatibility: Requires Python >=3.13,<3.14 on a Kaggle GPU T4 x2 notebook.
---

# Stokastisk

Install only the hash-pinned wheel. Do not run a bare `pip install stokastisk`: the project is not distributed on PyPI.

```bash
python -m pip install --index-url https://pypi.org/simple "stokastisk @ https://huggingface.co/waqasm86/stokastisk/resolve/main/wheels/stokastisk-0.1.0-7-cp313-cp313-linux_x86_64.whl#sha256=2c3b0af1c2e8d726f91cde9d2684b6732772bb20a23b938e3e259b0e3f1964f4"
```

```python
from stokastisk import LLM, StokastiskConfig

with LLM("Qwen/Qwen2.5-0.5B-Instruct", config=StokastiskConfig(max_model_len=2048)) as llm:
    print(llm.complete("The capital of France is", max_tokens=16))
```

Rules: keep `TRITON_ATTN`; do not claim support for other GPUs or untested models; install build 7, the current recommended release; Gemma 3 needs `float32`.

Documentation index: https://stokastisk-ai.github.io/llms.txt
