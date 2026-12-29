"""Async aiohttp client and snapshot builders for Perfect World CS2 (完美世界竞技平台)."""

from __future__ import annotations

import asyncio
from collections import Counter, OrderedDict
from datetime import date, datetime, timedelta, timezone
import re
import time
from typing import Any

import aiohttp

from .models import (
    DailyGroupSummary,
    DailyMemberSummary,
    MapSnapshot,
    MatchHistorySnapshot,
    MatchHistorySource,
    MatchPlayerSnapshot,
    MatchResult,
    MatchSnapshot,
    StatsSnapshot,
    WeaponSnapshot,
)
from .storage import PlayerBinding

_STEAM_ID64_RE = re.compile(r"^7656119[0-9]{10}$")
_CHINA_TZ = timezone(timedelta(hours=8))


class PerfectWorldApiError(RuntimeError):
    """User-displayable Perfect World API failure."""


def validate_steam_id64(value: str) -> str | None:
    cleaned = str(value or "").strip()
    return cleaned if _STEAM_ID64_RE.fullmatch(cleaned) else None


def _text(value: Any, fallback: str = "-") -> str:
    if value is None:
        return fallback
    norm = " ".join(str(value).split())
    return norm or fallback


def _float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _integer(value: Any) -> int | None:
    num = _float(value)
    return None if num is None else int(num)


def _number(value: Any, digits: int = 2, fallback: str = "-") -> str:
    num = _float(value)
    if num is None:
        return fallback
    if num.is_integer():
        return str(int(num))
    return f"{num:.{digits}f}".rstrip("0").rstrip(".")


def _signed_number(value: Any) -> str:
    num = _float(value)
    if num is None:
        return "-"
    rendered = _number(num)
    return f"+{rendered}" if num > 0 else rendered


def _percent_number(value: Any) -> float | None:
    num = _float(value)
    if num is None:
        return None
    if abs(num) <= 1:
        num *= 100
    return num


def _percent_text(value: Any) -> str:
    if isinstance(value, str) and value.strip().endswith("%"):
        num = _float(value.strip()[:-1])
        return f"{num:.0f}%" if num is not None and 0 < num <= 100 else "-"
    num = _percent_number(value)
    return f"{num:.0f}%" if num is not None and 0 < num <= 100 else "-"


def _player_name(data: dict[str, Any], fallback: str = "未知玩家") -> str:
    for key in ("name", "nickName", "nickname", "steamName", "steamNick", "pvpNick"):
        val = _text(data.get(key), "")
        if val and val != "-":
            return val
    return fallback


def _rating_value(data: dict[str, Any]) -> float | None:
    pw_r = _float(data.get("pwRating"))
    if pw_r is not None and pw_r > 0:
        return pw_r
    r = _float(data.get("rating"))
    return r if r is not None and r > 0 else None


def _positive_int_text(value: Any) -> str:
    val = _integer(value)
    return str(val) if val is not None and val > 0 else "-"


def _extract_clutches(data: dict[str, Any]) -> str:
    direct = _integer(data.get("clutch") if "clutch" in data else data.get("clutchWin"))
    if direct is not None and direct > 0:
        return str(direct)
    tot = 0
    for k in ("v1", "v2", "v3", "v4", "v5", "end1v1", "end1v2", "end1v3", "end1v4", "end1v5", "1v1", "1v2", "1v3", "1v4", "1v5"):
        v = _integer(data.get(k))
        if v is not None and v > 0:
            tot += v
    return str(tot) if tot > 0 else "-"


