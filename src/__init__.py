"""Class recording quality analyser.

Pipeline: ingest → features → deterministic rubric → constrained LLM judge → report.
See PLAN.md for the architecture and DECISIONS.md for why each choice was made.
"""

__version__ = "0.1.0"
