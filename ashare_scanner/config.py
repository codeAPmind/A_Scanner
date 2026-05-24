import os
import pathlib

from dotenv import load_dotenv

_HERE = pathlib.Path(__file__).parent
load_dotenv(_HERE / ".env")


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(
            f"缺少环境变量 {name}，请复制 .env.example 为 .env 并填写对应值。"
        )
    return value


# ── Tushare
TUSHARE_TOKEN = _require_env("TUSHARE_TOKEN")

# ── 飞书 Webhook（汇总和详情共用同一个 Hook，可分别覆盖）
_FEISHU_HOOK = _require_env("FEISHU_WEBHOOK")
FEISHU_WEBHOOK_SUMMARY = os.getenv("FEISHU_WEBHOOK_SUMMARY", _FEISHU_HOOK).strip() or _FEISHU_HOOK
FEISHU_WEBHOOK_DETAIL = os.getenv("FEISHU_WEBHOOK_DETAIL", _FEISHU_HOOK).strip() or _FEISHU_HOOK

# ── 初筛条件
FILTER_CONFIG = {
    "min_pct_chg":      5.0,   # 非涨停时的涨幅门槛（%）
    "max_volume_ratio": 4.0,   # 量比上限
    "min_circ_mv_yi":   5.0,   # 最低流通市值（亿元）
    "min_score":        60,    # 打分下限
    "max_results":      15,    # 每日最多推送数
}

# ── AI 配置
AI_CONFIG = {
    "enable_ai":   True,
    "model":       "claude-sonnet-4-5",
    "max_tokens":  600,
    "concurrency": 3,
}

# ── SQLite 路径（相对于 ashare_scanner/ 运行目录）
_STORE = _HERE / "store"
_STORE.mkdir(exist_ok=True)

DB_PATH        = str(_STORE / "signals.db")
KLINE_CACHE_DB = str(_STORE / "kline_cache.db")
