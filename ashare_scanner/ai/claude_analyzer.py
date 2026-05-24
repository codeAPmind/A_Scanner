import asyncio
import anthropic
from typing import List

_PROMPT_TEMPLATE = """\
你是专注A股主力资金的分析师，擅长识别主力操盘节点与事件驱动逻辑。

## 股票数据
- 标的：{name}（{ts_code}）  板块：{board}  行业：{industry}
- 今日涨幅：{pct_chg_str}  {limit_tag}
- 量比：{vol_ratio:.2f}  换手率：{turnover:.2f}%
- 52周区间：{low_52w:.2f} → {high_52w:.2f}，当前 {close:.2f}（{near_high:.0%} 位置）
- 底部缩量程度：{contraction:.0%} 时间处于缩量状态
- 形态得分：{score}/100  阶段：{stage}

## 分析要求（每条 ≤ 40 字，直接输出结论）

**1. 形态确认**
量比 {vol_ratio:.2f} + {action_desc} 说明什么？
主力意图判断，是反转启动还是假突破风险？

**2. 事件驱动（最重要）**
结合 {industry} 行业 + {board} 板块属性，近期可能有哪些：
- 政策利好 / 行业周期转折 / 龙头股联动效应
给出 2~3 个最可能的驱动方向（无需确认是否真实发生）。

**3. 操作节奏**
- 确定性评级：高/中/低
- 止损参考：跌破今日低点（{low_today:.2f}）止损
- 短期目标：前高 {high_52w:.2f}；若已突破前高则给出下一压力位
- 次日开盘策略：高开追还是回调等待？

格式：直接按三个加粗标题输出，不要废话。
"""


def _build_prompt(r: dict) -> str:
    limit_tag    = "【涨停板】" if r.get('is_limit_up') else ""
    action_desc  = "涨停板" if r.get('is_limit_up') else f"+{r.get('pct_chg', 0):.1f}%"
    return _PROMPT_TEMPLATE.format(
        name         = r.get('name', r['ts_code']),
        ts_code      = r['ts_code'],
        board        = r.get('board', 'MAIN'),
        industry     = r.get('industry', '未知'),
        pct_chg_str  = r.get('pct_chg_str', ''),
        limit_tag    = limit_tag,
        vol_ratio    = r.get('vol_ratio', 0),
        turnover     = r.get('turnover', 0),
        low_52w      = r.get('low_52w', 0),
        high_52w     = r.get('high_52w', 0),
        close        = r.get('close', 0),
        near_high    = r.get('near_high', 0),
        contraction  = r.get('contraction', 0),
        score        = r.get('score', 0),
        stage        = r.get('stage', ''),
        action_desc  = action_desc,
        low_today    = r.get('low_today', 0),
    )


async def _analyze_one(
    client: anthropic.AsyncAnthropic,
    r: dict,
    model: str,
    max_tokens: int,
    sem: asyncio.Semaphore,
) -> dict:
    async with sem:
        try:
            prompt = _build_prompt(r)
            response = await client.messages.create(
                model=model,
                max_tokens=max_tokens,
                messages=[{"role": "user", "content": prompt}],
            )
            r['ai_analysis'] = response.content[0].text
        except Exception as e:
            print(f"  AI 分析失败 {r['ts_code']}: {e}")
            r['ai_analysis'] = f"分析失败：{e}"
        return r


async def analyze_batch(
    results: List[dict],
    model: str = "claude-sonnet-4-5",
    max_tokens: int = 600,
    concurrency: int = 3,
) -> List[dict]:
    """并发调用 Claude API 分析候选股，并发数 = concurrency。"""
    client = anthropic.AsyncAnthropic()
    sem    = asyncio.Semaphore(concurrency)
    tasks  = [
        _analyze_one(client, r, model, max_tokens, sem)
        for r in results
    ]
    print(f"  AI 分析：{len(tasks)} 只，并发 {concurrency}...")
    return await asyncio.gather(*tasks)
