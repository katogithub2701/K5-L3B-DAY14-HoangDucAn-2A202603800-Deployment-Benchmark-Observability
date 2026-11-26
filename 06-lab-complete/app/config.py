"""
Config — 12-Factor: mọi cấu hình đọc từ biến môi trường.
"""
import os
from dataclasses import dataclass, field


def _get_float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return float(raw)


def _get_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


def _resolve_budget() -> float:
    if os.getenv("DAILY_BUDGET_USD"):
        return float(os.getenv("DAILY_BUDGET_USD", "1.0"))
    if os.getenv("MONTHLY_BUDGET_USD"):
        return float(os.getenv("MONTHLY_BUDGET_USD", "10.0"))
    return 1.0


@dataclass
class Settings:
    port: int = field(default_factory=lambda: _get_int_env("PORT", 8000))
    environment: str = field(default_factory=lambda: os.getenv("ENVIRONMENT", "development"))
    agent_api_key: str = field(default_factory=lambda: os.getenv("AGENT_API_KEY", ""))
    redis_url: str = field(default_factory=lambda: os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    rate_limit_per_minute: int = field(default_factory=lambda: _get_int_env("RATE_LIMIT_PER_MINUTE", 10))
    daily_budget_usd: float = field(default_factory=_resolve_budget)
    monthly_budget_usd: float = field(default_factory=lambda: _get_float_env("MONTHLY_BUDGET_USD", 10.0))


settings = Settings()
