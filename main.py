"""AstrBot Plugin: Swiss Minimalist Editorial Esports Posters (CS2 / VALORANT / League of Legends)."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from pathlib import Path
import time
from typing import Any
import uuid

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.star import Context, Star, StarTools, register

from .core.avatars import fetch_allowlisted_image_data_uri, prewarm_unknown_hero_avatars
from .core.cards_cs2 import (
    render_cs2_career_stats_html,
    render_cs2_history_ledger_html,
    render_cs2_match_hud_html,
    render_daily_summary_html,
)
from .core.cards_riot import (
    render_lol_stats_html,
    render_riot_cn_match_html,
    render_val_shop_html,
    render_valorant_html,
)
from .core.commentary import EsportsCommentaryService
from .core.demo_data import build_demo_poster_spec
from .core.fivee_client import FiveEClient, FiveEPlayer, FiveEQueryError, build_fivee_history
from .core.models import PosterRenderSpec
from .core.mval_client import MvalClient, MvalError, start_mval_qr_login, wait_mval_qr_login
from .core.pw_client import (
    PerfectWorldApiError,
    PerfectWorldClient,
    build_daily_group_summary,
    build_pw_match_snapshot,
    build_pw_stats_snapshot,
    validate_steam_id64,
)
from .core.renderer import DualPosterRenderer, PosterRenderError, RenderedPoster
from .core.storage import EsportsStorage, JsonCredentialStore
from .core.wegame_client import (
    WeGameApiError,
    WeGameLolClient,
    WeGameValClient,
    resolve_lol_area,
)

PLUGIN_ID = "astrbot_plugin_esports_poster"
PLUGIN_REPO_URL = "https://github.com/rchuanq-byte/astrbot_plugin_esports_poster"
DEMO_STAR_TIP = f"觉得海报好看的话，欢迎去 GitHub 点颗 Star 支持后续更新：{PLUGIN_REPO_URL}"


def _extract_tail(event: AstrMessageEvent, triggers: tuple[str, ...]) -> str:
    raw = str(getattr(event, "message_str", "") or "").strip()
    while raw and raw[0] in "/!#！":
        raw = raw[1:].strip()
    low = raw.lower()
    for trig in sorted(triggers, key=len, reverse=True):
        if low.startswith(trig.lower()):
            return raw[len(trig) :].strip()
    return ""


def _event_ids(event: AstrMessageEvent) -> tuple[str, str, str, str]:
    uid = str(event.get_sender_id() or "").strip()
    nick = str(event.get_sender_name() or "").strip()
    gid = ""
    with suppress(Exception):
        gid = str(event.get_group_id() or "").strip()
    umo = str(getattr(event, "unified_msg_origin", "") or "").strip()
    return uid, nick, gid, umo


def _resolve_plugin_data_dir() -> Path:
    try:
        raw = StarTools.get_data_dir(PLUGIN_ID)
    except TypeError:
        raw = StarTools.get_data_dir()
    path = Path(raw)
    path.mkdir(parents=True, exist_ok=True)
    return path


@register(
    PLUGIN_ID,
    "rchuanq-byte",
    "瑞士极简主义电竞战报与数据海报插件（CS2 5E/完美世界、无畏契约 Valorant 掌瓦/WeGame、英雄联盟 LOL 国服战绩与赛后自动播报）",
    "v1.0.1",
    PLUGIN_REPO_URL,
)
class EsportsPosterPlugin(Star):
    """All-in-One Swiss Minimalist Editorial Esports Poster Plugin for AstrBot."""

    def __init__(self, context: Context, config: AstrBotConfig = None) -> None:
        super().__init__(context)
        self.config: dict[str, Any] = config if isinstance(config, dict) else {}
        self.data_dir = _resolve_plugin_data_dir()
        self.avatar_cache_dir = self.data_dir / "avatar_cache"
        self.avatar_cache_dir.mkdir(parents=True, exist_ok=True)

        self.storage = EsportsStorage(self.data_dir)
        self.mval_store = JsonCredentialStore(self.data_dir / "mval_sessions.json")
        self.renderer = DualPosterRenderer(
            self.storage.renders_dir,
            prefer_playwright=bool(self.config.get("prefer_local_playwright", True)),
            scale_factor=int(self.config.get("render_scale_factor", 2) or 2),
        )
        self.commentary = EsportsCommentaryService(
            context,
            self.storage,
            enabled=bool(self.config.get("enable_ai_commentary", True)),
        )
        self.fivee_client = FiveEClient()
        self.pw_client = PerfectWorldClient(
            token=str(self.config.get("pw_token") or ""),
            app_version=str(self.config.get("pw_appversion") or "3.5.4.172"),
            my_steam_id=str(self.config.get("pw_my_steam_id") or ""),
        )
        self.mval_client = MvalClient(self.mval_store)
        self.lol_client = WeGameLolClient(
            cookie_header=str(self.config.get("wegame_lol_cookie") or ""),
            data_dir=self.data_dir,
        )
        self.val_client = WeGameValClient(
            cookie_header=str(self.config.get("wegame_val_cookie") or ""),
            data_dir=self.data_dir,
        )

        self._qr_tasks: set[asyncio.Task[Any]] = set()
        self._poll_task: asyncio.Task[Any] | None = None
        self._closing = False
        self._start_poller_if_loop_running()

    def _start_poller_if_loop_running(self) -> None:
        if self._closing or not bool(self.config.get("enable_auto_broadcast", True)):
            return
        if self._poll_task is not None and not self._poll_task.done():
            return
        with suppress(RuntimeError):
            loop = asyncio.get_running_loop()
            self._poll_task = loop.create_task(self._broadcast_poll_loop())

    async def terminate(self) -> None:
        """Cleanly shut down background poller, QR tasks, aiohttp sessions, and Playwright."""
        self._closing = True
        if self._poll_task is not None and not self._poll_task.done():
            self._poll_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await self._poll_task
        self._poll_task = None

        for task in list(self._qr_tasks):
            if not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await task
        self._qr_tasks.clear()

        await asyncio.gather(
            self.renderer.close(),
            self.fivee_client.close(),
            self.pw_client.close(),
            self.mval_client.close(),
            self.lol_client.close(),
            self.val_client.close(),
            return_exceptions=True,
        )
        logger.info("esports_poster: terminated cleanly")

    async def _render_spec(self, spec: PosterRenderSpec, *, umo: str | None = None) -> RenderedPoster:
        self.storage.prune_old_renders()

        async def _fb(tmpl: str, data: dict[str, Any], return_url: bool, options: dict[str, Any] | None, u: str | None) -> str:
            return await self.html_render(tmpl, data, return_url=return_url, options=options, umo=u)

        return await self.renderer.render(spec, html_render_fallback=_fb, umo=umo)

    def _touch_member(self, event: AstrMessageEvent) -> tuple[str, str, str, str]:
        self._start_poller_if_loop_running()
        uid, nick, gid, umo = _event_ids(event)
        if gid and umo and uid:
            self.storage.register_group_member(umo, gid, uid, nick)
        return uid, nick, gid, umo

    @filter.command("战报预览", alias={"esports_demo", "电竞预览"})
    async def cmd_esports_demo(self, event: AstrMessageEvent, kind: str = "cs2"):
        """零配置即刻渲染瑞士极简主义电竞战报预览海报 (cs2 / val / lol / daily / shop)"""
        _, _, _, umo = self._touch_member(event)
        arg = _extract_tail(event, ("战报预览", "esports_demo", "电竞预览")) or kind or "cs2"
        caption, spec = build_demo_poster_spec(arg)
        try:
            rendered = await self._render_spec(spec, umo=umo)
        except PosterRenderError as exc:
            yield event.plain_result(f"预览海报渲染失败：{exc}")
            return
        yield event.plain_result(f"{caption}\n{DEMO_STAR_TIP}")
        yield event.image_result(rendered.image_ref)

    @filter.command("电竞帮助", alias={"战报帮助", "esports_help"})
    async def cmd_esports_help(self, event: AstrMessageEvent):
        """查看极简电竞战报海报插件全部指令与配置说明"""
        self._touch_member(event)
        msg = (
            "📐 极简电竞战报海报 (Swiss Minimalist Editorial)\n"
            "━━━━━━━━━━━━━━\n"
            "▸ 即刻体验：/战报预览 [cs2|cs2_loss|val|val_loss|lol|val_ledger|lol_ledger|daily|shop]\n"
            "▸ CS2 (5E 免配置)：/5e绑定 <昵称或ID> ｜ /5e战绩 ｜ /5e上局\n"
            "▸ CS2 (完美世界)：/完美绑定 <SteamID64> ｜ /完美战绩 ｜ /完美上局 ｜ /cs每日群报\n"
            "▸ 无畏契约：/瓦登录 (掌瓦扫码) ｜ /瓦战绩 ｜ /瓦上局 ｜ /瓦商店\n"
            "▸ 英雄联盟：/lol绑定 [大区] <召唤师名> ｜ /lol战绩 ｜ /lol上局\n"
            "▸ 群播报与锐评：/开启战报播报 ｜ /关闭战报播报 ｜ /开启锐评 ｜ /关闭锐评"
        )
        yield event.plain_result(msg)

    @filter.command("5e绑定", alias={"5E绑定"})
    async def cmd_fivee_bind(self, event: AstrMessageEvent):
        """绑定 5E 对战平台昵称或唯一 domain ID（免 Token 开箱即用）"""
        uid, _, _, _ = self._touch_member(event)
        selector = _extract_tail(event, ("5e绑定", "5E绑定"))
        if not selector:
            yield event.plain_result("用法：/5e绑定 <5E昵称或5E ID>\n示例：/5e绑定 NiKo")
            return
        try:
            player = await self.fivee_client.resolve_player(selector)
        except FiveEQueryError as exc:
            yield event.plain_result(f"5E 绑定失败：{exc}")
            return
        self.storage.upsert_binding(uid, "fivee", player.domain, display_name=player.name)
        yield event.plain_result(
            f"✅ 已绑定 5E 对战平台账号：{player.name}（ID: {player.domain}）\n"
            "现在可发送 /5e战绩 查看十场账本，或发送 /5e上局 生成 10 人左右同屏战报海报！"
        )

    async def _resolve_fivee_target(self, uid: str, selector: str) -> FiveEPlayer:
        if selector:
            return await self.fivee_client.resolve_player(selector)
        bound = self.storage.get_binding(uid, "fivee")
        if bound is None:
            raise FiveEQueryError("你尚未绑定 5E 账号，请先发送 /5e绑定 <昵称或ID>，或在指令后直接附带昵称")
        return FiveEPlayer(domain=bound.account_id, name=bound.display_name or bound.account_id)

    @filter.command("5e战绩", alias={"5E战绩"})
    async def cmd_fivee_stats(self, event: AstrMessageEvent):
        """查询 5E 对战平台近十场瑞士极简战绩账本海报"""
        uid, _, _, umo = self._touch_member(event)
        selector = _extract_tail(event, ("5e战绩", "5E战绩"))
        try:
            player = await self._resolve_fivee_target(uid, selector)
            matches = await self.fivee_client.matches(player.domain)
        except FiveEQueryError as exc:
            yield event.plain_result(f"5E 战绩查询失败：{exc}")
            return
        history = build_fivee_history(player, matches, limit=10)
        spec = PosterRenderSpec("fivee-ledger", render_cs2_history_ledger_html(history), "#history-card", 1080)
        try:
            rendered = await self._render_spec(spec, umo=umo)
        except PosterRenderError as exc:
            yield event.plain_result(f"5E 战绩海报渲染失败：{exc}")
            return
        yield event.image_result(rendered.image_ref)

    @filter.command("5e上局", alias={"5E上局"})
    async def cmd_fivee_last_match(self, event: AstrMessageEvent):
        """生成 5E 最新一局 10 人左右分栏瑞士极简战报海报（含零 Key AI 赛后锐评）"""
        uid, _, gid, umo = self._touch_member(event)
        selector = _extract_tail(event, ("5e上局", "5E上局"))
        try:
            player = await self._resolve_fivee_target(uid, selector)
            matches = await self.fivee_client.matches(player.domain)
            if not matches:
                yield event.plain_result(f"未查到 {player.name} 的近期公开 5E 完赛记录。")
                return
            latest = matches[0]
            mem_doms = {player.domain.casefold()}
            disp_map = {player.domain.casefold(): player.name}
            umap = {player.domain.casefold(): uid, f"5e:{player.domain}": uid}
            if gid and umo:
                for b, _ in self.storage.list_group_bindings(umo, "fivee"):
                    mem_doms.add(b.account_id.casefold())
                    if b.display_name:
                        disp_map[b.account_id.casefold()] = b.display_name
                    umap[b.account_id.casefold()] = b.user_id
                    umap[f"5e:{b.account_id}"] = b.user_id
            try:
                snap = await self.fivee_client.match_detail(
                    latest.match_id, fallback_match=latest, primary_domain=player.domain,
                    primary_name=player.name, group_member_domains=mem_doms, domain_display_names=disp_map,
                )
            except FiveEQueryError:
                snap = build_fivee_history(player, (latest,), limit=1).matches[0]
        except FiveEQueryError as exc:
            yield event.plain_result(f"5E 对局查询失败：{exc}")
            return
        comm = await self.commentary.generate_cs2_commentary(snap, member_user_map=umap, umo=umo)
        width = 1120 if snap.players else 980
        spec = PosterRenderSpec("fivee-match", render_cs2_match_hud_html(snap, commentary=comm), "#match-card", width)
        try:
            rendered = await self._render_spec(spec, umo=umo)
        except PosterRenderError as exc:
            yield event.plain_result(f"5E 战报海报渲染失败：{exc}")
            return
        yield event.image_result(rendered.image_ref)

    @filter.command("完美绑定")
    async def cmd_pw_bind(self, event: AstrMessageEvent):
        """绑定完美世界竞技平台 17 位 SteamID64"""
        uid, nick, _, _ = self._touch_member(event)
        raw_sid = _extract_tail(event, ("完美绑定",))
        sid = validate_steam_id64(raw_sid)
        if not sid:
            yield event.plain_result("用法：/完美绑定 <17位数字SteamID64>\n示例：/完美绑定 76561198012345678")
            return
        disp = nick
        if self.pw_client.configured:
            with suppress(PerfectWorldApiError):
                prof = await self.pw_client.detail_stats(sid)
                disp = build_pw_stats_snapshot(prof, fallback_steam_id=sid).name
        self.storage.upsert_binding(uid, "pw", sid, display_name=disp)
        yield event.plain_result(
            f"✅ 已绑定完美世界竞技平台 SteamID64：{sid}" + (f"（{disp}）" if disp else "") + "\n"
            "可发送 /完美战绩、/完美上局 或在群聊发送 /cs每日群报 查看瑞士极简战报海报！"
        )

    def _resolve_pw_steam_id(self, uid: str, raw_arg: str) -> str:
        if raw_arg:
            sid = validate_steam_id64(raw_arg)
            if not sid:
                raise PerfectWorldApiError("请输入有效的 17 位数字 SteamID64（以 7656119 开头）")
            return sid
        bound = self.storage.get_binding(uid, "pw")
        if bound is None:
            raise PerfectWorldApiError("你尚未绑定 SteamID64，请先发送 /完美绑定 <SteamID64>")
        return bound.account_id

    @filter.command("完美战绩")
    async def cmd_pw_stats(self, event: AstrMessageEvent):
        """查询完美世界竞技平台生涯战绩海报"""
        uid, _, _, umo = self._touch_member(event)
        arg = _extract_tail(event, ("完美战绩",))
        try:
            sid = self._resolve_pw_steam_id(uid, arg)
            raw = await self.pw_client.detail_stats(sid)
        except PerfectWorldApiError as exc:
            yield event.plain_result(f"完美战绩查询失败：{exc}")
            return
        stats = build_pw_stats_snapshot(raw, fallback_steam_id=sid)
        av_uri = await fetch_allowlisted_image_data_uri(stats.avatar_url)
        spec = PosterRenderSpec("pw-career", render_cs2_career_stats_html(stats, avatar_data_uri=av_uri), "#stats-card", 1040)
        try:
            rendered = await self._render_spec(spec, umo=umo)
        except PosterRenderError as exc:
            yield event.plain_result(f"完美战绩海报渲染失败：{exc}")
            return
        yield event.image_result(rendered.image_ref)

    @filter.command("完美上局")
    async def cmd_pw_last_match(self, event: AstrMessageEvent):
        """生成完美世界最新一局 10 人左右分栏瑞士极简战报海报（含零 Key AI 赛后锐评）"""
        uid, _, gid, umo = self._touch_member(event)
        arg = _extract_tail(event, ("完美上局",))
        try:
            sid = self._resolve_pw_steam_id(uid, arg)
            matches = await self.pw_client.match_list(sid, page_size=5)
            if not matches:
                yield event.plain_result("暂无近期完美世界完赛记录。")
                return
            latest = matches[0]
            mid = str(latest.get("matchId") or "").strip()
            mem_sids = {sid}
            umap = {sid: uid}
            if gid and umo:
                for b, _ in self.storage.list_group_bindings(umo, "pw"):
                    mem_sids.add(b.account_id)
                    umap[b.account_id] = b.user_id
            det: dict[str, Any] | None = None
            if mid:
                with suppress(PerfectWorldApiError):
                    det = await self.pw_client.match_detail(mid)
            prof: dict[str, Any] | None = None
            with suppress(PerfectWorldApiError):
                prof = await self.pw_client.detail_stats(sid)
            snap = build_pw_match_snapshot(latest, steam_id=sid, profile=prof, detail=det, group_member_steam_ids=mem_sids)
        except PerfectWorldApiError as exc:
            yield event.plain_result(f"完美上局查询失败：{exc}")
            return
        comm = await self.commentary.generate_cs2_commentary(snap, member_user_map=umap, umo=umo)
        av_uri = await fetch_allowlisted_image_data_uri(snap.avatar_url) if not snap.players else None
        spec = PosterRenderSpec("pw-match", render_cs2_match_hud_html(snap, avatar_data_uri=av_uri, commentary=comm), "#match-card", 1120 if snap.players else 980)
        try:
            rendered = await self._render_spec(spec, umo=umo)
        except PosterRenderError as exc:
            yield event.plain_result(f"完美战报海报渲染失败：{exc}")
            return
        yield event.image_result(rendered.image_ref)

    @filter.command("cs每日群报", alias={"CS每日群报", "完美日报"})
    async def cmd_cs_daily_digest(self, event: AstrMessageEvent):
        """生成本群今日完美世界 CS2 每日群报汇总海报（含零 Key AI 卷首导语）"""
        _, _, gid, umo = self._touch_member(event)
        if not gid or not umo:
            yield event.plain_result("请在群聊中使用 /cs每日群报 以汇总本群已绑定成员的今日战绩。")
            return
        bindings = self.storage.list_group_bindings(umo, "pw")
        if not bindings:
            yield event.plain_result("本群暂未有成员绑定完美世界 SteamID64，请先发送 /完美绑定 <SteamID64>。")
            return
        try:
            summary = await build_daily_group_summary(gid, bindings, self.pw_client)
        except PerfectWorldApiError as exc:
            yield event.plain_result(f"CS2 每日群报生成失败：{exc}")
            return
        if not summary.members:
            yield event.plain_result(f"本群已绑定 {len(bindings)} 名成员今日暂无完美世界完赛记录。")
            return
        editorial = await self.commentary.generate_daily_editorial(summary, umo=umo)
        spec = PosterRenderSpec("pw-daily", render_daily_summary_html(summary, commentary=editorial), "#daily-summary-card", 1100)
        try:
            rendered = await self._render_spec(spec, umo=umo)
        except PosterRenderError as exc:
            yield event.plain_result(f"CS2 每日群报渲染失败：{exc}")
            return
        yield event.image_result(rendered.image_ref)

    @filter.command("瓦登录", alias={"掌瓦登录"})
    async def cmd_val_login(self, event: AstrMessageEvent):
        """生成掌上无畏契约 QQ 授权二维码，扫码后持久化凭证于插件数据目录"""
        uid, nick, _, umo = self._touch_member(event)
        if not uid:
            yield event.plain_result("无法获取当前用户标识，请稍后重试。")
            return
        try:
            qr_sess = await start_mval_qr_login(uid)
        except MvalError as exc:
            yield event.plain_result(f"掌瓦登录二维码获取失败：{exc}")
            return
        qr_path = self.storage.renders_dir / f"mval_qr_{int(time.time())}_{uuid.uuid4().hex[:8]}.png"
        qr_path.write_bytes(qr_sess.qr_png)

        async def _poll_qr() -> None:
            try:
                creds = await wait_mval_qr_login(qr_sess)
                self.mval_store.put(uid, creds)
                role_txt = ""
                with suppress(MvalError):
                    r = await self.mval_client.get_main_role(uid)
                    self.storage.upsert_binding(uid, "val", r.role_id or uid, display_name=r.role_name or nick)
                    role_txt = f"（{r.role_name} · {r.tier_text}）"
                if umo:
                    await self.context.send_message(
                        umo,
                        MessageChain().message(f"✅ 掌上无畏契约登录成功{role_txt}！现在可发送 /瓦战绩、/瓦上局 或 /瓦商店。"),
                    )
            except MvalError as exc:
                if umo:
                    with suppress(Exception):
                        await self.context.send_message(umo, MessageChain().message(f"⚠️ 掌瓦扫码未完成：{exc}"))
            finally:
                qr_path.unlink(missing_ok=True)

        task = asyncio.create_task(_poll_qr())
        self._qr_tasks.add(task)
        task.add_done_callback(self._qr_tasks.discard)
        yield event.plain_result("📱 请在 110 秒内使用手机 QQ 扫描下方二维码授权掌上无畏契约：")
        yield event.image_result(str(qr_path))

    @filter.command("瓦战绩")
    async def cmd_val_stats(self, event: AstrMessageEvent):
        """查询无畏契约近十场瑞士极简排位战绩账本（支持掌瓦扫码或 WeGame 国服）"""
        uid, _, _, umo = self._touch_member(event)
        try:
            if self.mval_client.has_active_session(uid):
                snap = await self.mval_client.query_valorant_snapshot(uid, size=10)
            elif self.val_client.configured:
                role = await self.val_client.get_role_info()
                snap = await self.val_client.query_valorant_snapshot(role.subject, role.name or "特工", size=10)
            else:
                yield event.plain_result("请先发送 /瓦登录 使用手机 QQ 扫码绑定掌上无畏契约，或在插件面板配置 wegame_val_cookie。")
                return
        except (MvalError, WeGameApiError) as exc:
            yield event.plain_result(f"无畏契约战绩查询失败：{exc}")
            return
        await prewarm_unknown_hero_avatars("valorant", ((m.agent, m.hero_icon_url) for m in snap.matches), cache_dir=self.avatar_cache_dir)
        spec = PosterRenderSpec("val-ledger", render_valorant_html(snap, cache_dir=self.avatar_cache_dir), "#valorant-card", 1080)
        try:
            rendered = await self._render_spec(spec, umo=umo)
        except PosterRenderError as exc:
            yield event.plain_result(f"无畏契约战绩海报渲染失败：{exc}")
            return
        yield event.image_result(rendered.image_ref)

    @filter.command("瓦上局")
    async def cmd_val_last_match(self, event: AstrMessageEvent):
        """生成无畏契约最新一局 5v5 左右分栏瑞士极简战报海报（含零 Key AI 赛后锐评）"""
        uid, nick, gid, umo = self._touch_member(event)
        try:
            if self.mval_client.has_active_session(uid):
                role, battles = await self.mval_client.get_recent_battles(uid, count=3)
                if not battles:
                    yield event.plain_result("暂无近期无畏契约完赛记录。")
                    return
                b0 = battles[0]
                mid = str(b0.get("match_id") or b0.get("matchId") or "").strip()
                bid = str(b0.get("battle_id") or b0.get("battleId") or "").strip()
                board = await self.mval_client.get_scoreboard(uid, mid or bid, battle_id=bid, scene=role.scene)
                rmap: dict[str, tuple[str, str]] = {role.role_name.strip().casefold(): (uid, nick or role.role_name.split("#", 1)[0])}
                if gid and umo:
                    for b, gnick in self.storage.list_group_bindings(umo, "val"):
                        if b.display_name:
                            rmap[b.display_name.strip().casefold()] = (b.user_id, gnick or b.display_name.split("#", 1)[0])
                snap = self.mval_client.build_match_snapshot(board, b0, group_members_by_riot_key=rmap)
            elif self.val_client.configured:
                role = await self.val_client.get_role_info()
                battles = await self.val_client.get_battle_list(role.subject, size=3)
                if not battles:
                    yield event.plain_result("暂无近期无畏契约完赛记录。")
                    return
                b0 = battles[0]
                eid = self.val_client.event_id_of(b0)
                det = await self.val_client.get_battle_detail(eid, role.subject)
                snap = await self.val_client.build_match_snapshot(det, event_id=eid, group_members_by_subject={role.subject: (uid, nick or "特工")}, fallback_battle=b0)
            else:
                yield event.plain_result("请先发送 /瓦登录 扫码授权掌上无畏契约，或在插件面板配置 wegame_val_cookie。")
                return
        except (MvalError, WeGameApiError) as exc:
            yield event.plain_result(f"无畏契约上局查询失败：{exc}")
            return
        await prewarm_unknown_hero_avatars("valorant", ((p.hero, p.hero_icon_url) for p in snap.players), cache_dir=self.avatar_cache_dir)
        comm = await self.commentary.generate_riot_commentary(snap, umo=umo)
        spec = PosterRenderSpec("val-match", render_riot_cn_match_html(snap, commentary=comm, cache_dir=self.avatar_cache_dir), "#riot-cn-match-card", 1200)
        try:
            rendered = await self._render_spec(spec, umo=umo)
        except PosterRenderError as exc:
            yield event.plain_result(f"无畏契约战报渲染失败：{exc}")
            return
        yield event.image_result(rendered.image_ref)

    @filter.command("瓦商店", alias={"掌瓦商店"})
    async def cmd_val_shop(self, event: AstrMessageEvent):
        """查询无畏契约今日每日商店与夜市折扣海报"""
        uid, _, _, umo = self._touch_member(event)
        try:
            shop = await self.mval_client.get_daily_shop(uid)
        except MvalError as exc:
            yield event.plain_result(f"每日商店查询失败：{exc}")
            return
        spec = PosterRenderSpec("val-shop", render_val_shop_html(shop), "#poster-card", 980)
        try:
            rendered = await self._render_spec(spec, umo=umo)
        except PosterRenderError as exc:
            yield event.plain_result(f"每日商店海报渲染失败：{exc}")
            return
        yield event.image_result(rendered.image_ref)

    async def _search_and_pick_lol_profile(self, raw_query: str):
        parts = raw_query.split(maxsplit=1)
        area_filter: int | None = None
        nick_query = raw_query
        if len(parts) == 2:
            resolved = resolve_lol_area(parts[0])
            if resolved is not None:
                area_filter, _ = resolved
                nick_query = parts[1].strip()
        profiles = await self.lol_client.search_player(nick_query)
        if area_filter is not None:
            profiles = [p for p in profiles if p.area_id == area_filter]
        if not profiles:
            raise WeGameApiError("未查到匹配的英雄联盟国服召唤师，请核对大区与召唤师名（支持 昵称#编号）")
        profiles.sort(key=lambda p: p.level, reverse=True)
        return profiles[0]

    @filter.command("lol绑定", alias={"LOL绑定"})
    async def cmd_lol_bind(self, event: AstrMessageEvent):
        """绑定英雄联盟国服召唤师账号（示例：/lol绑定 艾欧尼亚 听风吟剑#10248）"""
        uid, _, _, _ = self._touch_member(event)
        raw = _extract_tail(event, ("lol绑定", "LOL绑定"))
        if not raw:
            yield event.plain_result("用法：/lol绑定 [大区] <召唤师名#编号>\n示例：/lol绑定 艾欧尼亚 听风吟剑#10248")
            return
        try:
            prof = await self._search_and_pick_lol_profile(raw)
        except WeGameApiError as exc:
            yield event.plain_result(f"英雄联盟绑定失败：{exc}")
            return
        self.storage.upsert_binding(
            uid, "lol", prof.openid, display_name=prof.display_name,
            extra={"area_id": prof.area_id, "area_name": prof.area_name, "level": prof.level},
        )
        yield event.plain_result(
            f"✅ 已绑定英雄联盟国服：{prof.display_name}（{prof.area_name} · Lv.{prof.level}）\n"
            "可发送 /lol战绩 查看近期战绩账本，或发送 /lol上局 生成 5v5 左右分栏战报海报！"
        )

    @filter.command("lol战绩", alias={"LOL战绩"})
    async def cmd_lol_stats(self, event: AstrMessageEvent):
        """查询英雄联盟国服近期战绩账本海报（内置 173 英雄离线高清头像）"""
        uid, _, _, umo = self._touch_member(event)
        raw = _extract_tail(event, ("lol战绩", "LOL战绩"))
        try:
            if raw:
                p = await self._search_and_pick_lol_profile(raw)
                area_id, openid, name, level = p.area_id, p.openid, p.display_name, p.level
            else:
                b = self.storage.get_binding(uid, "lol")
                if b is None:
                    yield event.plain_result("你尚未绑定英雄联盟账号，请先发送 /lol绑定 [大区] <召唤师名>")
                    return
                area_id = int(b.extra.get("area_id") or 1)
                openid, name, level = b.account_id, b.display_name or "召唤师", int(b.extra.get("level") or 0)
            snap = await self.lol_client.query_stats_snapshot(area_id, openid, name, level=level, count=8)
        except WeGameApiError as exc:
            yield event.plain_result(f"英雄联盟战绩查询失败：{exc}")
            return
        spec = PosterRenderSpec("lol-ledger", render_lol_stats_html(snap, cache_dir=self.avatar_cache_dir), "#lol-stats-card", 1080)
        try:
            rendered = await self._render_spec(spec, umo=umo)
        except PosterRenderError as exc:
            yield event.plain_result(f"英雄联盟战绩渲染失败：{exc}")
            return
        yield event.image_result(rendered.image_ref)

    @filter.command("lol上局", alias={"LOL上局"})
    async def cmd_lol_last_match(self, event: AstrMessageEvent):
        """生成英雄联盟最新一局 5v5 左右分栏瑞士极简战报海报（含零 Key AI 赛后锐评）"""
        uid, nick, gid, umo = self._touch_member(event)
        raw = _extract_tail(event, ("lol上局", "LOL上局"))
        try:
            if raw:
                p = await self._search_and_pick_lol_profile(raw)
                area_id, openid, name = p.area_id, p.openid, p.display_name
            else:
                b = self.storage.get_binding(uid, "lol")
                if b is None:
                    yield event.plain_result("你尚未绑定英雄联盟账号，请先发送 /lol绑定 [大区] <召唤师名>")
                    return
                area_id = int(b.extra.get("area_id") or 1)
                openid, name = b.account_id, b.display_name or nick or "召唤师"
            battles = await self.lol_client.get_battle_list(area_id, openid, count=3)
            if not battles:
                yield event.plain_result("暂无近期英雄联盟完赛记录。")
                return
            b0 = battles[0]
            gid_match = str(b0.get("game_id") or "").strip()
            detail = await self.lol_client.get_battle_detail(area_id, openid, gid_match)
            omap: dict[str, tuple[str, str]] = {openid: (uid, nick or name.split("#", 1)[0])}
            if gid and umo:
                for gb, gnick in self.storage.list_group_bindings(umo, "lol"):
                    omap[gb.account_id] = (gb.user_id, gnick or gb.display_name.split("#", 1)[0])
            snap = self.lol_client.build_match_snapshot(detail, area_id=area_id, group_members_by_openid=omap, fallback_battle=b0)
        except WeGameApiError as exc:
            yield event.plain_result(f"英雄联盟上局查询失败：{exc}")
            return
        comm = await self.commentary.generate_riot_commentary(snap, umo=umo)
        spec = PosterRenderSpec("lol-match", render_riot_cn_match_html(snap, commentary=comm, cache_dir=self.avatar_cache_dir), "#riot-cn-match-card", 1200)
        try:
            rendered = await self._render_spec(spec, umo=umo)
        except PosterRenderError as exc:
            yield event.plain_result(f"英雄联盟战报渲染失败：{exc}")
            return
        yield event.image_result(rendered.image_ref)

    @filter.command("开启战报播报")
    async def cmd_enable_broadcast(self, event: AstrMessageEvent):
        """在当前群聊开启 5E / 完美世界 / 无畏契约 / 英雄联盟赛后自动战报海报播报"""
        _, _, gid, umo = self._touch_member(event)
        if not gid or not umo:
            yield event.plain_result("请在需要自动播报的群聊中发送 /开启战报播报。")
            return
        self.storage.set_broadcast_enabled(umo, gid, True)
        await self._seed_group_latest_matches(umo)
        self._start_poller_if_loop_running()
        yield event.plain_result("✅ 已为本群开启赛后自动战报播报！本群已绑定成员的新完赛对局将自动合并生成瑞士极简海报。")

    @filter.command("关闭战报播报")
    async def cmd_disable_broadcast(self, event: AstrMessageEvent):
        """在当前群聊关闭赛后自动战报海报播报"""
        _, _, gid, umo = self._touch_member(event)
        if not gid or not umo:
            yield event.plain_result("请在群聊中发送 /关闭战报播报。")
            return
        self.storage.set_broadcast_enabled(umo, gid, False)
        yield event.plain_result("⏸️ 已为本群关闭赛后自动战报播报。")

    @filter.command("关闭锐评")
    async def cmd_disable_commentary(self, event: AstrMessageEvent):
        """关闭针对你个人的赛后 AI 锐评"""
        uid, _, _, _ = self._touch_member(event)
        self.storage.set_commentary_enabled(uid, False)
        yield event.plain_result("🔕 已关闭你的赛后 AI 锐评；随时可发送 /开启锐评 恢复。")

    @filter.command("开启锐评")
    async def cmd_enable_commentary(self, event: AstrMessageEvent):
        """开启针对你个人的赛后 AI 锐评"""
        uid, _, _, _ = self._touch_member(event)
        self.storage.set_commentary_enabled(uid, True)
        yield event.plain_result("🔔 已恢复你的赛后 AI 锐评！")

    async def _send_broadcast_poster(self, umo: str, caption: str, spec: PosterRenderSpec) -> None:
        rendered = await self._render_spec(spec, umo=umo)
        chain = MessageChain().message(caption + "\n")
        if rendered.is_url:
            chain = chain.url_image(rendered.image_ref)
        else:
            chain = chain.file_image(rendered.image_ref)
        await self.context.send_message(umo, chain)

    async def _seed_group_latest_matches(self, umo: str) -> None:
        """Mark currently visible latest matches as seen when enabling broadcast to avoid history spam."""
        for b, _ in self.storage.list_group_bindings(umo, "fivee"):
            with suppress(FiveEQueryError):
                ms = await self.fivee_client.matches(b.account_id)
                self.storage.mark_match_notified(umo, "fivee", [m.match_id for m in ms[:3]])
        if self.pw_client.configured:
            for b, _ in self.storage.list_group_bindings(umo, "pw"):
                with suppress(PerfectWorldApiError):
                    ms_pw = await self.pw_client.match_list(b.account_id, page_size=3)
                    self.storage.mark_match_notified(umo, "pw", [str(m.get("matchId") or "") for m in ms_pw])
        if self.lol_client.configured:
            for b, _ in self.storage.list_group_bindings(umo, "lol"):
                with suppress(WeGameApiError):
                    aid = int(b.extra.get("area_id") or 1)
                    bs = await self.lol_client.get_battle_list(aid, b.account_id, count=3)
                    self.storage.mark_match_notified(umo, "lol", [str(x.get("game_id") or "") for x in bs])
        for b, _ in self.storage.list_group_bindings(umo, "val"):
            if self.mval_client.has_active_session(b.user_id):
                with suppress(MvalError):
                    _, vbs = await self.mval_client.get_recent_battles(b.user_id, count=3)
                    self.storage.mark_match_notified(
                        umo, "val", [str(x.get("match_id") or x.get("battle_id") or "") for x in vbs]
                    )

    async def _broadcast_poll_loop(self) -> None:
        await asyncio.sleep(15.0)
        while not self._closing:
            interval = max(45, int(self.config.get("broadcast_poll_interval_seconds", 90) or 90))
            if bool(self.config.get("enable_auto_broadcast", True)):
                for grp in self.storage.list_enabled_broadcast_groups():
                    if self._closing:
                        return
                    with suppress(Exception):
                        await self._poll_one_group(grp.group_umo)
            await asyncio.sleep(float(interval))

    async def _poll_one_group(self, umo: str) -> None:
        now_ts = int(time.time())
        fe_bindings = self.storage.list_group_bindings(umo, "fivee")
        if fe_bindings:
            mem_doms = {b.account_id.casefold() for b, _ in fe_bindings}
            disp_map = {b.account_id.casefold(): (b.display_name or n) for b, n in fe_bindings if (b.display_name or n)}
            umap = {b.account_id.casefold(): b.user_id for b, _ in fe_bindings}
            for b, _ in fe_bindings:
                with suppress(FiveEQueryError):
                    ms = await self.fivee_client.matches(b.account_id)
                    if not ms or (now_ts - ms[0].ended_at) > 7200:
                        continue
                    m0 = ms[0]
                    if self.storage.is_match_notified(umo, "fivee", m0.match_id):
                        continue
                    self.storage.mark_match_notified(umo, "fivee", [m0.match_id])
                    try:
                        snap = await self.fivee_client.match_detail(
                            m0.match_id, fallback_match=m0, primary_domain=b.account_id,
                            primary_name=b.display_name, group_member_domains=mem_doms, domain_display_names=disp_map,
                        )
                    except FiveEQueryError:
                        snap = build_fivee_history(FiveEPlayer(b.account_id, b.display_name or b.account_id), (m0,), limit=1).matches[0]
                    comm = await self.commentary.generate_cs2_commentary(snap, member_user_map=umap, umo=umo)
                    spec = PosterRenderSpec("fivee-auto", render_cs2_match_hud_html(snap, commentary=comm), "#match-card", 1120 if snap.players else 980)
                    await self._send_broadcast_poster(umo, f"⚔️ [5E 赛后战报] {snap.map_name}｜{snap.result_label}", spec)

        pw_bindings = self.storage.list_group_bindings(umo, "pw") if self.pw_client.configured else []
        if pw_bindings:
            mem_sids = {b.account_id for b, _ in pw_bindings}
            umap_pw = {b.account_id: b.user_id for b, _ in pw_bindings}
            for b, _ in pw_bindings:
                with suppress(PerfectWorldApiError):
                    rows = await self.pw_client.match_list(b.account_id, page_size=2)
                    if not rows:
                        continue
                    mid = str(rows[0].get("matchId") or "").strip()
                    if not mid or self.storage.is_match_notified(umo, "pw", mid):
                        continue
                    self.storage.mark_match_notified(umo, "pw", [mid])
                    det = await self.pw_client.match_detail(mid)
                    snap_pw = build_pw_match_snapshot(rows[0], steam_id=b.account_id, detail=det, group_member_steam_ids=mem_sids)
                    comm_pw = await self.commentary.generate_cs2_commentary(snap_pw, member_user_map=umap_pw, umo=umo)
                    spec_pw = PosterRenderSpec("pw-auto", render_cs2_match_hud_html(snap_pw, commentary=comm_pw), "#match-card", 1120)
                    await self._send_broadcast_poster(umo, f"⚔️ [完美世界战报] {snap_pw.map_name}｜{snap_pw.team1_score}:{snap_pw.team2_score}", spec_pw)

        lol_bindings = self.storage.list_group_bindings(umo, "lol") if self.lol_client.configured else []
        if lol_bindings:
            omap = {b.account_id: (b.user_id, n or b.display_name.split("#", 1)[0]) for b, n in lol_bindings}
            for b, _ in lol_bindings:
                with suppress(WeGameApiError):
                    aid = int(b.extra.get("area_id") or 1)
                    bs = await self.lol_client.get_battle_list(aid, b.account_id, count=2)
                    if not bs:
                        continue
                    gid_m = str(bs[0].get("game_id") or "").strip()
                    if not gid_m or self.storage.is_match_notified(umo, "lol", gid_m):
                        continue
                    self.storage.mark_match_notified(umo, "lol", [gid_m])
                    det_l = await self.lol_client.get_battle_detail(aid, b.account_id, gid_m)
                    snap_l = self.lol_client.build_match_snapshot(det_l, area_id=aid, group_members_by_openid=omap, fallback_battle=bs[0])
                    comm_l = await self.commentary.generate_riot_commentary(snap_l, umo=umo)
                    spec_l = PosterRenderSpec("lol-auto", render_riot_cn_match_html(snap_l, commentary=comm_l, cache_dir=self.avatar_cache_dir), "#riot-cn-match-card", 1200)
                    await self._send_broadcast_poster(umo, f"⚔️ [英雄联盟战报] {snap_l.map_name}｜{snap_l.team1_score}:{snap_l.team2_score}", spec_l)

        val_bindings = self.storage.list_group_bindings(umo, "val")
        if val_bindings:
            rmap = {
                b.display_name.strip().casefold(): (b.user_id, n or b.display_name.split("#", 1)[0])
                for b, n in val_bindings
                if b.display_name
            }
            for b, _ in val_bindings:
                if not self.mval_client.has_active_session(b.user_id):
                    continue
                with suppress(MvalError):
                    role, vbs = await self.mval_client.get_recent_battles(b.user_id, count=2)
                    if not vbs:
                        continue
                    vb0 = vbs[0]
                    vmid = str(vb0.get("match_id") or vb0.get("matchId") or "").strip()
                    vbid = str(vb0.get("battle_id") or vb0.get("battleId") or "").strip()
                    dedup_key = vmid or vbid
                    if not dedup_key or self.storage.is_match_notified(umo, "val", dedup_key):
                        continue
                    self.storage.mark_match_notified(umo, "val", [x for x in (vmid, vbid) if x])
                    board = await self.mval_client.get_scoreboard(b.user_id, dedup_key, battle_id=vbid, scene=role.scene)
                    snap_v = self.mval_client.build_match_snapshot(board, vb0, group_members_by_riot_key=rmap)
                    comm_v = await self.commentary.generate_riot_commentary(snap_v, umo=umo)
                    spec_v = PosterRenderSpec("val-auto", render_riot_cn_match_html(snap_v, commentary=comm_v, cache_dir=self.avatar_cache_dir), "#riot-cn-match-card", 1200)
                    await self._send_broadcast_poster(umo, f"⚔️ [无畏契约战报] {snap_v.map_name}｜{snap_v.team1_score}:{snap_v.team2_score}", spec_v)
