"""Offline-first 173 LoL & 30 VALORANT WebP portrait resolver + async aiohttp CDN prefetch."""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import html
import io
import json
from pathlib import Path
import re
from typing import Any, Literal
import unicodedata
from urllib.parse import urlparse

import aiohttp
from PIL import Image

GameKind = Literal["lol", "valorant"]

_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "riot_avatars"
_ALLOWED_RIOT_CDN_HOSTS = frozenset(
    {
        "game.gtimg.cn",
        "wegame.gtimg.com",
        "ossweb-img.qq.com",
        "ddragon.leagueoflegends.com",
        "media.valorant-api.com",
    }
)
_ALLOWED_SHOP_AND_PW_HOST_SUFFIXES = (
    "img.wmpvp.com",
    "gtimg.cn",
    "gtimg.com",
    "qq.com",
    "qpic.cn",
    "valorant-api.com",
    "steamstatic.com",
)
_ALLOWED_CONTENT_TYPES = frozenset({"image/png", "image/jpeg", "image/webp"})
_MAX_FETCH_BYTES = 1536 * 1024

VAL_ROLE_COLORS: dict[str, str] = {
    "决斗": "#E0525E",
    "控场": "#A1A1AA",
    "先锋": "#2EB897",
    "哨卫": "#D4D4D8",
}
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_PUNCT_STRIP_RE = re.compile(r"[\s·•・\-'\"‘’“”/_.:：()（）\[\]【】&]+")
_SAFE_GLYPH_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]")

_BUNDLED_URI_CACHE: dict[str, str] = {}
_URL_MEM_CACHE: dict[str, str] = {}


@dataclass(frozen=True, slots=True)
class RiotHeroRecord:
    game: GameKind
    slug: str
    cn_name: str
    en_name: str
    role: str
    file: str
    numeric_key: str = ""
    cn_title: str = ""
    uuid: str = ""


@lru_cache(maxsize=1)
def _load_manifest() -> dict[str, Any]:
    manifest_path = _ASSETS_DIR / "manifest.json"
    if not manifest_path.is_file():
        return {"lol_heroes": {}, "lol_aliases": {}, "val_heroes": {}, "val_aliases": {}}
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def _bundled_webp_data_uri(rel_file: str) -> str | None:
    cached = _BUNDLED_URI_CACHE.get(rel_file)
    if cached is not None:
        return cached
    target = _ASSETS_DIR / rel_file
    try:
        raw = target.read_bytes()
    except OSError:
        return None
    if not raw:
        return None
    uri = f"data:image/webp;base64,{base64.b64encode(raw).decode('ascii')}"
    _BUNDLED_URI_CACHE[rel_file] = uri
    return uri


def normalize_hero_key(value: Any) -> str:
    """Normalize any hero/agent identifier into a canonical punctuation-free lookup key."""
    if value is None or isinstance(value, bool):
        return ""
    cleaned = "".join(
        ch
        for ch in unicodedata.normalize("NFKC", str(value))
        if unicodedata.category(ch) not in {"Cf", "Cc"}
    ).strip()
    if not cleaned:
        return ""
    low = cleaned.casefold()
    for prefix in ("末日人机", "英雄#", "特工#", "champion#", "agent#"):
        if low.startswith(prefix):
            stripped = low[len(prefix) :].strip()
            if stripped:
                low = stripped
                break
    return _PUNCT_STRIP_RE.sub("", low)


def _record_from_entry(game: GameKind, slug: str, entry: dict[str, Any]) -> RiotHeroRecord:
    if game == "lol":
        roles = entry.get("roles") or []
        role_str = str(roles[0]) if roles else "fighter"
        return RiotHeroRecord(
            game="lol",
            slug=slug,
            cn_name=str(entry.get("cn_name") or entry.get("cn_title") or slug),
            en_name=str(entry.get("id") or entry.get("en_name") or slug),
            role=role_str,
            file=str(entry.get("file") or f"lol/{slug}.webp"),
            numeric_key=str(entry.get("key") or ""),
            cn_title=str(entry.get("cn_title") or ""),
        )
    return RiotHeroRecord(
        game="valorant",
        slug=slug,
        cn_name=str(entry.get("cn_name") or slug),
        en_name=str(entry.get("en_name") or slug),
        role=str(entry.get("role") or "先锋"),
        file=str(entry.get("file") or f"val/{slug}.webp"),
        numeric_key=str(entry.get("wg_id") or ""),
        uuid=str(entry.get("uuid") or ""),
    )


