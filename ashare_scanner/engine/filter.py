from typing import List


def sort_and_trim(results: List[dict], max_results: int) -> List[dict]:
    """
    排序规则：涨停板优先 > 得分 > 新信号。
    截取前 max_results 条。
    """
    results = sorted(
        results,
        key=lambda x: (
            int(x.get('is_limit_up', False)),
            x.get('score', 0),
            int(x.get('is_new', False)),
        ),
        reverse=True,
    )
    return results[:max_results]
