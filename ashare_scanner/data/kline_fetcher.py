import time
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict

# 120积分每分钟500次 → 每次 0.12s，取 0.15s 保守留余量（约 400次/分钟）
KLINE_SLEEP = 0.15
KLINE_DAYS = 65


def fetch_klines_for_candidates(
    client,
    codes,
    cache,
) -> Dict[str, pd.DataFrame]:
    """
    逐只拉前复权日K线（65日），命中缓存则跳过。
    pro_bar 限频宽松：120积分 500次/分钟，50只仅需约 7.5s。
    """
    end_date   = datetime.today().strftime('%Y%m%d')
    start_date = (datetime.today() - timedelta(days=100)).strftime('%Y%m%d')
    results: Dict[str, pd.DataFrame] = {}
    fetched = 0

    for i, code in enumerate(codes):
        cached = cache.get(code)
        if cached is not None:
            results[code] = cached
            continue

        try:
            df = client.pro.pro_bar(
                ts_code=code,
                adj='qfq',
                freq='D',
                start_date=start_date,
                end_date=end_date,
                ma=[5, 10, 20, 60],
            )
            if df is not None and not df.empty:
                df = df.sort_values('trade_date').reset_index(drop=True)
                df = df.tail(KLINE_DAYS)
                results[code] = df
                cache.set(code, df)
                fetched += 1
        except Exception as e:
            print(f"  K线失败 {code}: {e}")

        if i < len(codes) - 1:
            time.sleep(KLINE_SLEEP)

    print(f"  K线完成：{len(results)}/{len(codes)} 只（新拉取 {fetched} 只，命中缓存 {len(results)-fetched} 只）")
    return results
