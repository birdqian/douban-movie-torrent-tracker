"""带重试/限速/反爬感知的 HTTP 客户端."""
import logging, random, time
import requests

log = logging.getLogger("dmt.http")

class RiskControlError(Exception):
    """豆瓣反爬(302->sec.douban.com / 403)."""

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

class HttpClient:
    def __init__(self, delay: float = 0.0, timeout: int = 20, max_retries: int = 3,
                 referer: str = "https://movie.douban.com/"):
        self.delay = delay
        self.timeout = timeout
        self.max_retries = max_retries
        self._session = requests.Session()
        self._session.headers.update({
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })
        if referer:
            self._session.headers["Referer"] = referer

    def reset(self) -> None:
        """丢弃当前会话(绕过会话级限流)."""
        try:
            self._session.close()
        except Exception:
            pass
        headers = dict(self._session.headers)
        self._session = requests.Session()
        self._session.headers.update(headers)

    def get(self, url: str, *, params: dict | None = None, timeout: int | None = None,
            allow_risk: bool = False) -> requests.Response:
        last_err: Exception | None = None
        for attempt in range(self.max_retries):
            if attempt and self.delay:
                time.sleep(self.delay * (1 + attempt))
            elif self.delay:
                time.sleep(self.delay + random.uniform(0, self.delay * 0.5))
            try:
                r = self._session.get(url, params=params, timeout=timeout or self.timeout)
            except requests.RequestException as e:
                last_err = e
                log.warning("GET %s failed (attempt %d): %s", url, attempt + 1, e)
                continue
            if r.status_code == 403 or (r.url.startswith("https://sec.douban.com")) or                (r.status_code in (301, 302) and "sec.douban.com" in r.headers.get("Location", "")):
                if allow_risk:
                    return r
                raise RiskControlError(f"douban risk control on {url}")
            if r.status_code >= 500:
                last_err = RuntimeError(f"HTTP {r.status_code} for {url}")
                log.warning("HTTP %d for %s (attempt %d)", r.status_code, url, attempt + 1)
                continue
            return r
        raise last_err or RuntimeError(f"get failed: {url}")

    def get_json(self, url: str, *, params: dict | None = None) -> dict:
        r = self.get(url, params=params)
        try:
            return r.json()
        except ValueError as e:
            raise RuntimeError(f"bad json from {url}: {r.text[:120]}") from e

    def close(self):
        self._session.close()
