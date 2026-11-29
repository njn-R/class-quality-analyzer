"""Runtime configuration, read once from the environment.

Defaults are chosen so that an unconfigured checkout is *safe*, not merely
functional: ASR is off, so no audio leaves the machine until someone
deliberately turns it on.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_BASE_URL = "https://opencode.ai/zen/go/v1"
DEFAULT_MODEL = "deepseek-v4.1-flash"

_TRUE = {"1", "true", "yes", "on"}


def _flag(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in _TRUE


def _int(value: str | None, default: int, *, minimum: int = 0) -> int:
    if value is None or not value.strip():
        return default
    try:
        parsed = int(float(value))
    except ValueError:
        return default
    return max(minimum, parsed)


@dataclass(frozen=True, slots=True)
class Settings:
    """Everything the app reads from the environment.

    Held as an immutable value so a handler cannot mutate config mid-request,
    which turns a bad upload into a mystery rather than a traceback.
    """

    asr_enabled: bool = False
    elevenlabs_api_key: str | None = None
    opencode_api_key: str | None = None
    llm_base_url: str = DEFAULT_BASE_URL
    llm_model: str = DEFAULT_MODEL
    llm_reasoning_effort: str = "high"
    sample_minutes: int = 20
    max_upload_mb: int = 600
    app_password: str | None = None

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            asr_enabled=_flag(os.getenv("ASR_ENABLED")),
            elevenlabs_api_key=os.getenv("ELEVENLABS_API_KEY") or None,
            opencode_api_key=os.getenv("OPENCODE_API_KEY") or None,
            llm_base_url=os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL,
            llm_model=os.getenv("LLM_MODEL") or DEFAULT_MODEL,
            llm_reasoning_effort=os.getenv("LLM_REASONING_EFFORT") or "high",
            sample_minutes=_int(os.getenv("SAMPLE_MINUTES"), 20, minimum=1),
            max_upload_mb=_int(os.getenv("MAX_UPLOAD_MB"), 600, minimum=1),
            app_password=os.getenv("APP_PASSWORD") or None,
        )

    @property
    def asr_available(self) -> bool:
        """Both the switch and the key must be present.

        This is the single place the question "may we send audio to a third
        party?" is answered, so it cannot drift between callers.
        """
        return self.asr_enabled and bool(self.elevenlabs_api_key)

    @property
    def llm_configured(self) -> bool:
        return bool(self.opencode_api_key)

    @property
    def gate_enabled(self) -> bool:
        """True when this instance asks for a password before doing any work.

        Unset locally so a checkout stays open on localhost; set on the public
        deployment so a stranger cannot spend the judge budget.
        """
        return bool(self.app_password)

    @property
    def offline_only(self) -> bool:
        """True when a run will touch no network at all."""
        return not (self.llm_configured or self.asr_available)
