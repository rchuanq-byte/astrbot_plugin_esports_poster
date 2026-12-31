"""Tests for SQLite storage, 5E/PW/Riot builders, AI commentary guard, and EsportsPosterPlugin."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

from astrbot.api.event import AstrMessageEvent
from astrbot.api.star import Context, StarTools

from astrbot_plugin_esports_poster.core.commentary import EsportsCommentaryService
from astrbot_plugin_esports_poster.core.demo_data import build_demo_cs2_match
from astrbot_plugin_esports_poster.core.fivee_client import (
    FiveEClient,
    build_fivee_match_detail,
    normalize_fivee_matches,
)
from astrbot_plugin_esports_poster.core.pw_client import (
    build_pw_stats_snapshot,
    validate_steam_id64,
)
from astrbot_plugin_esports_poster.core.storage import EsportsStorage, JsonCredentialStore
from astrbot_plugin_esports_poster.core.wegame_client import resolve_lol_area
from astrbot_plugin_esports_poster.main import EsportsPosterPlugin


def test_storage_bindings_dedup_and_credential_store(tmp_path: Path) -> None:
    st = EsportsStorage(tmp_path / "data")
    st.upsert_binding("u1", "fivee", "niko_dom", display_name="NiKo")
    st.register_group_member("umo:g1", "g1", "u1", "阿泽")
    grp_rows = st.list_group_bindings("umo:g1", "fivee")
    assert len(grp_rows) == 1 and grp_rows[0][0].account_id == "niko_dom"

    assert not st.is_match_notified("umo:g1", "fivee", "m100")
    st.mark_match_notified("umo:g1", "fivee", ["m100"])
    assert st.is_match_notified("umo:g1", "fivee", "m100")

    assert st.is_commentary_enabled("u1")
    st.set_commentary_enabled("u1", False)
    assert not st.is_commentary_enabled("u1")

    cred = JsonCredentialStore(tmp_path / "data" / "mval.json")
    cred.put("u1", {"userId": "101", "ct": "tok_abc"})
    assert cred.get("u1") == {"userId": "101", "ct": "tok_abc"}


def test_fivee_pii_strip_pw_and_lol_area_parsers() -> None:
    assert validate_steam_id64("76561198012345678") == "76561198012345678"
    assert validate_steam_id64("12345") is None
    assert resolve_lol_area("电一") == (1, "艾欧尼亚")
    assert resolve_lol_area("峡谷") == (31, "峡谷之巅")

    norm = normalize_fivee_matches(
        [{"match_id": "g152-m1", "end_time": 1767000000, "map_name": "荒漠迷城", "is_win": 1, "group1_all_score": 13, "group2_all_score": 9, "kill": 24, "assist": 4, "death": 14, "rating": "1.35", "elo": 2100, "change_elo": 22, "is_mvp": 1}],
        now=1767000500,
    )
    assert len(norm) == 1 and norm[0].result == "win" and norm[0].own_score == 13

    raw_det = {
        "has_side_data_and_rating2": True,
        "main": {"match_code": "g152-m1", "server_ip": "10.20.30.40", "group1_all_score": 13, "group2_all_score": 9, "end_time": 1767000000, "map": "de_mirage"},
        "group_1": [{"fight": {"kill": 24, "assist": 4, "death": 14, "rating2": "1.38", "adr": 96.5}, "sts": {"elo": 2122, "change_elo": 22}, "user_info": {"user_data": {"uid": "1", "username": "阿泽", "domain": "aze", "secret_phone": "1380000"}}}],
        "group_2": [{"fight": {"kill": 16, "assist": 3, "death": 18, "rating2": "0.92", "adr": 70.1}, "sts": {"elo": 2050, "change_elo": -18}, "user_info": {"user_data": {"uid": "2", "username": "对手", "domain": "opp"}}}],
    }
    clean = FiveEClient._strip_detail_pii(raw_det)
    assert "server_ip" not in clean["main"]
    assert "secret_phone" not in clean["group_1"][0]["user_info"]["user_data"]
    snap = build_fivee_match_detail(clean, match_id="g152-m1", primary_domain="aze")
    assert len(snap.players) == 2 and snap.team1_score == "13"
    pw_st = build_pw_stats_snapshot({"steamId": "76561198000000101", "name": "阿泽", "pvpScore": 2240, "pwRating": 1.32, "winRate": 0.56, "kills": 120, "deaths": 90})
    assert pw_st.score == "2240" and pw_st.win_rate == "56.0%"



class _FakeProvider:
    def __init__(self) -> None:
        self.calls = 0

    async def text_chat(self, prompt: str = "", system_prompt: str = "", **kwargs) -> Any:
        self.calls += 1
        if self.calls == 1:
            # First call deliberately attempts forbidden score/outcome hallucination -> must be rejected!
            bad = '{"comments":[{"steam_id":"76561198000000101","comment":"13:9轻松赢下对局"},{"steam_id":"76561198000000102","comment":"13:9胜利躺赢"}]}'
            return SimpleNamespace(completion_text=bad)
        good = (
            '{"comments":['
            '{"steam_id":"76561198000000101","comment":"首杀效率拉满，突破火力覆盖全场。"},'
            '{"steam_id":"76561198000000102","comment":"中路道具衔接扎实，补枪节奏稳定。"}'
            "]}"
        )
        return SimpleNamespace(completion_text=good)


def test_zero_key_commentary_fact_guard_and_plugin_lifecycle(tmp_path: Path) -> None:
    async def _run() -> None:
        StarTools._override_dir = tmp_path
        provider = _FakeProvider()
        ctx = Context(provider=provider)
        plugin = EsportsPosterPlugin(ctx, config={"prefer_local_playwright": False, "enable_auto_broadcast": False})
        try:
            snap, _ = build_demo_cs2_match(win=True)
            comm_svc = EsportsCommentaryService(ctx, plugin.storage, enabled=True)
            comm = await comm_svc.generate_cs2_commentary(snap)
            assert comm is not None and provider.calls == 2
            assert "首杀效率拉满" in comm and "13:9" not in comm

            ev_demo = AstrMessageEvent("/战报预览 lol")
            demo_out = [r async for r in plugin.cmd_esports_demo(ev_demo)]
            assert len(demo_out) == 2 and demo_out[1]["type"] == "image"
            demo_txt = demo_out[0]["text"]
            assert (
                "觉得海报好看的话，欢迎去 GitHub 点颗 Star 支持后续更新："
                "https://github.com/rchuanq-byte/astrbot_plugin_esports_poster"
            ) in demo_txt
            assert "**" not in demo_txt

            # Regular commands and broadcasts must NEVER spam the GitHub Star prompt or raw '**' bold markers
            regular_outputs: list[dict[str, str]] = []
            regular_outputs.extend([r async for r in plugin.cmd_esports_help(AstrMessageEvent("/电竞帮助"))])
            regular_outputs.extend([r async for r in plugin.cmd_pw_bind(AstrMessageEvent("/完美绑定 76561198012345678"))])
            regular_outputs.extend([r async for r in plugin.cmd_pw_stats(AstrMessageEvent("/完美战绩"))])
            regular_outputs.extend([r async for r in plugin.cmd_val_stats(AstrMessageEvent("/瓦战绩"))])
            regular_outputs.extend([r async for r in plugin.cmd_val_shop(AstrMessageEvent("/瓦商店"))])
            regular_outputs.extend([r async for r in plugin.cmd_lol_stats(AstrMessageEvent("/lol战绩"))])
            regular_outputs.extend([r async for r in plugin.cmd_enable_broadcast(AstrMessageEvent("/开启战报播报"))])
            regular_outputs.extend([r async for r in plugin.cmd_disable_broadcast(AstrMessageEvent("/关闭战报播报"))])
            regular_outputs.extend([r async for r in plugin.cmd_disable_commentary(AstrMessageEvent("/关闭锐评"))])
            regular_outputs.extend([r async for r in plugin.cmd_enable_commentary(AstrMessageEvent("/开启锐评"))])

            from astrbot_plugin_esports_poster.core.demo_data import build_demo_poster_spec
            from astrbot_plugin_esports_poster.core.fivee_client import FiveEPlayer

            async def _fake_resolve(sel: str) -> FiveEPlayer:
                return FiveEPlayer(domain="niko", name="NiKo")

            async def _fake_matches(dom: str):
                return normalize_fivee_matches(
                    [{"match_id": "g152-m9", "end_time": 1767000000, "map_name": "荒漠迷城", "is_win": 1, "group1_all_score": 13, "group2_all_score": 9, "kill": 24, "assist": 4, "death": 14, "rating": "1.35"}],
                    now=1767000500,
                )

            plugin.fivee_client.resolve_player = _fake_resolve  # type: ignore[method-assign]
            plugin.fivee_client.matches = _fake_matches  # type: ignore[method-assign]
            fe_stats_out = [r async for r in plugin.cmd_fivee_stats(AstrMessageEvent("/5e战绩 NiKo"))]
            assert len(fe_stats_out) == 1 and fe_stats_out[0]["type"] == "image"
            regular_outputs.extend(fe_stats_out)

            _, b_spec = build_demo_poster_spec("cs2")
            await plugin._send_broadcast_poster("umo:g1", "⚔️ [5E 赛后战报] 荒漠迷城｜胜利", b_spec)
            assert len(ctx.sent_messages) == 1
            for kind_part, val_part in ctx.sent_messages[0][1].parts:
                if kind_part == "plain":
                    assert "github.com" not in val_part and "点颗 Star" not in val_part and "**" not in val_part

            for item in regular_outputs:
                if item.get("type") == "plain":
                    txt = item["text"]
                    assert "github.com" not in txt, f"Unexpected GitHub URL spam in regular command: {txt}"
                    assert "点颗 Star" not in txt, f"Unexpected Star prompt in regular command: {txt}"
                    assert "**" not in txt, f"Forbidden Markdown ** in QQ plain text: {txt}"
        finally:
            await plugin.terminate()
            StarTools._override_dir = None

    asyncio.run(_run())
