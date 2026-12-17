"""Decoder entry point: decode(encoded) -> original bytes."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hujicomp.container import decompress


def decode(encoded: bytes) -> bytes:
    return decompress(bytes(encoded))
