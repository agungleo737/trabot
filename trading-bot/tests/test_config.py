from decimal import Decimal
from pathlib import Path

import pytest

from tradebot.config import ConfigurationError, Settings, load_settings
from tradebot.domain import MarketId


@pytest.fixture
def config_file(tmp_path):
    def write(text):
        path = tmp_path / "paper.yaml"
        path.write_text(text, encoding="utf-8")
        return path
    return write


def test_minimal_configuration_is_offline_paper(config_file, monkeypatch):
    monkeypatch.setenv("TRADEBOT_MODE", "live")
    monkeypatch.setenv("TRADEBOT_LIVE_ENABLED", "true")
    settings = load_settings(config_file("symbols: [SIM/USDT]\n"))
    assert settings.mode == "paper"
    assert settings.live_enabled is False
    assert settings.venue == "paper"
    assert settings.leverage == Decimal("1")
    assert settings.asset_class == "spot"
    assert settings.allow_short is False
    assert settings.timeframe == "1h"


def test_whitelist_checks_both_symbol_and_venue(config_file):
    settings = load_settings(config_file("symbols: [SIM/USDT]\n"))
    assert settings.allows_market(MarketId(venue="paper", symbol="SIM/USDT"))
    assert not settings.allows_market(MarketId(venue="paper", symbol="OTHER/USDT"))
    assert not settings.allows_market(MarketId(venue="other", symbol="SIM/USDT"))


@pytest.mark.parametrize("text", [
    "mode: live\nsymbols: [SIM/USDT]",
    "live_enabled: true\nsymbols: [SIM/USDT]",
    "live_enabled: 'false'\nsymbols: [SIM/USDT]",
    "live_enabled: 0\nsymbols: [SIM/USDT]",
    "allow_short: true\nsymbols: [SIM/USDT]",
    "allow_short: 0\nsymbols: [SIM/USDT]",
    "leverage: 2\nsymbols: [SIM/USDT]",
    "leverage: true\nsymbols: [SIM/USDT]",
    "leverage: 1.0\nsymbols: [SIM/USDT]",
    "asset_class: futures\nsymbols: [SIM/USDT]",
    "venue: real-exchange\nsymbols: [SIM/USDT]",
    "timeframe: 1m\nsymbols: [SIM/USDT]",
    "mod: paper\nsymbols: [SIM/USDT]",
    "symbols: []", "symbols: SIM/USDT", "symbols: ['*']",
    "symbols: [sim/usdt]", "symbols: [SIM/USDT, SIM/USDT]",
    "symbols: [SIM/USDT:USDT]", "symbols: [SIM/SIM]",
    "symbols: [123]", "{}", "", "null", "[]", "false",
    "mode: live\nmode: paper\nsymbols: [SIM/USDT]",
    "symbols: [SIM/USDT]\nrisk:\n  max_positions: 1\n  max_positions: 2",
    "!!python/object/apply:builtins.print [unsafe]",
    "symbols: [SIM/USDT]\nrisk: {max_positions: true}",
    "symbols: [SIM/USDT]\nrisk: {max_positions: 3}",
    "symbols: [SIM/USDT]\nrisk: {max_positions: 0}",
])
def test_unsupported_or_ambiguous_config_is_rejected(config_file, text):
    with pytest.raises(ConfigurationError):
        load_settings(config_file(text))


def test_risk_limits_are_decimal_and_conservative(config_file):
    settings = load_settings(config_file("symbols: [SIM/USDT]"))
    assert settings.risk.risk_per_trade == Decimal("0.0025")
    assert settings.risk.max_asset_notional == Decimal("0.10")
    assert settings.risk.max_total_notional == Decimal("0.20")
    assert settings.risk.daily_loss_cap == Decimal("0.01")
    assert settings.risk.drawdown_limit == Decimal("0.05")
    assert settings.risk.max_positions == 2
    assert isinstance(settings.risk.risk_per_trade, Decimal)


@pytest.mark.parametrize("field,value", [
    ("risk_per_trade", "'0.0026'"), ("risk_per_trade", "0.0025"),
    ("risk_per_trade", "'-0.1'"), ("risk_per_trade", "'0'"),
    ("risk_per_trade", "'NaN'"), ("risk_per_trade", "'Infinity'"),
    ("risk_per_trade", "true"), ("max_asset_notional", "'0.11'"),
    ("max_total_notional", "'0.21'"), ("daily_loss_cap", "'0.02'"),
    ("drawdown_limit", "'0.06'"), ("unknown_limit", "'0.1'"),
])
def test_unsafe_risk_limits_fail_closed(config_file, field, value):
    with pytest.raises(ConfigurationError):
        load_settings(config_file(f"symbols: [SIM/USDT]\nrisk:\n  {field}: {value}\n"))


def test_stricter_risk_limits_are_supported(config_file):
    settings = load_settings(config_file(
        "symbols: [SIM/USDT]\nrisk:\n  risk_per_trade: '0.001'\n"
        "  max_asset_notional: '0.05'\n  max_total_notional: '0.10'\n"
        "  daily_loss_cap: '0.005'\n  drawdown_limit: '0.03'\n  max_positions: 1\n"
    ))
    assert settings.risk.risk_per_trade == Decimal("0.001")
    assert settings.risk.max_positions == 1


def test_asset_exposure_cannot_exceed_total(config_file):
    with pytest.raises(ConfigurationError):
        load_settings(config_file("symbols: [SIM/USDT]\nrisk:\n  max_total_notional: '0.05'"))


@pytest.mark.parametrize("text", [
    "api_key: PRIVATE_SENTINEL\nsymbols: [SIM/USDT]",
    "symbols: [SIM/USDT]\nrisk: {risk_per_trade: PRIVATE_SENTINEL}",
    "symbols: [PRIVATE_SENTINEL",
    "symbols: [SIM/USDT]\nPRIVATE_SENTINEL: x\nPRIVATE_SENTINEL: y",
])
def test_error_text_and_traceback_do_not_expose_input(config_file, text):
    import traceback
    with pytest.raises(ConfigurationError) as exc:
        load_settings(config_file(text))
    rendered = "".join(traceback.format_exception(exc.type, exc.value, exc.tb))
    assert "PRIVATE_SENTINEL" not in rendered
    assert "PRIVATE_SENTINEL" not in repr(exc.value)


def test_missing_file_does_not_echo_sensitive_path(tmp_path):
    with pytest.raises(ConfigurationError) as exc:
        load_settings(tmp_path / "PRIVATE_SENTINEL.yaml")
    assert "PRIVATE_SENTINEL" not in str(exc.value)


def test_invalid_encoding_is_a_safe_config_error(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(ConfigurationError):
        load_settings(path)


def test_large_config_is_rejected(config_file):
    with pytest.raises(ConfigurationError):
        load_settings(config_file("#" * 65537 + "\nsymbols: [SIM/USDT]"))


def test_validated_settings_cannot_be_mutated(config_file):
    from pydantic import ValidationError
    settings = load_settings(config_file("symbols: [SIM/USDT]"))
    with pytest.raises(ValidationError):
        settings.live_enabled = True
    with pytest.raises(ValidationError):
        settings.risk.max_positions = 20


def test_direct_settings_construction_cannot_enable_live():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        Settings(symbols=["SIM/USDT"], live_enabled=True)


def test_shipped_config_validates():
    root = Path(__file__).resolve().parents[1]
    settings = load_settings(root / "configs" / "paper.yaml")
    assert settings.symbols == ("SIM/USDT",)
    assert settings.live_enabled is False
