"""Fail-closed YAML configuration for offline validation only."""

from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, ValidationError, field_validator
import yaml

from tradebot.domain import DecimalValue, DomainModel, MarketId, RiskPolicy, Symbol


class ConfigurationError(ValueError):
    """Public input-free error safe to print; never attach raw config."""


class Settings(DomainModel):
    mode: Literal["paper"] = "paper"
    live_enabled: Literal[False] = False
    allow_short: Literal[False] = False
    asset_class: Literal["spot"] = "spot"
    venue: Literal["paper"] = "paper"
    leverage: DecimalValue = Decimal("1")
    symbols: Annotated[tuple[Symbol, ...], Field(min_length=1, max_length=64)]
    timeframe: Literal["15m", "1h"] = "1h"
    risk: RiskPolicy = Field(default_factory=RiskPolicy)

    @field_validator("live_enabled", "allow_short", mode="before")
    @classmethod
    def require_false_bool(cls, value: object) -> bool:
        if type(value) is not bool or value is not False:
            raise ValueError("This paper-only milestone requires false")
        return False

    @field_validator("leverage")
    @classmethod
    def require_unleveraged(cls, value: Decimal) -> Decimal:
        if value != Decimal("1"):
            raise ValueError("Leverage is unsupported")
        return value

    @field_validator("symbols", mode="before")
    @classmethod
    def require_symbol_sequence(cls, value: object) -> tuple:
        if not isinstance(value, (list, tuple)):
            raise ValueError("Explicit symbol whitelist required")
        return tuple(value)

    @field_validator("symbols")
    @classmethod
    def require_unique_symbols(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)):
            raise ValueError("Whitelist contains duplicates")
        return value

    def allows_market(self, market: MarketId) -> bool:
        return (
            market.venue == self.venue
            and market.asset_class == self.asset_class
            and market.symbol in self.symbols
        )


class _ConfigLoader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise yaml.YAMLError("YAML aliases are unsupported")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            if key_node.tag != "tag:yaml.org,2002:str":
                raise yaml.YAMLError("Configuration keys must be strings; no merge keys")
            key = self.construct_object(key_node, deep=deep)
            if key in result:
                raise yaml.YAMLError("Duplicate configuration key")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def load_settings(path: Path) -> Settings:
    """Load a small UTF-8 file without exposing input in public errors."""
    try:
        with path.open("rb") as handle:
            raw = handle.read(65537)
        if len(raw) > 65536:
            raise ValueError("Configuration too large")
        data = yaml.load(raw.decode("utf-8-sig"), Loader=_ConfigLoader)
        if not isinstance(data, dict):
            raise ValueError("Configuration must be a mapping")
        return Settings.model_validate(data)
    except (OSError, UnicodeError, yaml.YAMLError, ValidationError, ValueError, RecursionError):
        raise ConfigurationError(
            "Configuration rejected: use a readable UTF-8 YAML mapping with a unique "
            "symbol whitelist, paper-only fields and valid quoted decimal limits. "
            "Unknown fields and embedded credentials are forbidden."
        ) from None
