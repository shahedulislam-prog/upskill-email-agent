"""Thin CLI entrypoint for the Upskill / InSight AI Email Agent (v3.0)."""

import sys
from agent.runner import run

if __name__ == "__main__":
    sys.exit(run())
