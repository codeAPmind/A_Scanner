"""
A股主力操盘形态识别系统 — 主入口
参考框架：《龙头主力操盘术》孙乾  异动→洗盘→反转→拉升
"""

import asyncio
from datetime import datetime
from typing import Optional, List, Dict

from config import TUSHARE_TOKEN, FEISHU_WEBHOOK_SUMMARY, FEISHU_WEBHOOK_DETAIL
from config import FILTER_CONFIG, AI_CONFIG, DB_PATH, KLINE_CACHE_DB

from data.tushare_client import TushareClient
from data.stock_universe  import get_ashare_universe
from data.daily_fetcher   import fetch_daily_all, initial_filter
from data.kline_fetcher   import fetch_klines_for_candidates
from data.kline_cache     import KlineCache
from engine.preprocess    import calc_kline_features
from engine.pattern_scorer import score_pattern
from engine.filter        import sort_and_trim
from ai.claude_analyzer   import analyze_batch
from notify.feishu        import push_results
from store.signal_db      import SignalDB


async def run_full_scan(trade_date: Optional[str] = None):
    now        = datetime.now()
    scan_date  = now.strftime("%Y-%m-%d")
    trade_date = trade_date or now.strftime("%Y%m%d")

    print(f"\n{'='*55}")
    print(f"A股扫描开始：{scan_date}  {now.strftime('%H:%M:%S')}")
    print(f"{'='*55}")

    client = TushareClient(TUSHARE_TOKEN)
    cache  = KlineCache(KLINE_CACHE_DB)
    db     = SignalDB(DB_PATH)

    # ── Step 1: 全量股票列表
    print("\n[Step 1] 拉取全量 A 股列表...")
    universe = get_ashare_universe(client)

    # ── Step 2: 全量当日数据（3次请求）
    print("\n[Step 2] 拉取全量当日行情...")
    daily_df = fetch_daily_all(client, trade_date)

    if daily_df.empty:
        print("  当日无行情数据（非交易日或 trade_date 有误），退出。")
        return

    # ── Step 3: 初筛
    print("\n[Step 3] 初筛...")
    cand_df = initial_filter(daily_df, universe, FILTER_CONFIG)

    if cand_df.empty:
        print("  初筛无候选股，今日不推送。")
        return

    candidate_codes = cand_df['ts_code'].tolist()

    # ── Step 4: 历史K线精筛
    print(f"\n[Step 4] 拉取历史K线（{len(candidate_codes)} 只候选）...")
    kline_map = fetch_klines_for_candidates(client, candidate_codes, cache)

    # 打分
    results = []
    for _, row in cand_df.iterrows():
        code  = row['ts_code']
        kfeat = calc_kline_features(kline_map.get(code))

        snap = row.to_dict()
        # Tushare daily 无 52W 字段，从 K 线注入
        snap['high_52w'] = kfeat.get('high_52w', row.get('high', 0))
        snap['low_52w']  = kfeat.get('low_52w',  row.get('low', 0))

        pat = score_pattern(snap, kfeat, FILTER_CONFIG)

        if pat['score'] < FILTER_CONFIG['min_score']:
            continue

        high_52w    = kfeat.get('high_52w', 1) or 1
        close_today = row.get('close', 0)

        r = {
            "ts_code":     code,
            "name":        row.get('name', code),
            "industry":    row.get('industry', '未知'),
            "board":       row.get('board', 'MAIN'),
            "pct_chg":     row.get('pct_chg', 0),
            "pct_chg_str": f"+{row.get('pct_chg', 0):.1f}%",
            "is_limit_up": bool(row.get('is_limit_up', False)),
            "vol_ratio":   row.get('volume_ratio', 0),
            "turnover":    row.get('turnover_rate', 0),
            "close":       close_today,
            "low_today":   row.get('low', 0),
            "high_52w":    high_52w,
            "low_52w":     kfeat.get('low_52w', 0),
            "near_high":   close_today / high_52w,
            "contraction": kfeat.get('contraction_ratio', 0),
            "circ_mv_yi":  row.get('circ_mv_yi', 0),
            "is_new":      db.is_new_signal(code),
            **pat,
        }
        results.append(r)

    # 排序截取
    results = sort_and_trim(results, FILTER_CONFIG['max_results'])
    print(f"\n[打分] 最终候选：{len(results)} 只")

    if not results:
        print("  无高质量信号，今日不推送。")
        return

    # ── Step 5: AI 分析
    if AI_CONFIG['enable_ai']:
        print(f"\n[Step 5] Claude AI 分析...")
        results = await analyze_batch(
            results,
            model=AI_CONFIG['model'],
            max_tokens=AI_CONFIG['max_tokens'],
            concurrency=AI_CONFIG['concurrency'],
        )

    # ── Step 6: 飞书推送
    print(f"\n[Step 6] 飞书推送...")
    await push_results(
        results, scan_date, len(universe),
        FEISHU_WEBHOOK_SUMMARY, FEISHU_WEBHOOK_DETAIL,
    )

    # ── Step 7: 持久化
    print(f"\n[Step 7] 持久化...")
    db.save(results, scan_date)
    cache.cleanup()

    print(f"\n{'='*55}")
    print(f"扫描完成 {datetime.now().strftime('%H:%M:%S')} | 推送 {len(results)} 只")
    print(f"{'='*55}\n")


if __name__ == "__main__":
    import sys
    # 支持命令行传入 trade_date，如：python run_scan.py 20240522
    td = sys.argv[1] if len(sys.argv) > 1 else None
    asyncio.run(run_full_scan(trade_date=td))
