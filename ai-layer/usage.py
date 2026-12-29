"""Observed completed Claude streams. No transcripts persisted."""

import os
from contextvars import ContextVar
from datetime import date

last = ContextVar("last_usage", default=None)
day = None
daily = 0.0


def record(usage):
    global day, daily
    if date.today() != day:
        day = date.today()
        daily = 0.0
    incoming, outgoing = usage.input_tokens, usage.output_tokens
    cost = (
        incoming * float(os.getenv("INPUT_USD_PER_MILLION", "0.10"))
        + outgoing * float(os.getenv("OUTPUT_USD_PER_MILLION", "0.50"))
    ) / 1e6
    daily += cost
    last.set(
        dict(
            input=incoming, output=outgoing, usd=round(cost, 8), day_usd=round(daily, 8)
        )
    )