def resolve_riot_hero(game: GameKind, hero: Any) -> RiotHeroRecord | None:
    """Resolve any LoL champion or VALORANT agent identifier/alias to its canonical record."""
    if hero is None or isinstance(hero, bool):
        return None
    manifest = _load_manifest()
    heroes_map: dict[str, Any] = manifest.get("lol_heroes" if game == "lol" else "val_heroes", {})
    alias_map: dict[str, str] = manifest.get("lol_aliases" if game == "lol" else "val_aliases", {})
    if not heroes_map:
        return None

    raw_str = str(hero).strip()
    if "<" in raw_str or ">" in raw_str:
        return None
    candidates = [normalize_hero_key(raw_str)]
    if "&" in raw_str:
        candidates.append(normalize_hero_key(raw_str).replace("&", ""))
        raw_amp = re.sub(r"[\s·•・\-'\"‘’“”/_.:：()（）\[\]【】]+", "", raw_str.casefold())
        candidates.insert(0, raw_amp)

    for tok in re.split(r"[\s/|,·•・()（）\[\]【】\-]+", raw_str):
        k = normalize_hero_key(tok)
        if k and not k.isdigit() and k not in candidates:
            candidates.append(k)

    for key in candidates:
        if not key:
            continue
        slug = alias_map.get(key) or (key if key in heroes_map else "")
        if slug and slug in heroes_map:
            return _record_from_entry(game, slug, heroes_map[slug])
    return None


def resolve_valorant_agent_role(hero: Any) -> tuple[str, str]:
    rec = resolve_riot_hero("valorant", hero)
    if rec is not None and rec.role in VAL_ROLE_COLORS:
        return rec.role, VAL_ROLE_COLORS[rec.role]
    return "特工", "#D4D4D8"


def is_allowed_riot_avatar_url(url: str) -> bool:
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        return False
    return parsed.hostname.lower().strip(".") in _ALLOWED_RIOT_CDN_HOSTS


