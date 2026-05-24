import pandas as pd
from datetime import datetime, timedelta


def classify_board(ts_code: str) -> str:
    """根据股票代码判断所属板块，用于差异化参数。"""
    code = ts_code.split('.')[0]
    if code.startswith('688'):
        return 'STAR'   # 科创板，涨跌停 ±20%
    if ts_code.endswith('.SZ') and code.startswith('3'):
        return 'GEM'    # 创业板，涨跌停 ±20%
    if ts_code.endswith('.BJ'):
        return 'BSE'    # 北交所，涨跌停 ±30%
    return 'MAIN'       # 主板，涨跌停 ±10%


def get_ashare_universe(client) -> pd.DataFrame:
    """
    一次请求获取 A 股全量列表，过滤 ST / 次新股。
    返回含 ts_code, name, industry, list_date, market, board 的 DataFrame。
    """
    df = client.query(
        'stock_basic',
        exchange='',
        list_status='L',
        fields='ts_code,name,industry,list_date,market',
    )
    print(f"  原始列表：{len(df)} 只")

    # 过滤 ST / *ST
    st_mask = df['name'].str.contains('ST', na=False)
    print(f"  过滤 ST：{st_mask.sum()} 只")
    df = df[~st_mask]

    # 过滤次新股（上市不足约 3 个月，按 90 自然日估算 60 交易日）
    cutoff = (datetime.today() - timedelta(days=90)).strftime('%Y%m%d')
    new_mask = df['list_date'] > cutoff
    print(f"  过滤次新股：{new_mask.sum()} 只")
    df = df[~new_mask]

    # 板块分类
    df = df.copy()
    df['board'] = df['ts_code'].apply(classify_board)

    board_counts = df['board'].value_counts().to_dict()
    print(f"  有效标的：{len(df)} 只  {board_counts}")
    return df.reset_index(drop=True)
