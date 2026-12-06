"""Canonical fingerprints of ordered exact candle and funding inputs."""

import hashlib
from collections.abc import Sequence

from guardrails.models import Candle, FundingRate


def fingerprint(bars: Sequence[Candle], funding: Sequence[FundingRate]) -> str:
    digest = hashlib.sha256()
    for label, records in ((b"candle\n", bars), (b"funding\n", funding)):
        digest.update(label)
        for record in records:
            digest.update(record.model_dump_json().encode("utf-8"))
            digest.update(b"\n")
    return digest.hexdigest()
