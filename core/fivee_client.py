"""Zero-token async aiohttp client for 5EPlay public CS2 stats, match history, and 10p scoreboards."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import math
import re
import time
from typing import Any

import aiohttp

from .models import (
    MatchHistorySnapshot,
    MatchPlayerSnapshot,
    MatchResult,
    MatchSnapshot,
)

_DETAIL_URL = "https://gate.5eplay.com/crane/http/api/data/match/"
_SEARCH_URL = "https://arena.5eplay.com/api/search/player/1/16"
_STEAM_LOOKUP_URL = "https://api-client-arena.5eplay.com/api/user/steam_username/"
_HISTORY_URL = "https://app.5eplay.com/api/csgo/match_data/match_list"
_STEAM_ID64 = re.compile(r"7656119[0-9]{10}")
_DOMAIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_MATCH_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_@.-]{0,127}")
_MAX_BYTES = 512 * 1024
_CHINA_TIME = timezone(timedelta(hours=8))
_RESULTS: dict[int, tuple[MatchResult, str]] = {
    1: ("win", "胜利"),
    0: ("loss", "失败"),
    -1: ("draw", "平局"),
}

_SKIP_1V1_GAME_TYPES = frozenset({"battle1v1", "battlepug", "dm", "warmup"})
_SKIP_1V1_MATCH_TYPES = frozenset({"30", "31"})
_UNRANKED_5V5_GAME_TYPES = frozenset({"pug_n", "nvn_custom"})
_UNRANKED_5V5_MATCH_TYPES = frozenset({"1", "37"})
_UNRANKED_5V5_MODES = frozenset({"对战匹配", "自定义约战", "约战"})
_MAP_NAMES: dict[str, str] = {
    "de_dust2": "Dust2",
    "de_mirage": "Mirage",
    "de_inferno": "Inferno",
    "de_ancient": "Ancient",
    "de_anubis": "Anubis",
    "de_nuke": "Nuke",
    "de_vertigo": "Vertigo",
    "de_overpass": "Overpass",
    "de_train": "Train",
    "de_cache": "Cache",
}


class FiveEQueryError(ValueError):
    """User-safe error for 5EPlay public queries."""


@dataclass(frozen=True, slots=True)
class FiveEPlayer:
    domain: str
    name: str


@dataclass(frozen=True, slots=True)
class FiveECompletedMatch:
    match_id: str
    ended_at: int
    map_name: str
    mode: str
    result: MatchResult
    result_label: str
    own_score: int | None
    opponent_score: int | None
    kills: int | None
    assists: int | None
    deaths: int | None
    rating: float | None
    elo: int | None
    elo_change: int | None
    mvp: bool
    rws: float | None = None
    level_name: str = ""
    svp: bool = False
    map_desc: str = ""
    duration_minutes: int | None = None


def _text(value: Any, fallback: str = "", limit: int = 72) -> str:
    if not isinstance(value, str):
        return fallback
    return " ".join(value.split())[:limit] or fallback


def _int(value: Any, low: int, high: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    text = str(value).strip()
    if not re.fullmatch(r"-?[0-9]{1,12}", text):
        return None
    number = int(text)
    return number if low <= number <= high else None


def _finite_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        num = float(str(value).strip())
    except (TypeError, ValueError, OverflowError):
        return None
    return num if math.isfinite(num) else None


def _elo_int(value: Any, low: int, high: int) -> int | None:
    direct = _int(value, low, high)
    if direct is not None:
        return direct
    num = _finite_float(value)
    if num is None:
        return None
    rounded = int(round(num))
    return rounded if low <= rounded <= high else None


def _rating(value: Any) -> float | None:
    val = _finite_float(value)
    return val if val is not None and 0 < val <= 20 else None


def _rws(value: Any) -> float | None:
    val = _finite_float(value)
    return val if val is not None and 0 <= val <= 100 else None


def _signed(number: int | None) -> str:
    if number is None:
        return "-"
    return f"{number:+d}" if number else "0"


def is_default_fivee_placeholder_name(player_name: str, domain: str) -> bool:
    cleaned = player_name.strip()
    dom = domain.strip().casefold()
    return bool(cleaned and dom and cleaned.casefold() == f"用户{dom}")


def normalize_fivee_matches(rows: list[Any], *, now: int) -> tuple[FiveECompletedMatch, ...]:
    matches: dict[str, FiveECompletedMatch] = {}
    for row in rows[:100]:
        if not isinstance(row, dict):
            continue
        match_id = row.get("match_id")
        ended_at = _int(row.get("end_time"), 1, now + 120)
        if not isinstance(match_id, str) or not _MATCH_ID.fullmatch(match_id) or ended_at is None or _int(row.get("abort_match"), 0, 1) == 1:
            continue
        mode = _text(row.get("match_name"), "5E 对战", 40)
        game_type = _text(row.get("game_type"), "", 32).casefold()
        match_type = str(row.get("match_type") or "").strip()
        if game_type in _SKIP_1V1_GAME_TYPES or match_type in _SKIP_1V1_MATCH_TYPES or "1v1" in mode.casefold():
            continue
        result_code = _int(row.get("is_win"), -1, 1)
        result, label = _RESULTS[result_code] if result_code is not None else ("finished", "已结束")
        left = _int(row.get("group1_all_score"), 0, 999)
        right = _int(row.get("group2_all_score"), 0, 999)
        own, other = None, None
        if left is not None and right is not None:
            if result == "win" and left != right:
                own, other = max(left, right), min(left, right)
            elif result == "loss" and left != right:
                own, other = min(left, right), max(left, right)
            elif result == "draw" and left == right:
                own, other = left, right
        unranked = game_type in _UNRANKED_5V5_GAME_TYPES or match_type in _UNRANKED_5V5_MATCH_TYPES or mode in _UNRANKED_5V5_MODES
        if unranked:
            elo, change = None, None
        else:
            elo = _elo_int(row.get("elo"), 1, 100_000)
            origin_elo = _elo_int(row.get("origin_elo"), 1, 100_000)
            change = _elo_int(row.get("change_elo"), -100_000, 100_000)
            if elo is None and change == 0:
                change = None
            elif elo is not None and change is not None and origin_elo is not None and elo == origin_elo:
                elo = max(1, elo + change)
        started_at = _int(row.get("start_time"), 1, ended_at)
        dur_min = max(1, int(round((ended_at - started_at) / 60))) if started_at is not None and 60 <= ended_at - started_at <= 14400 else None
        item = FiveECompletedMatch(
            match_id, ended_at, _text(row.get("map_name"), "未知地图", 40), mode,
            result, label, own, other,
            _int(row.get("kill"), 0, 999), _int(row.get("assist"), 0, 999), _int(row.get("death"), 0, 999),
            _rating(row.get("rating")), elo, change, _int(row.get("is_mvp"), 0, 1) == 1,
            rws=_rws(row.get("rws")), level_name=_text(row.get("level_name"), "", 16),
            svp=_int(row.get("is_svp"), 0, 1) == 1, map_desc=_text(row.get("map_desc"), "", 32),
            duration_minutes=dur_min,
        )
        cur = matches.get(match_id)
        if cur is None or ended_at > cur.ended_at:
            matches[match_id] = item
    return tuple(sorted(matches.values(), key=lambda r: (r.ended_at, r.match_id), reverse=True))


def _fivee_match_snapshot(player: FiveEPlayer, match: FiveECompletedMatch) -> MatchSnapshot:
    def show(v: int | None) -> str:
        return "-" if v is None else str(v)

    return MatchSnapshot(
        match_id=match.match_id,
        steam_id=player.domain,
        name=player.name,
        avatar_url="",
        map_name=match.map_name,
        mode=match.mode,
        result=match.result,
        result_label=match.result_label,
        own_score=show(match.own_score),
        opponent_score=show(match.opponent_score),
        team1_score="-",
        team2_score="-",
        team1_name=match.level_name,
        team2_name=player.domain,
        kills=show(match.kills),
        assists=show(match.assists),
        deaths=show(match.deaths),
        kd=f"{match.kills / max(match.deaths, 1):.2f}" if match.kills is not None and match.deaths is not None else "-",
        rating="-" if match.rating is None else f"{match.rating:.2f}",
        we="-" if match.rws is None else f"{match.rws:.1f}",
        pvp_score=show(match.elo),
        score_change=_signed(match.elo_change),
        duration="-" if match.duration_minutes is None else f"{match.duration_minutes} 分钟",
        ended_at=datetime.fromtimestamp(match.ended_at, _CHINA_TIME).strftime("%Y-%m-%d %H:%M"),
        k4="-",
        k5="-",
        mvp=match.mvp,
        players=(),
        source="fivee",
        svp=match.svp,
        rank_label=match.level_name,
    )


def build_fivee_history(
    player: FiveEPlayer,
    matches: tuple[FiveECompletedMatch, ...],
    *,
    limit: int = 10,
) -> MatchHistorySnapshot:
    selected = matches[:limit]
    wins = sum(m.result == "win" for m in selected)
    losses = sum(m.result == "loss" for m in selected)
    draws = sum(m.result == "draw" for m in selected)
    ratings = [m.rating for m in selected if m.rating is not None]
    changes = [m.elo_change for m in selected if m.elo_change is not None]
    known = wins + losses + draws
    return MatchHistorySnapshot(
        steam_id="",
        name=player.name,
        avatar_url="",
        total=len(selected),
        wins=wins,
        losses=losses,
        draws=draws,
        win_rate=f"{100 * wins / known:.1f}%" if known else "-",
        avg_rating=f"{sum(ratings) / len(ratings):.2f}" if ratings else "-",
        elo_change=_signed(sum(changes)) if changes else "-",
        matches=tuple(_fivee_match_snapshot(player, m) for m in selected),
        source="fivee",
        player_id=player.domain,
    )


def _fe_pct(val: Any) -> str:
    num = _finite_float(val)
    if num is None or num <= 0:
        return "-"
    if num <= 1.0:
        num *= 100.0
    return f"{num:.0f}%" if num <= 100 else "-"


def _fe_pos_int(fight: dict[str, Any], *keys: str) -> str:
    for k in keys:
        v = _int(fight.get(k), 1, 99)
        if v is not None and v > 0:
            return str(v)
    return "-"


def _fe_clutches(fight: dict[str, Any]) -> str:
    direct = _int(fight.get("clutch_win") if "clutch_win" in fight else fight.get("clutch"), 1, 99)
    if direct is not None:
        return str(direct)
    tot = 0
    for k in ("1v1", "1v2", "1v3", "1v4", "1v5", "end_1v1", "end_1v2", "end_1v3", "end_1v4", "end_1v5"):
        v = _int(fight.get(k), 1, 99)
        if v is not None:
            tot += v
    return str(tot) if tot > 0 else "-"


def _format_fivee_map_title(raw_map: str, map_desc: str, fallback: str = "") -> str:
    code = raw_map.strip().casefold()
    short = _MAP_NAMES.get(code, "")
    if not short and code.startswith(("de_", "cs_")):
        short = code[3:].replace("_", " ").title()
    base = fallback.strip() if fallback.strip() and fallback.strip() != "未知地图" else short
    desc = map_desc.strip()
    if desc and base and desc not in base and base.casefold() != desc.casefold():
        return f"{desc} · {base}"
    return desc or base or raw_map.strip() or "未知地图"


def _infer_fivee_mode(main: dict[str, Any], fallback: str = "") -> str:
    if fallback.strip():
        return fallback.strip()[:40]
    match_mode = str(main.get("match_mode") or "").strip()
    game_name = _text(main.get("game_name"), "", 32).casefold()
    if match_mode == "9" or game_name in {"npug_c", "priority"}:
        return "优先排位"
    if game_name.startswith("npug"):
        return "天梯排位"
    if game_name in _UNRANKED_5V5_GAME_TYPES:
        return "对战匹配"
    return "5E 对战"


def _parse_fivee_detail_players(
    data: dict[str, Any],
    *,
    use_r2: bool,
    mvp_uid: str,
    unranked: bool,
    mem_doms: set[str],
    mem_steams: set[str],
    disp_map: dict[str, str],
) -> tuple[MatchPlayerSnapshot, ...]:
    parsed: list[tuple[int, float, int, MatchPlayerSnapshot]] = []
    for team_no, key in ((1, "group_1"), (2, "group_2")):
        rows = data.get(key)
        if not isinstance(rows, list):
            continue
        for item in rows[:8]:
            if not isinstance(item, dict):
                continue
            fight = item.get("fight") if isinstance(item.get("fight"), dict) else {}
            ui = item.get("user_info") if isinstance(item.get("user_info"), dict) else {}
            ud = ui.get("user_data") if isinstance(ui.get("user_data"), dict) else {}
            prof = ud.get("profile") if isinstance(ud.get("profile"), dict) else {}
            st_info = ud.get("steam") if isinstance(ud.get("steam"), dict) else {}
            sts = item.get("sts") if isinstance(item.get("sts"), dict) else (
                item.get("level_info") if isinstance(item.get("level_info"), dict) else {}
            )
            uid = str(ud.get("uid") or fight.get("uid") or "").strip()
            dom = _text(ud.get("domain") or prof.get("domain"), "", 64)
            dom = dom if _DOMAIN.fullmatch(dom) else ""
            raw_st = str(st_info.get("steamId") or "").strip()
            steam_id = raw_st if _STEAM_ID64.fullmatch(raw_st) else ""
            pkey = steam_id or (f"5e:{dom}" if dom else f"5e_uid:{uid or len(parsed)}")
            name = _text(ud.get("username") or prof.get("nickname"), dom or "未知玩家", 40)
            if dom and dom.casefold() in disp_map and is_default_fivee_placeholder_name(name, dom):
                name = disp_map[dom.casefold()][:40]
            parsed.append(_make_fivee_player_entry(team_no, pkey, name, dom, uid, fight, sts, use_r2, mvp_uid, unranked, mem_doms, mem_steams, steam_id))
    if len(parsed) < 2:
        raise FiveEQueryError("5E 对局详情暂未生成")
    parsed.sort(key=lambda t: (t[0], t[1], t[2], t[3].name.casefold()))
    return tuple(t[3] for t in parsed)


def _make_fivee_player_entry(
    team_no: int,
    pkey: str,
    name: str,
    dom: str,
    uid: str,
    fight: dict[str, Any],
    sts: dict[str, Any],
    use_r2: bool,
    mvp_uid: str,
    unranked: bool,
    mem_doms: set[str],
    mem_steams: set[str],
    steam_id: str,
) -> tuple[int, float, int, MatchPlayerSnapshot]:
    kills = _int(fight.get("kill"), 0, 999)
    assists = _int(fight.get("assist"), 0, 999)
    deaths = _int(fight.get("death"), 0, 999)
    kd_str = f"{kills / max(deaths, 1):.2f}" if kills is not None and deaths is not None else "-"
    r_val = (_rating(fight.get("rating2")) if use_r2 else None) or _rating(fight.get("rating"))
    adr_f = _finite_float(fight.get("adr"))
    adr_str = f"{adr_f:.1f}" if adr_f is not None and 0 <= adr_f <= 999 else "-"
    rws_f = _rws(fight.get("rws"))
    rws_str = f"{rws_f:.1f}" if rws_f is not None else "-"
    orig_f = _finite_float(sts.get("origin_elo"))
    chg_f = _finite_float(sts.get("change_elo"))
    dir_f = _finite_float(sts.get("elo"))
    if not unranked and ((orig_f is not None and orig_f > 0) or (dir_f is not None and dir_f > 0)):
        chg_i = int(round(chg_f)) if chg_f is not None else None
        elo_i = (
            max(1, int(round(dir_f)))
            if dir_f is not None and dir_f > 0 and (orig_f is None or abs(dir_f - orig_f) > 1e-6)
            else max(1, int(round((orig_f or 0.0) + (chg_f or 0.0))))
        )
        elo_str, chg_str = str(elo_i), _signed(chg_i)
    else:
        elo_str, chg_str = "-", "-"
    is_mvp = _int(fight.get("is_mvp"), 0, 1) == 1 or bool(mvp_uid and uid and uid == mvp_uid)
    is_svp = not is_mvp and _int(fight.get("is_svp"), 0, 1) == 1
    is_mem = (bool(dom) and dom.casefold() in mem_doms) or (bool(steam_id) and steam_id in mem_steams)
    snap = MatchPlayerSnapshot(
        steam_id=pkey, name=name, avatar_url="", team=team_no, team_id="",
        is_group_member=is_mem,
        kills="-" if kills is None else str(kills),
        assists="-" if assists is None else str(assists),
        deaths="-" if deaths is None else str(deaths),
        kd=kd_str, rating="-" if r_val is None else f"{r_val:.2f}",
        adr=adr_str, we=rws_str, pvp_score=elo_str, score_change=chg_str,
        mvp=is_mvp, svp=is_svp, domain=dom,
        hs_rate=_fe_pct(fight.get("per_headshot") if "per_headshot" in fight else fight.get("headshot_ratio")),
        k3=_fe_pos_int(fight, "3k", "k3", "three_kill", "kill_3"),
        k4=_fe_pos_int(fight, "4k", "k4", "four_kill", "kill_4"),
        k5=_fe_pos_int(fight, "5k", "k5", "five_kill", "kill_5"),
        first_kills=_fe_pos_int(fight, "first_kill", "fk"),
        clutches=_fe_clutches(fight),
        kast=_fe_pct(fight.get("kast")),
    )
    return (team_no, -(r_val if r_val is not None else -1.0), -(kills if kills is not None else -1), snap)


def build_fivee_match_detail(
    data: dict[str, Any],
    *,
    match_id: str,
    fallback_match: FiveECompletedMatch | None = None,
    primary_domain: str = "",
    primary_name: str = "",
    group_member_domains: set[str] | None = None,
    group_member_steam_ids: set[str] | None = None,
    domain_display_names: dict[str, str] | None = None,
) -> MatchSnapshot:
    main = data.get("main") if isinstance(data.get("main"), dict) else {}
    use_r2 = bool(data.get("has_side_data_and_rating2"))
    mvp_uid = str(main.get("mvp_uid") or "").strip()
    game_name = _text(main.get("game_name"), "", 32).casefold()
    mode = _infer_fivee_mode(main, fallback_match.mode if fallback_match else "")
    unranked = game_name in _UNRANKED_5V5_GAME_TYPES or (
        fallback_match is not None and fallback_match.mode in _UNRANKED_5V5_MODES and fallback_match.elo is None
    )
    mem_doms = {d.strip().casefold() for d in (group_member_domains or set()) if d.strip()}
    if primary_domain.strip():
        mem_doms.add(primary_domain.strip().casefold())
    mem_steams = {st.strip() for st in (group_member_steam_ids or set()) if _STEAM_ID64.fullmatch(st.strip())}
    disp_map = {k.strip().casefold(): v.strip() for k, v in (domain_display_names or {}).items() if k.strip() and v.strip()}
    if primary_domain.strip() and primary_name.strip():
        disp_map.setdefault(primary_domain.strip().casefold(), primary_name.strip())

    players = _parse_fivee_detail_players(
        data,
        use_r2=use_r2,
        mvp_uid=mvp_uid,
        unranked=unranked,
        mem_doms=mem_doms,
        mem_steams=mem_steams,
        disp_map=disp_map,
    )
    s1 = _int(main.get("group1_all_score"), 0, 999)
    s2 = _int(main.get("group2_all_score"), 0, 999)
    t1_info = data.get("group_1_team_info") if isinstance(data.get("group_1_team_info"), dict) else {}
    t2_info = data.get("group_2_team_info") if isinstance(data.get("group_2_team_info"), dict) else {}
    t1_name = _text(t1_info.get("team_name"), "队伍 A", 32)
    t2_name = _text(t2_info.get("team_name"), "队伍 B", 32)
    tracked = next(
        (pl for pl in players if primary_domain and pl.domain.casefold() == primary_domain.casefold()),
        next((pl for pl in players if pl.is_group_member), players[0]),
    )
    own_s, opp_s = (s1, s2) if tracked.team == 1 else (s2, s1)
    if own_s is not None and opp_s is not None:
        res: MatchResult = "win" if own_s > opp_s else ("loss" if own_s < opp_s else "draw")
        res_lbl = {"win": "胜利", "loss": "失败", "draw": "平局"}[res]
    else:
        res, res_lbl = (fallback_match.result, fallback_match.result_label) if fallback_match else ("finished", "比赛结束")
    end_ts = _int(main.get("end_time"), 1, 4_000_000_000) or (fallback_match.ended_at if fallback_match else 0)
    start_ts = _int(main.get("start_time"), 1, end_ts) if end_ts else None
    if start_ts is not None and 60 <= end_ts - start_ts <= 14400:
        dur_str = f"{max(1, int(round((end_ts - start_ts) / 60)))} 分钟"
    elif fallback_match and fallback_match.duration_minutes is not None:
        dur_str = f"{fallback_match.duration_minutes} 分钟"
    else:
        dur_str = "-"
    end_str = datetime.fromtimestamp(end_ts, _CHINA_TIME).strftime("%Y-%m-%d %H:%M") if end_ts else "-"
    map_title = _format_fivee_map_title(
        _text(main.get("map"), "", 40),
        _text(main.get("map_desc"), "", 32) or (fallback_match.map_desc if fallback_match else ""),
        fallback_match.map_name if fallback_match else "",
    )
    fh1, fh2 = _int(main.get("group1_fh_score"), 0, 99), _int(main.get("group2_fh_score"), 0, 99)
    sh1, sh2 = _int(main.get("group1_sh_score"), 0, 99), _int(main.get("group2_sh_score"), 0, 99)
    half_str = f"{fh1}:{fh2} / {sh1}:{sh2}" if None not in (fh1, fh2, sh1, sh2) else ""
    return MatchSnapshot(
        match_id=_text(main.get("match_code"), match_id, 128),
        steam_id=tracked.steam_id, name=primary_name or tracked.name, avatar_url="",
        map_name=map_title, mode=mode, result=res, result_label=res_lbl,
        own_score="-" if own_s is None else str(own_s), opponent_score="-" if opp_s is None else str(opp_s),
        team1_score="-" if s1 is None else str(s1), team2_score="-" if s2 is None else str(s2),
        team1_name=t1_name, team2_name=t2_name,
        kills=tracked.kills, assists=tracked.assists, deaths=tracked.deaths, kd=tracked.kd,
        rating=tracked.rating, we=tracked.we, pvp_score=tracked.pvp_score, score_change=tracked.score_change,
        duration=dur_str, ended_at=end_str, k4=tracked.k4, k5=tracked.k5, mvp=tracked.mvp,
        players=players, source="fivee", adr=tracked.adr, hs_rate=tracked.hs_rate,
        k3=tracked.k3, first_kills=tracked.first_kills, clutches=tracked.clutches,
        kast=tracked.kast, half_score=half_str, svp=tracked.svp,
        rank_label=fallback_match.level_name if fallback_match else "",
    )



class FiveEClient:
    """Async aiohttp client for 5EPlay's publicly visible player search, history, and scoreboards."""

    def __init__(
        self,
        *,
        session: aiohttp.ClientSession | None = None,
        request_spacing: float = 0.45,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._external_session = session is not None
        self._session = session
        self._lock = asyncio.Lock()
        self._spacing = request_spacing
        self._next_request = 0.0
        self._blocked_until = 0.0
        self._clock = clock
        self._cache: OrderedDict[str, tuple[float, tuple[FiveECompletedMatch, ...]]] = OrderedDict()
        self._detail_cache: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()

    def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                cookie_jar=aiohttp.DummyCookieJar(),
                headers={
                    "Accept": "application/json",
                    "User-Agent": "AstrBot-EsportsPoster/1.0",
                },
            )
            self._external_session = False
        return self._session

    async def close(self) -> None:
        if not self._external_session and self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None

    async def _get(self, url: str, params: dict[str, str | int]) -> dict[str, Any]:
        async def _locked_fetch() -> bytes:
            async with self._lock:
                now = time.monotonic()
                if now < self._blocked_until:
                    raise FiveEQueryError("5E 请求暂时受限，请稍后再试")
                if self._next_request > now:
                    await asyncio.sleep(self._next_request - now)
                self._next_request = time.monotonic() + self._spacing
                sess = self._get_session()
                timeout = aiohttp.ClientTimeout(total=6.5)
                async with sess.get(url, params=params, timeout=timeout, allow_redirects=False) as resp:
                    if resp.status in {403, 412, 429}:
                        self._blocked_until = time.monotonic() + 90
                        raise FiveEQueryError("5E 请求频率暂时受限，请稍后再试")
                    if resp.status == 401:
                        raise FiveEQueryError("该 5E 接口需要登录权限")
                    if resp.status != 200:
                        raise FiveEQueryError(f"5E 接口返回 HTTP {resp.status}")
                    raw = await resp.content.read(_MAX_BYTES + 1)
                    if len(raw) > _MAX_BYTES:
                        raise FiveEQueryError("5E 返回的数据超出大小上限")
                    return raw

        try:
            body = await asyncio.wait_for(_locked_fetch(), timeout=9.5)
        except asyncio.TimeoutError as exc:
            raise FiveEQueryError("5E 查询超时，请稍后重试") from exc
        except aiohttp.ClientError as exc:
            raise FiveEQueryError("5E 接口网络暂时不可用") from exc

        try:
            payload = json.loads(body.decode("utf-8", errors="replace"))
        except ValueError as exc:
            raise FiveEQueryError("5E 未返回有效 JSON 数据") from exc
        if not isinstance(payload, dict) or payload.get("success") is not True:
            raise FiveEQueryError("5E 未开放该查询或暂无公开战绩")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise FiveEQueryError("5E 返回的数据结构有变化")
        return data

    async def resolve_player(self, selector: str) -> FiveEPlayer:
        keyword = " ".join((selector or "").split())
        if not keyword or len(keyword) > 72 or "://" in keyword:
            raise FiveEQueryError("请提供 5E 平台的完整昵称或 5E ID")
        data = await self._get(_SEARCH_URL, {"keywords": keyword})
        users = data.get("user")
        rows = users.get("list") if isinstance(users, dict) else None
        if not isinstance(rows, list):
            raise FiveEQueryError("5E 玩家搜索结果格式有变化")
        found: dict[str, FiveEPlayer] = {}
        for row in rows[:16]:
            if not isinstance(row, dict):
                continue
            domain, name = row.get("domain"), _text(row.get("username"))
            if isinstance(domain, str) and _DOMAIN.fullmatch(domain) and name:
                found[domain.casefold()] = FiveEPlayer(domain, name)
        exact_id = found.get(keyword.casefold())
        if exact_id is not None:
            return exact_id
        exact_names = [p for p in found.values() if p.name.casefold() == keyword.casefold()]
        if len(exact_names) > 1:
            raise FiveEQueryError("查到多个同名 5E 玩家，请改用唯一的 5E ID 绑定")
        if exact_names:
            return exact_names[0]
        if len(found) == 1:
            return next(iter(found.values()))
        raise FiveEQueryError("没有查到匹配的公开 5E 玩家，请核对昵称或直接输入 5E ID")

    async def matches(self, domain: str) -> tuple[FiveECompletedMatch, ...]:
        if not _DOMAIN.fullmatch(domain):
            raise FiveEQueryError("无效的 5E ID")
        key = domain.casefold()
        cached = self._cache.get(key)
        if cached is not None and time.monotonic() - cached[0] < 45:
            self._cache.move_to_end(key)
            return cached[1]
        data = await self._get(_HISTORY_URL, {"domain": domain, "time": 0})
        rows = data.get("match_list")
        if not isinstance(rows, list):
            raise FiveEQueryError("5E 返回的对局列表格式有变化")
        parsed = normalize_fivee_matches(rows, now=int(self._clock()))
        self._cache[key] = (time.monotonic(), parsed)
        self._cache.move_to_end(key)
        while len(self._cache) > 128:
            self._cache.popitem(last=False)
        return parsed

    @staticmethod
    def _strip_detail_pii(data: dict[str, Any]) -> dict[str, Any]:
        clean: dict[str, Any] = {
            "has_side_data_and_rating2": bool(data.get("has_side_data_and_rating2")),
            "main": dict(data.get("main")) if isinstance(data.get("main"), dict) else {},
            "group_1_team_info": dict(data.get("group_1_team_info")) if isinstance(data.get("group_1_team_info"), dict) else {},
            "group_2_team_info": dict(data.get("group_2_team_info")) if isinstance(data.get("group_2_team_info"), dict) else {},
        }
        clean["main"].pop("server_ip", None)
        for key in ("group_1", "group_2"):
            rows = data.get(key)
            out_rows: list[dict[str, Any]] = []
            if isinstance(rows, list):
                for item in rows[:8]:
                    if not isinstance(item, dict):
                        continue
                    ui = item.get("user_info") if isinstance(item.get("user_info"), dict) else {}
                    ud = ui.get("user_data") if isinstance(ui.get("user_data"), dict) else {}
                    prof = ud.get("profile") if isinstance(ud.get("profile"), dict) else {}
                    st = ud.get("steam") if isinstance(ud.get("steam"), dict) else {}
                    out_rows.append(
                        {
                            "fight": dict(item.get("fight")) if isinstance(item.get("fight"), dict) else {},
                            "sts": dict(item.get("sts")) if isinstance(item.get("sts"), dict) else {},
                            "level_info": dict(item.get("level_info")) if isinstance(item.get("level_info"), dict) else {},
                            "user_info": {
                                "user_data": {
                                    "uid": ud.get("uid"),
                                    "username": ud.get("username"),
                                    "domain": ud.get("domain"),
                                    "profile": {"domain": prof.get("domain"), "nickname": prof.get("nickname")},
                                    "steam": {"steamId": st.get("steamId")},
                                }
                            },
                        }
                    )
            clean[key] = out_rows
        return clean

    async def match_detail(
        self,
        match_id: str,
        *,
        fallback_match: FiveECompletedMatch | None = None,
        primary_domain: str = "",
        primary_name: str = "",
        group_member_domains: set[str] | None = None,
        group_member_steam_ids: set[str] | None = None,
        domain_display_names: dict[str, str] | None = None,
    ) -> MatchSnapshot:
        mid = match_id.strip()
        if not _MATCH_ID.fullmatch(mid):
            raise FiveEQueryError("无效的 5E 对局 ID")
        key = mid.casefold()
        cached = self._detail_cache.get(key)
        if cached is not None and time.monotonic() - cached[0] < 300:
            self._detail_cache.move_to_end(key)
            sanitized = cached[1]
        else:
            raw = await self._get(_DETAIL_URL + mid, {})
            sanitized = self._strip_detail_pii(raw)
            del raw
            self._detail_cache[key] = (time.monotonic(), sanitized)
            self._detail_cache.move_to_end(key)
            while len(self._detail_cache) > 128:
                self._detail_cache.popitem(last=False)
        return build_fivee_match_detail(
            sanitized,
            match_id=mid,
            fallback_match=fallback_match,
            primary_domain=primary_domain,
            primary_name=primary_name,
            group_member_domains=group_member_domains,
            group_member_steam_ids=group_member_steam_ids,
            domain_display_names=domain_display_names,
        )
