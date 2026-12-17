"""Encoder entry point: encode(data) -> compressed bytes."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hujicomp.container import compress


def encode(data: bytes) -> bytes:
    return compress(bytes(data))
