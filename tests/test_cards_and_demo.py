"""Tests for Swiss Minimalist (r51) HTML templates, offline WebP portraits, and DualPosterRenderer."""

from __future__ import annotations

import asyncio
from pathlib import Path

from PIL import Image

from astrbot_plugin_esports_poster.core.avatars import (
    resolve_riot_hero,
    resolve_riot_hero_avatar,
)
from astrbot_plugin_esports_poster.core.demo_data import build_demo_poster_spec
from astrbot_plugin_esports_poster.core.renderer import (
    DualPosterRenderer,
    wrap_jinja_raw,
)


def test_offline_riot_hero_webp_portraits() -> None:
    yasuo = resolve_riot_hero("lol", "亚索")
    assert yasuo is not None and yasuo.cn_name == "亚索"
    yasuo_uri = resolve_riot_hero_avatar("lol", "亚索")
    assert yasuo_uri.startswith("data:image/webp;base64,")

    jett = resolve_riot_hero("valorant", "捷风")
    assert jett is not None and jett.role == "决斗"
    jett_uri = resolve_riot_hero_avatar("valorant", "捷风")
    assert jett_uri.startswith("data:image/webp;base64,")

    unknown_uri = resolve_riot_hero_avatar("valorant", "未来新特工X")
    assert unknown_uri.startswith("data:image/svg+xml;base64,")


def test_all_nine_demo_poster_specs_html() -> None:
    kinds = ("cs2", "cs2_loss", "val", "val_loss", "lol", "val_ledger", "lol_ledger", "daily", "shop")
    for kind in kinds:
        caption, spec = build_demo_poster_spec(kind)
        assert caption
        assert spec.html_document.startswith("<!doctype html>")
        assert "#0D0D0F" in spec.html_document
        if kind in {"cs2", "val", "lol"}:
            assert "#0D6B56" in spec.html_document
        if kind in {"cs2_loss", "val_loss", "shop"}:
            assert "#9E1F28" in spec.html_document


def test_dual_renderer_playwright_and_astrbot_fallback(tmp_path: Path) -> None:
    async def _run() -> None:
        _, spec = build_demo_poster_spec("val")
        fallback_only = DualPosterRenderer(tmp_path / "fb_renders", prefer_playwright=False)
        captured_tmpl: list[str] = []

        async def _mock_html_render(tmpl: str, data: dict, return_url: bool, options: dict | None, umo: str | None) -> str:
            captured_tmpl.append(tmpl)
            return "https://t2i.astrbot.local/poster.png"

        res_fb = await fallback_only.render(spec, html_render_fallback=_mock_html_render, umo="test:umo")
        assert res_fb.engine == "astrbot_html_render" and res_fb.is_url
        assert captured_tmpl and captured_tmpl[0].startswith("{% raw %}")
        await fallback_only.close()

        pw_renderer = DualPosterRenderer(tmp_path / "pw_renders", prefer_playwright=True, scale_factor=1)
        try:
            res_pw = await pw_renderer.render(spec, html_render_fallback=_mock_html_render)
            if res_pw.engine == "playwright":
                p = Path(res_pw.image_ref)
                assert p.is_file() and p.stat().st_size > 10_000
                with Image.open(p) as im:
                    assert im.width >= 1100 and im.height >= 500
        finally:
            await pw_renderer.close()

    assert "{% raw %}" in wrap_jinja_raw("<div>{{nick}}</div>")
    asyncio.run(_run())
