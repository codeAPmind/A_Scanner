import time
import functools
import tushare as ts


def with_retry(max_retries: int = 3, sleep_sec: float = 1.0):
    """Tushare 限频时自动重试，指数退避。"""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            for i in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if i < max_retries - 1:
                        wait = sleep_sec * (i + 1)
                        print(f"  重试 {i+1}/{max_retries}（{wait:.1f}s）: {e}")
                        time.sleep(wait)
                    else:
                        raise
        return wrapper
    return decorator


class TushareClient:
    def __init__(self, token: str):
        ts.set_token(token)
        self.pro = ts.pro_api()

    @with_retry()
    def query(self, api_name: str, **kwargs):
        return self.pro.query(api_name, **kwargs)