def build_pw_stats_snapshot(data: dict[str, Any], *, fallback_steam_id: str = "") -> StatsSnapshot:
    kills_v = _float(data.get("kills"))
    deaths_v = _float(data.get("deaths"))
    kd_v = data.get("kd")
    if kd_v is None and kills_v is not None and deaths_v:
        kd_v = kills_v / deaths_v
    rt_v = _rating_value(data)

    maps: list[MapSnapshot] = []
    for item in (data.get("hotMaps") or [])[:4]:
        if not isinstance(item, dict):
            continue
        m_cnt = _float(item.get("totalMatch"))
        w_cnt = _float(item.get("winCount"))
        ratio = (w_cnt / m_cnt) if (w_cnt is not None and m_cnt) else None
        pct = _percent_number(ratio)
        maps.append(
            MapSnapshot(
                name=_text(item.get("mapName") or item.get("map"), "未知地图"),
                matches=_number(m_cnt, 0),
                win_rate="-" if pct is None else f"{pct:.1f}%",
                win_percent=pct,
            )
        )

    weapons: list[WeaponSnapshot] = []
    for item in (data.get("hotWeapons") or [])[:4]:
        if not isinstance(item, dict) or not item.get("weaponName"):
            continue
        weapons.append(
            WeaponSnapshot(
                name=_text(item.get("weaponName")),
                kills=_number(item.get("weaponKill"), 0),
            )
        )

    sid = _text(data.get("steamId"), fallback_steam_id or "-")
    wr_pct = _percent_number(data.get("winRate"))
    hs_pct = _percent_number(data.get("headShotRatio"))
    return StatsSnapshot(
        name=_player_name(data, sid),
        avatar_url=_text(data.get("avatar"), ""),
        steam_id=sid,
        season=_text(data.get("seasonId")),
        score=_number(data.get("pvpScore"), 0),
        rating=_number(rt_v),
        matches=_number(data.get("cnt"), 0),
        win_rate="-" if wr_pct is None else f"{wr_pct:.1f}%",
        win_percent=wr_pct,
        kd=_number(kd_v),
        kills=_number(data.get("kills"), 0),
        assists=_number(data.get("assists"), 0),
        deaths=_number(data.get("deaths"), 0),
        adr=_number(data.get("adr")),
        headshot_rate="-" if hs_pct is None else f"{hs_pct:.1f}%",
        headshot_percent=hs_pct,
        rws=_number(data.get("rws")),
        mvp=_number(data.get("mvpCount"), 0),
        maps=tuple(maps),
        weapons=tuple(weapons),
        summary=_text(data.get("summary"), ""),
        source="pvp",
    )


def _is_official_match(match: dict[str, Any], base: dict[str, Any] | None = None) -> bool:
    b = base or {}
    if _integer(match.get("dataSource")) == 1 or _integer(b.get("dataSource")) == 1:
        return True
    mid = _text(b.get("matchId") or match.get("matchId"), "").upper()
    return mid.startswith(("LOCAL@", "MM@"))


def _extract_half_score(base: dict[str, Any], team: int | None) -> str:
    raw_half = _text(base.get("halfScore"), "")
    if raw_half and raw_half != "-":
        return raw_half
    h1_a, h1_b = _integer(base.get("score1Half1")), _integer(base.get("score2Half1"))
    h2_a, h2_b = _integer(base.get("score1Half2")), _integer(base.get("score2Half2"))
    if None not in (h1_a, h1_b, h2_a, h2_b):
        return f"{h1_b}:{h1_a} / {h2_b}:{h2_a}" if team == 2 else f"{h1_a}:{h1_b} / {h2_a}:{h2_b}"
    return ""


def _pw_player_snapshot(
    player: dict[str, Any],
    *,
    group_member_steam_ids: set[str],
    official: bool,
) -> MatchPlayerSnapshot:
    sid = _text(player.get("playerId") or player.get("steamId"), "未知")
    kills = _integer(player.get("kill") if "kill" in player else player.get("kills"))
    deaths = _integer(player.get("death") if "death" in player else player.get("deaths"))
    kd = kills / deaths if kills is not None and deaths else None
    return MatchPlayerSnapshot(
        steam_id=sid,
        name=_player_name(player, sid),
        avatar_url=_text(player.get("avatar") or player.get("steamAvatar"), ""),
        team=_integer(player.get("team")) or 0,
        team_id=_text(player.get("teamId"), ""),
        is_group_member=sid in group_member_steam_ids,
        kills=_number(kills, 0),
        assists=_number(player.get("assist") if "assist" in player else player.get("assists"), 0),
        deaths=_number(deaths, 0),
        kd=_number(kd),
        rating=_number(_rating_value(player)),
        adr=_number(player.get("adpr") if "adpr" in player else player.get("adr"), 1),
        we="-" if official else _number(player.get("we"), 1),
        pvp_score="-" if official else _number(player.get("pvpScore"), 0),
        score_change="-" if official else _signed_number(player.get("pvpScoreChange")),
        mvp=bool(player.get("mvp") or player.get("pvpMvp")),
        svp=bool(player.get("svp") or player.get("pvpSvp")),
        hs_rate=_percent_text(
            player.get("headShotRatio") if "headShotRatio" in player else (player.get("hsRatio") if "hsRatio" in player else player.get("hs"))
        ),
        k3=_positive_int_text(player.get("k3") if "k3" in player else player.get("threeKill")),
        k4=_positive_int_text(player.get("k4") if "k4" in player else player.get("fourKill")),
        k5=_positive_int_text(player.get("k5") if "k5" in player else player.get("fiveKill")),
        first_kills=_positive_int_text(player.get("firstKill") if "firstKill" in player else player.get("fk")),
        clutches=_extract_clutches(player),
        kast=_percent_text(player.get("kast")),
    )


