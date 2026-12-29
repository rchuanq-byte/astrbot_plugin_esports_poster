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

            ev_help = AstrMessageEvent("/电竞帮助")
            help_out = [r async for r in plugin.cmd_esports_help(ev_help)]
            assert "极简电竞战报海报" in help_out[0]["text"]

            ev_pw = AstrMessageEvent("/完美绑定 76561198012345678")
            pw_out = [r async for r in plugin.cmd_pw_bind(ev_pw)]
            assert "已绑定完美世界" in pw_out[0]["text"]

            ev_opt = AstrMessageEvent("/关闭锐评")
            opt_out = [r async for r in plugin.cmd_disable_commentary(ev_opt)]
            assert "已关闭" in opt_out[0]["text"]
        finally:
            await plugin.terminate()
            StarTools._override_dir = None

    asyncio.run(_run())
