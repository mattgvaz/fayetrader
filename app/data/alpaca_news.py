from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from datetime import datetime

from app.core.errors import AdapterUnavailableError
from app.core.time import utc_now
from app.models.catalyst import CatalystEvent, CatalystImpact, CatalystImpactDirection, CatalystTheme


class AlpacaNewsCatalystAdapter:
    def __init__(
        self,
        *,
        api_key_id: str,
        api_secret: str,
        base_url: str = "https://data.alpaca.markets",
        timeout_seconds: float = 3.0,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.25,
        symbols: list[str] | None = None,
        limit: int = 10,
    ) -> None:
        self.api_key_id = api_key_id.strip()
        self.api_secret = api_secret.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = max(0.1, float(timeout_seconds))
        self.max_retries = max(0, int(max_retries))
        self.retry_backoff_seconds = max(0.0, float(retry_backoff_seconds))
        self.symbols = [symbol.upper().strip() for symbol in (symbols or []) if symbol.strip()]
        self.limit = max(1, int(limit))

    def latest_events(self) -> list[CatalystEvent]:
        if not self._has_credentials():
            raise AdapterUnavailableError("catalyst", "credentials_missing")
        payload = self._request_json_with_retries(self._build_request())
        if not isinstance(payload, dict):
            raise AdapterUnavailableError("catalyst", "request_failed")
        news_items = payload.get("news")
        if not isinstance(news_items, list):
            raise AdapterUnavailableError("catalyst", "invalid_payload")
        events: list[CatalystEvent] = []
        for item in news_items:
            event = self._to_event(item)
            if event is not None:
                events.append(event)
        return events

    def _has_credentials(self) -> bool:
        return bool(self.api_key_id and self.api_secret)

    def _build_request(self) -> urllib.request.Request:
        query = {"limit": str(self.limit), "sort": "desc"}
        if self.symbols:
            query["symbols"] = ",".join(self.symbols)
        url = f"{self.base_url}/v1beta1/news?{urllib.parse.urlencode(query)}"
        return urllib.request.Request(
            url=url,
            method="GET",
            headers={
                "APCA-API-KEY-ID": self.api_key_id,
                "APCA-API-SECRET-KEY": self.api_secret,
                "Accept": "application/json",
            },
        )

    def _request_json_with_retries(self, request: urllib.request.Request) -> object | None:
        for attempt in range(self.max_retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:  # noqa: S310
                    return json.loads(response.read().decode("utf-8"))
            except Exception:  # noqa: BLE001
                if attempt >= self.max_retries:
                    break
                if self.retry_backoff_seconds > 0:
                    time.sleep(self.retry_backoff_seconds * (attempt + 1))
        return None

    def _to_event(self, item: object) -> CatalystEvent | None:
        if not isinstance(item, dict):
            return None
        headline = str(item.get("headline", "")).strip()
        summary = str(item.get("summary", "")).strip() or headline
        if not headline:
            return None
        created_at_raw = str(item.get("created_at", "")).strip()
        ts = self._parse_ts(created_at_raw)
        source = str(item.get("source", "")).strip() or "alpaca_news"
        symbols = [str(symbol).upper().strip() for symbol in item.get("symbols", []) if str(symbol).strip()]
        theme = self._theme_for_text(headline=headline, summary=summary)
        impacts = self._impacts_for_symbols(symbols=symbols, headline=headline, summary=summary, theme=theme)
        return CatalystEvent(
            event_id=str(item.get("id", "")).strip() or f"alpaca-news-{int(ts.timestamp())}",
            ts=ts,
            source=source,
            headline=headline,
            summary=summary,
            theme=theme,
            urgency=self._urgency_for_text(headline=headline, summary=summary),
            confidence=self._confidence_for_symbols(symbols),
            impacts=impacts,
        )

    def _parse_ts(self, raw: str) -> datetime:
        if not raw:
            return utc_now()
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return utc_now()

    def _theme_for_text(self, *, headline: str, summary: str) -> CatalystTheme:
        text = f"{headline} {summary}".lower()
        if any(token in text for token in ["ai", "model", "openai", "anthropic", "llm", "chip"]):
            return CatalystTheme.AI_DISRUPTION
        if any(token in text for token in ["earnings", "guidance", "revenue", "eps"]):
            return CatalystTheme.EARNINGS
        if any(token in text for token in ["fed", "inflation", "jobs report", "cpi", "rates"]):
            return CatalystTheme.MACRO
        if any(token in text for token in ["regulator", "regulatory", "antitrust", "policy", "sec"]):
            return CatalystTheme.REGULATORY
        return CatalystTheme.OTHER

    def _direction_for_text(self, *, headline: str, summary: str) -> CatalystImpactDirection:
        text = f"{headline} {summary}".lower()
        bullish = any(token in text for token in ["beats", "surge", "rally", "upgrade", "growth", "wins", "launch"])
        bearish = any(token in text for token in ["misses", "falls", "drops", "downgrade", "probe", "lawsuit", "cuts"])
        if bullish and not bearish:
            return CatalystImpactDirection.BULLISH
        if bearish and not bullish:
            return CatalystImpactDirection.BEARISH
        return CatalystImpactDirection.MIXED

    def _impacts_for_symbols(
        self,
        *,
        symbols: list[str],
        headline: str,
        summary: str,
        theme: CatalystTheme,
    ) -> list[CatalystImpact]:
        direction = self._direction_for_text(headline=headline, summary=summary)
        impacts: list[CatalystImpact] = []
        for symbol in symbols[:8]:
            impacts.append(
                CatalystImpact(
                    symbol=symbol,
                    direction=direction,
                    opportunity_score=self._opportunity_score(theme=theme, direction=direction, symbol_count=len(symbols)),
                    rationale=f"Derived from Alpaca news coverage linking {symbol} to this catalyst.",
                    setup_hint="Use this as a research prompt first; confirm price action before acting.",
                )
            )
        return impacts

    def _opportunity_score(
        self,
        *,
        theme: CatalystTheme,
        direction: CatalystImpactDirection,
        symbol_count: int,
    ) -> float:
        base = {
            CatalystTheme.AI_DISRUPTION: 0.78,
            CatalystTheme.EARNINGS: 0.72,
            CatalystTheme.MACRO: 0.62,
            CatalystTheme.REGULATORY: 0.58,
            CatalystTheme.OTHER: 0.45,
        }[theme]
        if direction == CatalystImpactDirection.MIXED:
            base -= 0.08
        if symbol_count > 4:
            base -= 0.05
        return max(0.1, min(0.95, round(base, 2)))

    def _urgency_for_text(self, *, headline: str, summary: str) -> int:
        text = f"{headline} {summary}".lower()
        if any(token in text for token in ["breaking", "urgent", "surge", "plunge"]):
            return 5
        if any(token in text for token in ["launch", "earnings", "guidance", "policy"]):
            return 4
        return 3

    def _confidence_for_symbols(self, symbols: list[str]) -> float:
        if not symbols:
            return 0.45
        if len(symbols) == 1:
            return 0.78
        if len(symbols) <= 3:
            return 0.7
        return 0.62