def build_pw_match_snapshot(
    match: dict[str, Any],
    *,
    steam_id: str,
    profile: dict[str, Any] | None = None,
    detail: dict[str, Any] | None = None,
    group_member_steam_ids: set[str] | tuple[str, ...] | None = None,
) -> MatchSnapshot:
    prof = profile or {}
    det = detail or {}
    base = det.get("base") if isinstance(det.get("base"), dict) else {}
    raw_players = det.get("players") if isinstance(det.get("players"), list) else []
    official = _is_official_match(match, base)
    members = {str(v) for v in (group_member_steam_ids or ())}
    members.add(steam_id)

    players = tuple(
        sorted(
            (
                _pw_player_snapshot(p, group_member_steam_ids=members, official=official)
                for p in raw_players
                if isinstance(p, dict)
            ),
            key=lambda p: (
                p.team if p.team in {1, 2} else 99,
                -(_float(p.rating) or -1.0),
                p.name.casefold(),
            ),
        )
    )
    tracked = next((p for p in players if p.steam_id == steam_id), None)
    team = tracked.team if tracked is not None else _integer(match.get("team"))
    win_team = _integer(base.get("winTeam")) if base.get("winTeam") is not None else _integer(match.get("winTeam"))
    s1 = _integer(base.get("score1")) if base.get("score1") is not None else _integer(match.get("score1"))
    s2 = _integer(base.get("score2")) if base.get("score2") is not None else _integer(match.get("score2"))
    own_s, opp_s = (s2, s1) if team == 2 else (s1, s2)

    if team in {1, 2} and win_team in {1, 2}:
        res: MatchResult = "win" if team == win_team else "loss"
        res_lbl = "胜利" if res == "win" else "失败"
    elif own_s is not None and own_s == opp_s:
        res, res_lbl = "draw", "平局"
    else:
        res, res_lbl = "finished", "比赛结束"

    kills = _integer(match.get("kill"))
    deaths = _integer(match.get("death"))
    kd = kills / deaths if kills is not None and deaths else None
    dur = _number(base.get("duration", match.get("duration")), 0)
    if dur != "-":
        dur += " 分钟"
    t_name = tracked.name if tracked is not None else _player_name(match, _player_name(prof, steam_id))
    t_av = tracked.avatar_url if tracked is not None else _text(prof.get("avatar") or match.get("steamAvatar"), "")
    return MatchSnapshot(
        match_id=_text(base.get("matchId") or match.get("matchId"), "未知比赛"),
        steam_id=steam_id, name=t_name, avatar_url=t_av,
        map_name=_text(base.get("map") or match.get("mapName"), "未知地图"),
        mode=_text(base.get("mode") or base.get("mode2") or match.get("mode"), "CS2 官匹" if official else "完美平台竞技"),
        result=res, result_label=res_lbl,
        own_score=_number(own_s, 0), opponent_score=_number(opp_s, 0),
        team1_score=_number(s1, 0), team2_score=_number(s2, 0),
        team1_name=_text(base.get("team1Name"), "队伍 A"), team2_name=_text(base.get("team2Name"), "队伍 B"),
        kills=tracked.kills if tracked else _number(kills, 0),
        assists=tracked.assists if tracked else _number(match.get("assist"), 0),
        deaths=tracked.deaths if tracked else _number(deaths, 0),
        kd=tracked.kd if tracked else _number(kd),
        rating=tracked.rating if tracked else _number(_rating_value(match)),
        we=tracked.we if tracked else ("-" if official else _number(match.get("we"))),
        pvp_score=tracked.pvp_score if tracked else ("-" if official else _number(match.get("pvpScore"), 0)),
        score_change=tracked.score_change if tracked else ("-" if official else _signed_number(match.get("pvpScoreChange"))),
        duration=dur, ended_at=_text(base.get("endTime") or match.get("endTime"), "未知时间"),
        k4=tracked.k4 if (tracked and tracked.k4 != "-") else _positive_int_text(match.get("k4")),
        k5=tracked.k5 if (tracked and tracked.k5 != "-") else _positive_int_text(match.get("k5")),
        mvp=bool((tracked.mvp if tracked else False) or match.get("mvp") or match.get("pvpMvp")),
        players=players, source="official" if official else "pvp",
        adr=tracked.adr if tracked else _number(match.get("adpr") if "adpr" in match else match.get("adr"), 1),
        hs_rate=tracked.hs_rate if (tracked and tracked.hs_rate != "-") else _percent_text(match.get("headShotRatio") or match.get("hsRatio")),
        k3=tracked.k3 if (tracked and tracked.k3 != "-") else _positive_int_text(match.get("k3")),
        first_kills=tracked.first_kills if (tracked and tracked.first_kills != "-") else _positive_int_text(match.get("firstKill")),
        clutches=tracked.clutches if (tracked and tracked.clutches != "-") else _extract_clutches(match),
        kast=tracked.kast if (tracked and tracked.kast != "-") else _percent_text(match.get("kast")),
        half_score=_extract_half_score(base, team),
        svp=bool((tracked.svp if tracked else False) or match.get("svp")),
    )


