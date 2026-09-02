"""源共用的轻量 HTTP 请求(带 UA/Referer)."""
import requests

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

def fetch(url: str, *, params: dict | None = None, referer: str | None = None,
          timeout: int = 20, stream: bool = False) -> requests.Response:
    h = {"User-Agent": UA}
    if referer:
        h["Referer"] = referer
    return requests.get(url, params=params, headers=h, timeout=timeout, stream=stream)
