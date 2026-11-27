"""
JKJ AI Trader — Approved Multi-Index Configuration

Single source of truth for index identity and spot mapping.
Fail closed: anything not listed here is unsupported.
"""

INDEX_CONFIG = {
    "NIFTY": {
        "exchange": "NFO",
        "spot_key": "NSE:NIFTY 50",
    },
    "BANKNIFTY": {
        "exchange": "NFO",
        "spot_key": "NSE:NIFTY BANK",
    },
    "FINNIFTY": {
        "exchange": "NFO",
        "spot_key": "NSE:NIFTY FIN SERVICE",
    },
    "SENSEX": {
        "exchange": "BFO",
        "spot_key": "BSE:SENSEX",
    },
}


def get_index_config(underlying):
    """Return approved configuration or None."""
    if not isinstance(underlying, str):
        return None

    return INDEX_CONFIG.get(underlying.strip().upper())


def is_supported_underlying(underlying):
    """Fail-closed supported-index check."""
    return get_index_config(underlying) is not None


def expected_exchange(underlying):
    config = get_index_config(underlying)
    return config["exchange"] if config else None


def spot_key(underlying):
    config = get_index_config(underlying)
    return config["spot_key"] if config else None