def _match_sort_key(raw: dict[str, Any]) -> tuple[float, str]:
    ts = _float(raw.get("timeStamp")) or 0.0
    if ts > 10_000_000_000:
        ts /= 1000.0
    return (ts, _text(raw.get("endTime"), ""))


def build_pw_match_history(
    matches: list[dict[str, Any]],
    *,
    steam_id: str,
    profile: dict[str, Any] | None = None,
    limit: int = 10,
) -> MatchHistorySnapshot:
    prof = profile or {}
    seen: set[str] = set()
    valid: list[dict[str, Any]] = []
    for raw in sorted(matches, key=_match_sort_key, reverse=True):
        mid = _text(raw.get("matchId"), "")
        if not mid or mid in seen:
            continue
        seen.add(mid)
        valid.append(raw)
        if len(valid) >= limit:
            break

    snaps = tuple(
        build_pw_match_snapshot(r, steam_id=steam_id, profile=prof, group_member_steam_ids={steam_id})
        for r in valid
    )
    off_cnt = sum(_is_official_match(r) for r in valid)
    source: MatchHistorySource = (
        "official" if valid and off_cnt == len(valid) else ("pvp" if off_cnt == 0 else "mixed")
    )
    wins = sum(m.result == "win" for m in snaps)
    losses = sum(m.result == "loss" for m in snaps)
    draws = sum(m.result == "draw" for m in snaps)
    ratings = [v for r in valid if (v := _rating_value(r)) is not None]
    changes = [
        v for r in valid if not _is_official_match(r) and (v := _float(r.get("pvpScoreChange"))) is not None
    ]
    decided = wins + losses + draws
    name = (snaps[0].name if snaps else "") or _player_name(prof, steam_id)
    av_url = _text(prof.get("avatar"), "") or (snaps[0].avatar_url if snaps else "")
    return MatchHistorySnapshot(
        steam_id=steam_id, name=name, avatar_url=av_url,
        total=len(snaps), wins=wins, losses=losses, draws=draws,
        win_rate=f"{wins / decided * 100:.1f}%" if decided else "-",
        avg_rating=_number(sum(ratings) / len(ratings)) if ratings else "-",
        elo_change=_signed_number(sum(changes)) if changes else "-",
        matches=snaps, source=source,
    )


def _match_china_date(match: dict[str, Any]) -> date | None:
    raw = str(match.get("endTime") or "").strip()
    if raw:
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=_CHINA_TZ)
            return dt.astimezone(_CHINA_TZ).date()
        except ValueError:
            if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
                try:
                    return date.fromisoformat(raw[:10])
                except ValueError:
                    pass
    ts = _float(match.get("timeStamp"))
    if ts is not None and ts > 0:
        if ts > 10_000_000_000:
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, timezone.utc).astimezone(_CHINA_TZ).date()
        except (OSError, OverflowError, ValueError):
            pass
    return None


