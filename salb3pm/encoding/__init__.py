from __future__ import annotations


def make_encoding(inst, kind: str = "direct", amo: str = "seqcounter"):
    if kind == "direct":
        from .direct import DirectEncoding
        return DirectEncoding(inst, amo=amo)
    if kind == "order":
        from .order import OrderEncoding
        return OrderEncoding(inst)
    raise ValueError(f"unknown encoding: {kind}")
