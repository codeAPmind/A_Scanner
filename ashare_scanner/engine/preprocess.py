import pandas as pd
import numpy as np
from typing import Optional


def calc_kline_features(df: Optional[pd.DataFrame]) -> dict:
    """
    从 65 日前复权 K 线计算衍生特征。
    Tushare daily 接口不提供 52 周高低点，需从 K 线自行计算。
    """
    if df is None or len(df) < 20:
        return {}

    close  = df['close']
    volume = df['vol']    # Tushare 用 vol（手），区别于 volume

    # ── 52 周高低点（65 日 K 线近似，可扩展到 250 日）
    high_52w = float(df['high'].max())
    low_52w  = float(df['low'].min())

    # ── 底部缩量比例：近 15 日中量 < MA60×0.5 的天数占比
    if len(df) >= 60:
        vol_ma60 = volume.rolling(60, min_periods=30).mean()
    else:
        vol_ma60 = volume.expanding(min_periods=10).mean()
    base_vol = float(vol_ma60.iloc[-1]) if pd.notna(vol_ma60.iloc[-1]) else 0
    recent_vol = volume.tail(15)
    contraction_ratio = (
        float((recent_vol < base_vol * 0.5).mean()) if base_vol > 0 else 0.0
    )

    # ── 均线多头排列（pro_bar 已带 ma5/ma10/ma20 列）
    def _get_ma(col: str, window: int) -> float:
        if col in df.columns and pd.notna(df[col].iloc[-1]):
            return float(df[col].iloc[-1])
        return float(close.rolling(window, min_periods=window // 2).mean().iloc[-1])

    ma5  = _get_ma('ma5',  5)
    ma10 = _get_ma('ma10', 10)
    ma20 = _get_ma('ma20', 20)
    ma_bullish = bool(
        not any(map(pd.isna, [ma5, ma10, ma20]))
        and ma5 > ma10 > ma20
    )

    # ── 近 5 日涨停次数（A 股特有信号）
    limit_up_count = 0
    if 'pct_chg' in df.columns:
        recent5 = df['pct_chg'].tail(5)
        limit_up_count = int((recent5 >= 9.9).sum())

    # ── 前期最高点到底部的回撤（用全 65 日数据估算）
    rolling_high = df['high'].expanding().max()
    drawdown_series = (rolling_high - df['low']) / rolling_high.replace(0, float('nan'))
    max_drawdown = float(drawdown_series.max()) if not drawdown_series.empty else 0.0

    return {
        "high_52w":          high_52w,
        "low_52w":           low_52w,
        "contraction_ratio": round(contraction_ratio, 3),
        "ma_bullish":        ma_bullish,
        "limit_up_count_5d": limit_up_count,
        "max_drawdown":      round(max_drawdown, 3),
    }