async def build_daily_group_summary(
    group_id: str,
    bindings: list[tuple[PlayerBinding, str]],
    client: PerfectWorldClient,
    *,
    target_date: date | None = None,
) -> DailyGroupSummary:
    day = target_date or datetime.now(_CHINA_TZ).date()
    unique_mids: set[str] = set()
    members: list[DailyMemberSummary] = []
    failed = 0

    for binding, nick in bindings:
        sid = binding.account_id
        try:
            raw_list = await client.match_list(sid, page_size=20)
        except PerfectWorldApiError:
            failed += 1
            continue
        todays = [m for m in raw_list if _match_china_date(m) == day]
        if not todays:
            continue
        for m in todays:
            mid = _text(m.get("matchId"), "")
            unique_mids.add(mid or f"{sid}:{m.get('endTime')}")
        res_cnt: Counter[str] = Counter()
        for m in todays:
            s1, s2 = _integer(m.get("score1")), _integer(m.get("score2"))
            tm, wt = _integer(m.get("team")), _integer(m.get("winTeam"))
            if s1 is not None and s1 == s2:
                res_cnt["draw"] += 1
            elif tm in {1, 2} and wt in {1, 2}:
                res_cnt["win" if tm == wt else "loss"] += 1
        kills = sum(_integer(m.get("kill")) or 0 for m in todays)
        assists = sum(_integer(m.get("assist")) or 0 for m in todays)
        deaths = sum(_integer(m.get("death")) or 0 for m in todays)
        rts = [v for m in todays if (v := _rating_value(m)) is not None]
        adrs = [v for m in todays if (v := _float(m.get("adpr") or m.get("adr"))) is not None]
        elos = [v for m in todays if (v := _float(m.get("pvpScoreChange"))) is not None]
        mp_cnt = Counter(_text(m.get("mapName") or m.get("map"), "未知地图") for m in todays)
        disp = binding.display_name or _player_name(todays[0], "") or nick or f"玩家 {sid[-4:]}"
        members.append(
            DailyMemberSummary(
                user_id=binding.user_id, steam_id=sid, name=disp,
                matches=len(todays), wins=res_cnt["win"], losses=res_cnt["loss"], draws=res_cnt["draw"],
                kills=kills, assists=assists, deaths=deaths,
                kd=(kills / deaths) if deaths else (float(kills) if kills else None),
                avg_rating=(sum(rts) / len(rts)) if rts else None,
                avg_adr=(sum(adrs) / len(adrs)) if adrs else None,
                elo_change=sum(elos) if elos else None,
                mvp_count=sum(bool(m.get("mvp") or m.get("pvpMvp")) for m in todays),
                maps=tuple(sorted(mp_cnt.items(), key=lambda it: (-it[1], it[0]))),
            )
        )

    members.sort(key=lambda m: (m.avg_rating if m.avg_rating is not None else -1.0, m.kills), reverse=True)
    return DailyGroupSummary(
        group_id=group_id,
        summary_date=day,
        unique_matches=len(unique_mids),
        total_bound_members=len(bindings),
        failed_members=failed,
        members=tuple(members),
    )



