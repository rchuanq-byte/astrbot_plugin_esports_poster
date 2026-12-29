"""Dual Render Engine: offline high-DPI Playwright Chromium with automatic AstrBot html_render fallback."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
import time
from typing import Any
import uuid

from astrbot.api import logger

from .models import PosterRenderSpec

HtmlRenderFallback = Callable[[str, dict[str, Any], bool, dict[str, Any] | None, str | None], Awaitable[str]]

_OFFLINE_CSP_META = (
    "<meta http-equiv=\"Content-Security-Policy\" "
    "content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:;\">"
)
_CHROMIUM_ARGS = [
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
    "--font-render-hinting=none",
]


class PosterRenderError(RuntimeError):
    """Raised when both Playwright and AstrBot html_render fail to produce an image."""


@dataclass(frozen=True, slots=True)
class RenderedPoster:
    image_ref: str
    is_url: bool
    engine: str


def inject_offline_csp(html_doc: str) -> str:
    if "Content-Security-Policy" in html_doc:
        return html_doc
    head_idx = html_doc.lower().find("<head>")
    if head_idx >= 0:
        ins = head_idx + len("<head>")
        return html_doc[:ins] + _OFFLINE_CSP_META + html_doc[ins:]
    return _OFFLINE_CSP_META + html_doc


def wrap_jinja_raw(html_doc: str) -> str:
    """Protect CSS braces and user nicknames from Jinja2 evaluation in AstrBot html_render."""
    sanitized = html_doc.replace("{% endraw %}", "{% endraw %}{{ '{% endraw %}' }}{% raw %}")
    return f"{{% raw %}}{sanitized}{{% endraw %}}"


class DualPosterRenderer:
    """Renders PosterRenderSpec via local Playwright (<1.2s offline) or AstrBot html_render."""

    def __init__(
        self,
        renders_dir: Path,
        *,
        prefer_playwright: bool = True,
        scale_factor: int = 2,
        max_browser_renders: int = 40,
    ) -> None:
        self.renders_dir = Path(renders_dir)
        self.renders_dir.mkdir(parents=True, exist_ok=True)
        self.prefer_playwright = prefer_playwright
        self.scale_factor = 2 if int(scale_factor) >= 2 else 1
        self.max_browser_renders = max(1, int(max_browser_renders))
        self._lock = asyncio.Lock()
        self._pw_ctx_mgr: Any = None
        self._pw: Any = None
        self._browser: Any = None
        self._render_count = 0
        self._playwright_unavailable = False
        self._closed = False

    async def _reset_browser_unlocked(self) -> None:
        browser = self._browser
        pw = self._pw
        self._browser = None
        self._pw = None
        self._pw_ctx_mgr = None
        self._render_count = 0
        if browser is not None:
            with suppress(Exception):
                await asyncio.wait_for(browser.close(), timeout=6.0)
        if pw is not None:
            with suppress(Exception):
                await asyncio.wait_for(pw.stop(), timeout=6.0)

    async def _ensure_browser_unlocked(self) -> Any:
        if self._browser is not None and self._render_count < self.max_browser_renders:
            return self._browser
        if self._browser is not None:
            await self._reset_browser_unlocked()
        from playwright.async_api import async_playwright

        self._pw_ctx_mgr = async_playwright()
        self._pw = await self._pw_ctx_mgr.start()
        last_exc: Exception | None = None
        for channel in (None, "msedge", "chrome"):
            try:
                kwargs: dict[str, Any] = {"headless": True, "args": _CHROMIUM_ARGS}
                if channel is not None:
                    kwargs["channel"] = channel
                self._browser = await asyncio.wait_for(
                    self._pw.chromium.launch(**kwargs),
                    timeout=15.0,
                )
                return self._browser
            except Exception as exc:
                last_exc = exc
        await self._reset_browser_unlocked()
        raise PosterRenderError(f"Playwright browser unavailable: {last_exc}")

    async def _render_with_playwright(self, spec: PosterRenderSpec) -> RenderedPoster:
        async with self._lock:
            if self._closed:
                raise PosterRenderError("Renderer is closed")
            browser = await self._ensure_browser_unlocked()
            context = await browser.new_context(
                viewport={"width": max(600, spec.width + 40), "height": max(600, spec.height)},
                device_scale_factor=self.scale_factor,
            )
            try:
                page = await context.new_page()

                async def _block_remote(route: Any) -> None:
                    url = str(route.request.url or "")
                    if url.startswith(("data:", "about:")):
                        await route.continue_()
                    else:
                        await route.abort()

                await page.route("**/*", _block_remote)
                await asyncio.wait_for(
                    page.set_content(inject_offline_csp(spec.html_document), wait_until="load"),
                    timeout=10.0,
                )
                loc = page.locator(spec.selector).first
                if await loc.count() > 0:
                    png_bytes = await asyncio.wait_for(loc.screenshot(type="png"), timeout=10.0)
                else:
                    png_bytes = await asyncio.wait_for(page.screenshot(type="png", full_page=True), timeout=10.0)
                self._render_count += 1
            finally:
                with suppress(Exception):
                    await context.close()

        fname = f"{spec.card_type}_{int(time.time())}_{uuid.uuid4().hex[:8]}.png"
        out_path = self.renders_dir / fname
        out_path.write_bytes(png_bytes)
        return RenderedPoster(image_ref=str(out_path), is_url=False, engine="playwright")

    async def render(
        self,
        spec: PosterRenderSpec,
        *,
        html_render_fallback: HtmlRenderFallback | None = None,
        umo: str | None = None,
    ) -> RenderedPoster:
        pw_err: Exception | None = None
        if self.prefer_playwright and not self._playwright_unavailable:
            try:
                return await self._render_with_playwright(spec)
            except ImportError as exc:
                self._playwright_unavailable = True
                pw_err = exc
                logger.info("esports_poster: playwright not installed, using AstrBot html_render fallback")
            except Exception as exc:
                pw_err = exc
                logger.warning(f"esports_poster: local Playwright render failed ({exc}), trying fallback")
                async with self._lock:
                    await self._reset_browser_unlocked()

        if html_render_fallback is not None:
            safe_tmpl = wrap_jinja_raw(spec.html_document)
            opts = {"full_page": True, "type": "png"}
            res = await asyncio.wait_for(
                html_render_fallback(safe_tmpl, {}, True, opts, umo),
                timeout=25.0,
            )
            ref = str(res or "").strip()
            if ref:
                return RenderedPoster(
                    image_ref=ref,
                    is_url=ref.startswith(("http://", "https://")),
                    engine="astrbot_html_render",
                )
        raise PosterRenderError(f"无法渲染战报图片：{pw_err or '未配置可用渲染器'}")

    async def close(self) -> None:
        self._closed = True
        async with self._lock:
            await self._reset_browser_unlocked()
