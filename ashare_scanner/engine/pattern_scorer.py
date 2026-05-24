def score_pattern(snap: dict, kfeat: dict, cfg: dict) -> dict:
    """
    五维打分 + A 股特有加分项。

    snap:  daily + daily_basic + stk_limit 合并后的行（dict）
    kfeat: calc_kline_features 的衍生特征
    cfg:   FILTER_CONFIG

    返回 dict：score, stage, stage_en, signals, risk_flags
    """
    score:      int   = 0
    signals:    list  = []
    risk_flags: list  = []

    # ── snap 字段（Tushare 字段名）
    pct_chg     = snap.get('pct_chg', 0)
    vol_ratio   = snap.get('volume_ratio', 1)
    turnover    = snap.get('turnover_rate', 0)
    is_limit_up = snap.get('is_limit_up', False)
    circ_mv     = snap.get('circ_mv_yi', 0)
    board       = snap.get('board', 'MAIN')

    # ── kfeat 字段
    high_52w    = kfeat.get('high_52w', 0)
    low_52w     = kfeat.get('low_52w', 0)
    close_today = snap.get('close', 0)
    contraction = kfeat.get('contraction_ratio', 0)
    ma_bullish  = kfeat.get('ma_bullish', False)
    limit_up_5d = kfeat.get('limit_up_count_5d', 0)

    if high_52w <= 0:
        return {
            "score": 0, "stage": "数据异常", "stage_en": "ERROR",
            "signals": [], "risk_flags": [],
        }

    decline  = (high_52w - low_52w) / high_52w
    near_high = close_today / high_52w if high_52w > 0 else 0

    # ════════════════════════════════
    # 维度 1：前期回撤深度（20分）
    # ════════════════════════════════
    min_decline = 0.30 if board in ('STAR', 'GEM', 'BSE') else 0.40
    if decline > 0.55:
        score += 20
        signals.append(("✅", "深度洗盘", f"回撤 {decline:.0%}，筹码清洗充分"))
    elif decline > min_decline:
        score += 14
        signals.append(("✅", "充分回撤", f"回撤 {decline:.0%}"))
    elif decline > 0.20:
        score += 7
        signals.append(("⚠️", "回撤偏浅", f"回撤 {decline:.0%}"))
    else:
        signals.append(("❌", "回撤不足", f"回撤 {decline:.0%}"))

    # ════════════════════════════════
    # 维度 2：量比（30分，最关键）
    # A 股缩量阈值更低（<0.6），整体量比基数比港股高
    # ════════════════════════════════
    if vol_ratio < 0.6:
        score += 30
        signals.append(("✅", "极度缩量突破 [最强]", f"量比 {vol_ratio:.2f}，浮筹已清"))
    elif vol_ratio < 1.0:
        score += 22
        signals.append(("✅", "缩量突破", f"量比 {vol_ratio:.2f}，筹码锁定好"))
    elif vol_ratio < 1.5:
        score += 14
        signals.append(("✅", "温和放量", f"量比 {vol_ratio:.2f}，正常启动"))
    elif vol_ratio < 3.0:
        score += 6
        signals.append(("⚠️", "放量偏大", f"量比 {vol_ratio:.2f}，关注抛压"))
    else:
        risk_flags.append(f"⚠ 量比 {vol_ratio:.1f} 过大，警惕出货")

    # ════════════════════════════════
    # 维度 3：今日涨幅（25分）—— A 股特有涨停优先
    # ════════════════════════════════
    if is_limit_up:
        score += 25
        signals.append(("✅", "涨停板 [最强信号]", f"+{pct_chg:.1f}%，主力强势封板"))
    elif pct_chg > 7:
        score += 18
        signals.append(("✅", "大阳线突破", f"+{pct_chg:.1f}%"))
    elif pct_chg > 5:
        score += 12
        signals.append(("✅", "有效突破", f"+{pct_chg:.1f}%"))
    elif pct_chg > 3:
        score += 6
        signals.append(("⚠️", "涨幅偏小", f"+{pct_chg:.1f}%"))
    else:
        signals.append(("❌", "涨幅不足", f"+{pct_chg:.1f}%"))

    # ════════════════════════════════
    # 维度 4：突破前高位置（15分）
    # ════════════════════════════════
    if near_high > 0.98:
        score += 15
        signals.append(("✅", "突破/创新高", f"当前={near_high:.0%}前高，上方无压"))
    elif near_high > 0.90:
        score += 10
        signals.append(("✅", "接近前高", f"当前={near_high:.0%}前高"))
    elif near_high > 0.75:
        score += 5
        signals.append(("⚠️", "距前高尚远", f"当前={near_high:.0%}前高"))
    else:
        signals.append(("❌", "远离前高", f"当前={near_high:.0%}前高"))

    # ════════════════════════════════
    # 维度 5：换手率（10分）—— A 股阈值比港股略宽
    # ════════════════════════════════
    if turnover < 3.0:
        score += 10
        signals.append(("✅", "低换手，筹码稳", f"换手 {turnover:.2f}%"))
    elif turnover < 8.0:
        score += 6
        signals.append(("✅", "换手适中", f"换手 {turnover:.2f}%"))
    elif turnover < 15.0:
        score += 2
        signals.append(("⚠️", "换手偏高", f"换手 {turnover:.2f}%"))
    else:
        risk_flags.append(f"⚠ 换手 {turnover:.1f}% 过高，警惕出货")

    # ════════════════════════════════
    # 加分项（不计入 100 分上限前先加）
    # ════════════════════════════════

    # 均线多头排列 +5
    if ma_bullish:
        score += 5
        signals.append(("✅", "均线多头排列", "5日>10日>20日"))

    # 底部深度缩量 +5
    if contraction > 0.7:
        score += 5
        signals.append(("✅", "底部深度缩量",
                         f"近15日 {contraction:.0%} 时间量<60日均量×0.5"))

    # 近5日连续涨停（A 股特有）
    if limit_up_5d >= 2:
        score += 5
        signals.append(("✅", "近5日连续涨停", f"{limit_up_5d}次涨停，主力强势控盘"))
    elif limit_up_5d == 1:
        score += 3
        signals.append(("✅", "近5日有涨停", "强势信号"))

    score = min(100, score)

    # ════════════════════════════════
    # 阶段判断（A 股版）
    # ════════════════════════════════
    if is_limit_up and vol_ratio < 1.5 and near_high > 0.90:
        stage, stage_en = "涨停反转 🔒", "LIMIT_REVERSAL"
    elif is_limit_up:
        stage, stage_en = "涨停拉升 📈", "LIMIT_UP"
    elif pct_chg > 7 and near_high > 0.90:
        stage, stage_en = "主升浪启动 🚀", "MARKUP"
    elif pct_chg > 5:
        stage, stage_en = "反转启动 ⚡", "REVERSAL"
    elif pct_chg > 3:
        stage, stage_en = "洗盘末期 ⏳", "LATE_WASHOUT"
    else:
        stage, stage_en = "洗盘整理 😴", "WASHOUT"

    return {
        "score":      score,
        "stage":      stage,
        "stage_en":   stage_en,
        "signals":    signals,
        "risk_flags": risk_flags,
    }