class PerfectWorldClient:
    """Async aiohttp client for Perfect World Arena (api.wmpvp.com)."""

    def __init__(
        self,
        token: str = "",
        *,
        app_version: str = "3.5.4.172",
        my_steam_id: str = "",
        base_url: str = "https://api.wmpvp.com",
        timeout_seconds: float = 10.0,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self.token = (token or "").strip()
        self.app_version = (app_version or "3.5.4.172").strip()
        self.my_steam_id = (my_steam_id or "").strip()
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._external_session = session is not None
        self._session = session
        self._stats_cache: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self._match_cache: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()

    @property
    def configured(self) -> bool:
        return bool(self.token)

    def update_config(self, *, token: str, app_version: str = "3.5.4.172", my_steam_id: str = "") -> None:
        self.token = (token or "").strip()
        self.app_version = (app_version or "3.5.4.172").strip()
        self.my_steam_id = (my_steam_id or "").strip()

    def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
            self._external_session = False
        return self._session

    async def close(self) -> None:
        if not self._external_session and self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None

    def _base_headers(self) -> dict[str, str]:
        return {
            "appversion": self.app_version,
            "platform": "android",
            "gameType": "1,2",
            "gameTypeStr": "1,2",
            "User-Agent": "AstrBot-EsportsPoster/1.0",
        }

    async def _post_json(self, path: str, body: dict[str, Any], extra_headers: dict[str, str]) -> dict[str, Any]:
        if not self.token:
            raise PerfectWorldApiError("尚未在 AstrBot 插件面板配置 pw_token（完美世界竞技平台 Token）")
        headers = {**self._base_headers(), **extra_headers}
        sess = self._get_session()
        timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
        try:
            async with sess.post(f"{self.base_url}{path}", headers=headers, json=body, timeout=timeout) as resp:
                if resp.status != 200:
                    raise PerfectWorldApiError(f"完美世界接口返回 HTTP {resp.status}")
                payload = await resp.json(content_type=None)
        except asyncio.TimeoutError as exc:
            raise PerfectWorldApiError("完美世界接口请求超时，请稍后重试") from exc
        except aiohttp.ClientError as exc:
            raise PerfectWorldApiError("无法连接完美世界接口，请稍后重试") from exc
        except ValueError as exc:
            raise PerfectWorldApiError("完美世界接口返回了非 JSON 数据") from exc
        if not isinstance(payload, dict):
            raise PerfectWorldApiError("完美世界接口返回格式异常")
        return payload

    async def detail_stats(self, steam_id: str) -> dict[str, Any]:
        cached = self._stats_cache.get(steam_id)
        if cached is not None and cached[0] > time.monotonic():
            return cached[1]
        my_id = self.my_steam_id if validate_steam_id64(self.my_steam_id) else steam_id
        payload = await self._post_json(
            "/api/csgo/home/pvp/detailStats",
            {"accessToken": "", "mySteamId": int(my_id), "toSteamId": int(steam_id)},
            {"token": self.token},
        )
        if payload.get("statusCode") not in (0, "0"):
            msg = str(payload.get("errorMessage") or "未知错误")
            raise PerfectWorldApiError(f"完美战绩查询失败：{msg}")
        data = payload.get("data")
        if not isinstance(data, dict) or not data:
            raise PerfectWorldApiError("未查到该 SteamID64 的完美世界平台战绩")
        self._stats_cache[steam_id] = (time.monotonic() + 45.0, data)
        while len(self._stats_cache) > 128:
            self._stats_cache.popitem(last=False)
        return data

    async def match_list(self, steam_id: str, *, page_size: int = 10, data_source: int = 3) -> list[dict[str, Any]]:
        my_id = self.my_steam_id if validate_steam_id64(self.my_steam_id) else steam_id
        payload = await self._post_json(
            "/api/csgo/home/match/list",
            {
                "csgoSeasonId": "recent",
                "dataSource": data_source,
                "mySteamId": int(my_id),
                "page": 1,
                "pageSize": max(1, min(50, int(page_size))),
                "pvpType": -1,
                "toSteamId": int(steam_id),
            },
            {"token": self.token},
        )
        if payload.get("statusCode") not in (0, "0"):
            msg = str(payload.get("errorMessage") or "未知错误")
            raise PerfectWorldApiError(f"完美比赛列表查询失败：{msg}")
        data = payload.get("data")
        rows = data.get("matchList") if isinstance(data, dict) else None
        if rows is None:
            return []
        if not isinstance(rows, list):
            raise PerfectWorldApiError("完美世界比赛列表格式有变化")
        return [{**dict(r), "dataSource": data_source} for r in rows if isinstance(r, dict)]

    async def match_detail(self, match_id: str, *, data_source: int = 3) -> dict[str, Any]:
        mid = match_id.strip()
        ckey = f"{data_source}:{mid}"
        cached = self._match_cache.get(ckey)
        if cached is not None and cached[0] > time.monotonic():
            return cached[1]
        payload = await self._post_json(
            "/api/v1/csgo/match",
            {"matchId": mid, "platform": "admin", "dataSource": data_source},
            {"accessToken": self.token, "device": "", "platform": "h5_android"},
        )
        code = payload.get("code", payload.get("statusCode"))
        if code not in (0, "0"):
            msg = str(payload.get("message") or payload.get("errorMessage") or "未知错误")
            raise PerfectWorldApiError(f"完美对局详情查询失败：{msg}")
        data = payload.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("base"), dict) or not isinstance(data.get("players"), list):
            raise PerfectWorldApiError("完美对局详情缺少玩家数据")
        self._match_cache[ckey] = (time.monotonic() + 180.0, data)
        while len(self._match_cache) > 128:
            self._match_cache.popitem(last=False)
        return data
