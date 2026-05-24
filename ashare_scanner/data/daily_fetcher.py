import time
import pandas as pd

# ── Tushare 接口字段说明
# daily:        ts_code, trade_date, open, high, low, close,
#               pre_close, change, pct_chg, vol, amount
#
# daily_basic:  ts_code, trade_date, close,
#               turnover_rate, turnover_rate_f, volume_ratio,
#               pe, pe_ttm, pb, total_mv（万元）, circ_mv（万元）
#
# stk_limit:    ts_code, trade_date, pre_close, up_limit, down_limit


def fetch_daily_all(client, trade_date: str) -> pd.DataFrame:
    """
    3 次请求拿全量 A 股当日所需字段，按 ts_code 合并。
    trade_date 格式：'20240522'
    """
    # ① 日线行情
    print(f"  拉取 daily（{trade_date}）...")
    df_daily = client.query(
        'daily',
        trade_date=trade_date,
        fields='ts_code,open,high,low,close,pre_close,pct_chg,vol,amount',
    )
    print(f"    daily: {len(df_daily)} 条")

    # ② 每日指标（量比/换手/市值/估值）
    time.sleep(0.3)
    print("  拉取 daily_basic...")
    df_basic = client.query(
        'daily_basic',
        trade_date=trade_date,
        fields='ts_code,turnover_rate,turnover_rate_f,volume_ratio,pe_ttm,pb,total_mv,circ_mv',
    )
    print(f"    daily_basic: {len(df_basic)} 条")

    # ③ 涨跌停价格
    time.sleep(0.3)
    print("  拉取 stk_limit...")
    df_limit = client.query(
        'stk_limit',
        trade_date=trade_date,
        fields='ts_code,up_limit,down_limit',
    )
    print(f"    stk_limit: {len(df_limit)} 条")

    # 合并
    df = df_daily.merge(df_basic, on='ts_code', how='left')
    df = df.merge(df_limit, on='ts_code', how='left')

    # 涨停判断：收盘价 >= 涨停价（留浮点余量 0.1%）
    df['is_limit_up'] = (
        df['close'].notna() &
        df['up_limit'].notna() &
        (df['close'] >= df['up_limit'] * 0.999)
    )

    # 振幅
    df['amplitude'] = (df['high'] - df['low']) / df['pre_close'].replace(0, float('nan')) * 100

    # 市值单位：万元 → 亿元
    df['circ_mv_yi'] = df['circ_mv'] / 10_000
    df['total_mv_yi'] = df['total_mv'] / 10_000

    print(f"  全量合并：{len(df)} 只，涨停 {df['is_limit_up'].sum()} 只")
    return df


def initial_filter(
    df: pd.DataFrame,
    universe: pd.DataFrame,
    cfg: dict,
) -> pd.DataFrame:
    """
    合并股票列表（board/industry/name）后做初筛。
    """
    df = df.merge(
        universe[['ts_code', 'name', 'industry', 'board', 'list_date']],
        on='ts_code',
        how='inner',
    )

    # 流通市值下限
    df = df[df['circ_mv_yi'] >= cfg['min_circ_mv_yi']]

    # 涨幅门槛：涨停 OR 涨幅 >= 阈值
    df = df[df['is_limit_up'] | (df['pct_chg'] >= cfg['min_pct_chg'])]

    # 量比：排除缺失/零值，且不超过上限
    df = df[df['volume_ratio'].notna() & (df['volume_ratio'] > 0)]
    df = df[df['volume_ratio'] <= cfg['max_volume_ratio']]

    print(f"  初筛候选：{len(df)} 只（涨停 {df['is_limit_up'].sum()} 只）")
    return df.reset_index(drop=True)
