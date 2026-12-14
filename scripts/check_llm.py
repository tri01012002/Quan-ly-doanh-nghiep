"""Check that the configured LLM answers: one small request, then prints what came back.

    .\\.venv\\Scripts\\python scripts/check_llm.py

Uses LLM_PROVIDER and its settings from .env. Costs one short request.
"""

from __future__ import annotations

import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from spa.ai.agent import AgentStep  # noqa: E402
from spa.config import settings  # noqa: E402
from spa.core.llm.provider import LLMProviderError, provider_from_settings  # noqa: E402

SYSTEM = (
    "Bạn là trợ lý ảo của một spa. Trả về đúng MỘT hành động JSON. Hành động: search_services {query}: tra bảng giá; "
    "reply với message: trả lời khách."
)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"LLM_PROVIDER={settings.LLM_PROVIDER}")
    try:
        llm = provider_from_settings(settings)
    except LLMProviderError as exc:
        print(f"Chưa cấu hình đúng: {exc}")
        return 1
    if llm is None:
        print("LLM_PROVIDER=none: AI tắt, nhân viên trả lời mọi tin.")
        return 1
    print(f"model={getattr(llm, 'model', '?')}")
    started = perf_counter()
    try:
        step = llm.generate_structured(SYSTEM, "Khách: Chăm sóc da mặt bên mình giá bao nhiêu vậy?", AgentStep)
    except LLMProviderError as exc:
        print(f"LỖI sau {perf_counter() - started:.1f}s: {type(exc).__name__}: {exc}")
        return 1
    print(f"OK sau {perf_counter() - started:.1f}s: action={step.action} arguments={step.arguments.given()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
