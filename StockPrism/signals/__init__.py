from StockPrism.signals.models import (
    TechnicalSignalResponse,
    TechnicalSignalEnum,
    SignalTypeEnum,
    IndicatorValues,
    DataQuality,
)

__all__ = [
    "TechnicalSignalResponse",
    "TechnicalSignalEnum",
    "SignalTypeEnum",
    "IndicatorValues",
    "DataQuality",
    "calculate_sma",
    "calculate_ema",
    "calculate_rsi",
    "calculate_macd",
    "calculate_atr",
    "calculate_volume_metrics",
    "evaluate_rules",
    "analyze_stock_signals",
    "prepare_ohlcv_dataframe",
]

_LAZY_EXPORTS = {
    "calculate_sma": ("StockPrism.signals.indicators", "calculate_sma"),
    "calculate_ema": ("StockPrism.signals.indicators", "calculate_ema"),
    "calculate_rsi": ("StockPrism.signals.indicators", "calculate_rsi"),
    "calculate_macd": ("StockPrism.signals.indicators", "calculate_macd"),
    "calculate_atr": ("StockPrism.signals.indicators", "calculate_atr"),
    "calculate_volume_metrics": ("StockPrism.signals.indicators", "calculate_volume_metrics"),
    "evaluate_rules": ("StockPrism.signals.rules", "evaluate_rules"),
    "analyze_stock_signals": ("StockPrism.signals.engine", "analyze_stock_signals"),
    "prepare_ohlcv_dataframe": ("StockPrism.signals.engine", "prepare_ohlcv_dataframe"),
}


def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        import importlib
        mod_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(mod_path)
        val = getattr(module, attr_name)
        globals()[name] = val
        return val
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