def _downscale_to_webp_bytes(raw_bytes: bytes, *, game: GameKind) -> bytes | None:
    if not raw_bytes:
        return None
    try:
        with Image.open(io.BytesIO(raw_bytes)) as src:
            if game == "lol":
                im = src.convert("RGB")
                w, h = im.size
                px, py = int(round(w * 0.045)), int(round(h * 0.045))
                if w > 2 * px + 16 and h > 2 * py + 16:
                    im = im.crop((px, py, w - px, h - py))
                resized = im.resize((80, 80), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                resized.save(buf, format="WEBP", quality=84, method=6)
                return buf.getvalue()
            im_rgba = src.convert("RGBA").resize((80, 80), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im_rgba.save(buf, format="WEBP", quality=86, method=6)
            return buf.getvalue()
    except Exception:
        return None


def _extract_monogram_label(game: GameKind, hero: Any) -> str:
    raw = re.sub(r"<[^>]*>", "", str(hero or "")).strip()
    cjk = [ch for ch in raw if "\u4e00" <= ch <= "\u9fff"]
    if cjk:
        return cjk[0]
    alnum = _SAFE_GLYPH_RE.findall(raw)
    if alnum:
        return "".join(alnum[:2]).upper()
    return "英" if game == "lol" else "瓦"


def build_hero_monogram_data_uri(
    game: GameKind,
    hero: Any,
    *,
    accent_hex: str = "",
) -> str:
    default_acc = "#2EB897" if game == "lol" else "#E0525E"
    acc = accent_hex if _HEX_COLOR_RE.fullmatch(accent_hex or "") else default_acc
    glyph = html.escape(_extract_monogram_label(game, hero), quote=True)
    fsize = "32" if len(glyph) == 1 else "24"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80" width="80" height="80">'
        '<rect width="80" height="80" fill="#18181B"/>'
        f'<rect x="0" y="0" width="6" height="80" fill="{acc}"/>'
        f'<text x="42" y="51" text-anchor="middle" fill="#F4F4F5" '
        'font-family="Noto Sans CJK SC,DejaVu Sans,sans-serif" '
        f'font-size="{fsize}" font-weight="800">{glyph}</text>'
        "</svg>"
    )
    return f"data:image/svg+xml;base64,{base64.b64encode(svg.encode('utf-8')).decode('ascii')}"


def _cache_file_for_url(url: str, game: GameKind, cache_dir: Path) -> Path:
    digest = hashlib.sha256(f"{game}:{url.strip()}".encode("utf-8")).hexdigest()[:28]
    return cache_dir / f"{game}_{digest}.webp"


def _read_disk_cached_uri(url: str, game: GameKind, cache_dir: Path | None) -> str | None:
    mem_key = f"{game}:{url.strip()}"
    hit = _URL_MEM_CACHE.get(mem_key)
    if hit is not None:
        return hit
    if cache_dir is None:
        return None
    cpath = _cache_file_for_url(url, game, cache_dir)
    try:
        if not cpath.is_file():
            return None
        raw = cpath.read_bytes()
    except OSError:
        return None
    if not raw:
        return None
    uri = f"data:image/webp;base64,{base64.b64encode(raw).decode('ascii')}"
    _URL_MEM_CACHE[mem_key] = uri
    return uri


def _save_cached_webp(url: str, game: GameKind, webp_bytes: bytes, cache_dir: Path | None) -> str:
    uri = f"data:image/webp;base64,{base64.b64encode(webp_bytes).decode('ascii')}"
    _URL_MEM_CACHE[f"{game}:{url.strip()}"] = uri
    if cache_dir is not None:
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            _cache_file_for_url(url, game, cache_dir).write_bytes(webp_bytes)
        except OSError:
            pass
    return uri


def resolve_riot_hero_avatar(
    game: GameKind,
    hero: Any,
    *,
    icon_url: str = "",
    accent_hex: str = "",
    cache_dir: Path | None = None,
) -> str:
    """Resolve offline bundled WebP portrait data URI, cached CDN WebP, or crisp SVG monogram."""
    rec = resolve_riot_hero(game, hero)
    if rec is not None:
        bundled = _bundled_webp_data_uri(rec.file)
        if bundled is not None:
            return bundled
    if is_allowed_riot_avatar_url(icon_url):
        cached = _read_disk_cached_uri(icon_url, game, cache_dir)
        if cached is not None:
            return cached
    eff_acc = accent_hex
    if not eff_acc and game == "valorant":
        _, eff_acc = resolve_valorant_agent_role(hero)
    return build_hero_monogram_data_uri(game, hero, accent_hex=eff_acc)


async def fetch_allowlisted_image_data_uri(
    url: str,
    *,
    session: aiohttp.ClientSession | None = None,
    timeout_seconds: float = 3.0,
) -> str | None:
    if not url or not isinstance(url, str):
        return None
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower().strip(".")
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or not any(host == suf or host.endswith("." + suf) for suf in _ALLOWED_SHOP_AND_PW_HOST_SUFFIXES)
    ):
        return None

    async def _do(sess: aiohttp.ClientSession) -> str | None:
        try:
            timeout = aiohttp.ClientTimeout(total=timeout_seconds)
            async with sess.get(url.strip(), timeout=timeout, allow_redirects=False) as resp:
                if resp.status != 200:
                    return None
                ctype = resp.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if ctype not in _ALLOWED_CONTENT_TYPES:
                    return None
                raw = await asyncio.wait_for(resp.content.read(_MAX_FETCH_BYTES + 1), timeout=timeout_seconds)
                if not raw or len(raw) > _MAX_FETCH_BYTES:
                    return None
                return f"data:{ctype};base64,{base64.b64encode(raw).decode('ascii')}"
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            return None

    if session is not None:
        return await _do(session)
    async with aiohttp.ClientSession() as owned:
        return await _do(owned)


async def prewarm_unknown_hero_avatars(
    game: GameKind,
    items: Iterable[tuple[Any, str]],
    *,
    cache_dir: Path | None = None,
    session: aiohttp.ClientSession | None = None,
    timeout_seconds: float = 2.5,
) -> None:
    seen: set[str] = set()
    for hero, icon_url in items:
        if not icon_url or icon_url in seen or not is_allowed_riot_avatar_url(icon_url):
            continue
        if resolve_riot_hero(game, hero) is not None:
            continue
        if _read_disk_cached_uri(icon_url, game, cache_dir) is not None:
            continue
        seen.add(icon_url)
        uri = await fetch_allowlisted_image_data_uri(
            icon_url,
            session=session,
            timeout_seconds=timeout_seconds,
        )
        if not uri or "," not in uri:
            continue
        try:
            raw = base64.b64decode(uri.split(",", 1)[1])
        except ValueError:
            continue
        webp = _downscale_to_webp_bytes(raw, game=game)
        if webp is not None:
            _save_cached_webp(icon_url, game, webp, cache_dir)
