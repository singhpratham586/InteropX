"""Rebuild the browser model from the pinned upstream files with Python and NumPy."""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

# https://huggingface.co/minishlab/potion-base-2M/tree/389b9f64be5aa4ae7a6bc6fe95ef20ce485ae5da
source = Path(sys.argv[1])
target = Path(__file__).resolve().parents[1] / "web" / "models"
target.mkdir(exist_ok=True)


def verified(name, digest):
    raw = (source / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Unexpected content for {name}")
    return raw


tokenizer = json.loads(verified("tokenizer.json",
    "e67e803f624fb4d67dea1c730d06e1067e1b14d830e2c2202569e3ef0f70bb50"))
vocab = tokenizer["model"]["vocab"]
ordered = sorted(vocab, key=vocab.get)
assert [vocab[word] for word in ordered] == list(range(29528))
(target / "potion-v1.json").write_bytes(json.dumps(ordered, ensure_ascii=False,
                                                  separators=(",", ":")).encode())

weights = verified("model.safetensors",
    "f95ffde02ad06f63ae38eb9d400038cd5ccaf8411ec3cb650c6025113f96cbb8")
offset = 8 + int.from_bytes(weights[:8], "little")
matrix = np.frombuffer(weights[offset:], dtype="<f4").reshape(len(ordered), 64)
# Preserve the relative importance of tokens when pooling wordpieces.
scales = np.abs(matrix).max(axis=1, keepdims=True) / 127
quantized = np.rint(matrix / np.where(scales == 0, 1, scales)).astype("i1")
(target / "potion-v1.bin").write_bytes(scales.astype("<f4").tobytes() + quantized.tobytes())
