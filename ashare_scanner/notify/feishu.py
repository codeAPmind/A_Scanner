import asyncio
import aiohttp
import json
from typing import List


# 飞书卡片颜色：按阶段映射
_STAGE_COLOR = {
    "LIMIT_REVERSAL": "red",
    "LIMIT_UP":       "red",
    "MARKUP":         "orange",
    "REVERSAL":       "orange",
    "LATE_WASHOUT":   "yellow",
    "WASHOUT":        "grey",
    "ERROR":          "grey",
}

_BOARD_ZH = {
    "MAIN": "主板",
    "STAR": "科创板",
    "GEM":  "创业板",
    "BSE":  "北交所",
}


def _signal_lines(signals: list) -> str:
    return "\n".join(f"{icon} **{label}**：{desc}" for icon, label, desc in signals)


def _summary_card(results: List[dict], scan_date: str, total: int) -> dict:
    """汇总卡片：所有候选股一览。"""
    limit_up_count = sum(1 for r in results if r.get('is_limit_up'))
    rows = []
    for r in results:
        new_tag  = " 🆕" if r.get('is_new') else ""
        limit_tag = " 🔒涨停" if r.get('is_limit_up') else ""
        rows.append(
            f"**{r['name']}**（{r['ts_code']}）{new_tag}{limit_tag}  "
            f"得分 **{r['score']}**  {r['stage']}  "
            f"{r.get('pct_chg_str','?')}  量比 {r.get('vol_ratio',0):.2f}"
        )
    body = "\n".join(rows)

    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": f"📊 A股扫描汇总 {scan_date}  共 {len(results)} 只候选（涨停 {limit_up_count} 只）",
                },
                "template": "blue",
            },
            "elements": [
                {
                    "tag": "markdown",
                    "content": (
                        f"扫描范围：**{total}** 只 A 股  |  "
                        f"候选：**{len(results)}** 只  |  "
                        f"涨停：**{limit_up_count}** 只\n\n"
                        + body
                    ),
                }
            ],
        },
    }


def _detail_card(r: dict) -> dict:
    """单股详情卡片。"""
    board_zh    = _BOARD_ZH.get(r.get('board', 'MAIN'), r.get('board', ''))
    color       = _STAGE_COLOR.get(r.get('stage_en', ''), 'grey')
    new_tag     = " 🆕新信号" if r.get('is_new') else ""
    limit_tag   = " 【涨停板】" if r.get('is_limit_up') else ""
    risk_text   = ("\n".join(r.get('risk_flags', [])) or "无明显风险提示")
    signals_text = _signal_lines(r.get('signals', []))
    ai_text     = r.get('ai_analysis', '（AI分析未启用）')

    content = (
        f"**{board_zh}  {r.get('industry','?')}**{new_tag}{limit_tag}\n\n"
        f"今日涨幅 **{r.get('pct_chg_str','?')}**  |  "
        f"量比 **{r.get('vol_ratio',0):.2f}**  |  "
        f"换手 **{r.get('turnover',0):.2f}%**\n"
        f"流通市值 **{r.get('circ_mv_yi', r.get('circ_mv', 0)):.1f} 亿**  |  "
        f"52W 区间 {r.get('low_52w',0):.2f} ~ {r.get('high_52w',0):.2f}\n\n"
        f"**得分信号**\n{signals_text}\n\n"
        f"**风险提示**\n{risk_text}\n\n"
        f"**AI 分析**\n{ai_text}"
    )

    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": (
                        f"{r['name']}（{r['ts_code']}）  "
                        f"{r.get('stage','?')}  {r['score']}分"
                    ),
                },
                "template": color,
            },
            "elements": [{"tag": "markdown", "content": content}],
        },
    }


async def _post(session: aiohttp.ClientSession, url: str, payload: dict) -> bool:
    try:
        async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            body = await resp.json()
            if body.get('code') != 0:
                print(f"  飞书推送异常: {body}")
                return False
            return True
    except Exception as e:
        print(f"  飞书推送失败: {e}")
        return False


async def push_results(
    results: List[dict],
    scan_date: str,
    total_stocks: int,
    webhook_summary: str,
    webhook_detail: str,
    detail_interval: float = 12.0,
):
    """
    先推汇总卡片，再逐只推详情卡片（间隔 12s 防限流）。
    """
    async with aiohttp.ClientSession() as session:
        # 汇总
        summary_payload = _summary_card(results, scan_date, total_stocks)
        ok = await _post(session, webhook_summary, summary_payload)
        print(f"  飞书汇总推送：{'✅' if ok else '❌'}")

        # 详情
        for i, r in enumerate(results):
            if i > 0:
                await asyncio.sleep(detail_interval)
            detail_payload = _detail_card(r)
            ok = await _post(session, webhook_detail, detail_payload)
            print(f"  详情 {r['name']}（{r['ts_code']}）：{'✅' if ok else '❌'}")
