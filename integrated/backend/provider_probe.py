"""Compatibility entry point for the Shield-gated fictional provider probe."""
import asyncio
from .voice_latency import run

if __name__ == "__main__":
    asyncio.run(run(1, False))
