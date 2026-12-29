"""Async aiohttp client for WeGame CN League of Legends (LolBattle) & VALORANT (ValBattle)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import time
from typing import Any
import unicodedata
from urllib.parse import unquote

import aiohttp
from astrbot.api import logger

from .avatars import resolve_riot_hero
from .models import (
    LolBattleSummary,
    LolStatsSnapshot,
    LolSummonerProfile,
    RiotCnMatchSnapshot,
    RiotCnPlayerRow,
    ValorantMatch,
    ValorantSnapshot,
    ValRoleInfo,
)

CST = timezone(timedelta(hours=8))
WEGAME_ORIGIN = "https://www.wegame.com.cn"
WEGAME_API_V1 = "https://www.wegame.com.cn/api/v1/"
VAL_GAMEINFO_URL = (
    "https://jsonschema.qpic.cn/2487025e6794be31c0e2e2b2cb4f5b22/"
    "f7d304f4c282ecdbe2fd1119cc115739/gameInfo"
)
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

LOL_AREAS: dict[int, str] = {
    1: "艾欧尼亚", 2: "比尔吉沃特", 3: "祖安", 4: "诺克萨斯", 5: "班德尔城",
    6: "德玛西亚", 7: "皮尔特沃夫", 8: "战争学院", 9: "弗雷尔卓德", 10: "巨神峰",
    11: "雷瑟守备", 12: "无畏先锋", 13: "裁决之地", 14: "黑色玫瑰", 15: "暗影岛",
    16: "恕瑞玛", 17: "钢铁烈阳", 18: "水晶之痕", 19: "均衡教派", 20: "扭曲丛林",
    21: "教育网专区", 22: "影流", 23: "守望之海", 24: "征服之海", 25: "卡拉曼达",
    26: "巨龙之巢", 27: "皮城警备", 30: "男爵领域", 31: "峡谷之巅", 66: "海斗之巅",
}

_LOL_AREA_ALIASES: dict[str, int] = {
    "电一": 1, "一区": 1, "电1": 1, "艾欧": 1, "网一": 2, "网1": 2, "比尔": 2,
    "电二": 3, "电2": 3, "电三": 4, "电3": 4, "诺克": 4, "电四": 5, "电4": 5,
    "网二": 6, "网2": 6, "德玛": 6, "电五": 7, "电5": 7, "皮城": 7, "电六": 8,
    "网三": 9, "弗雷": 9, "电七": 10, "电八": 11, "雷瑟": 11, "网四": 12,
    "电九": 13, "裁决": 13, "电十": 14, "电10": 14, "玫瑰": 14, "黑玫": 14,
    "电十一": 15, "暗影": 15, "网五": 16, "恕瑞": 16, "电十二": 17, "电十三": 18,
    "电十四": 19, "网六": 20, "教育网": 21, "教育": 21, "电十五": 22, "电十六": 23,
    "电十七": 24, "电十八": 25, "网七": 26, "巨龙": 26, "电十九": 27, "警备": 27,
    "男爵": 30, "全区": 30, "峡谷": 31, "海斗": 66,
}

LOL_QUEUES: dict[int, str] = {
    0: "自定义", 1: "匹配赛", 2: "匹配赛", 8: "匹配赛", 9: "灵活排位",
    14: "匹配赛", 31: "人机赛", 32: "人机赛", 33: "人机赛", 65: "大乱斗",
    400: "匹配赛", 420: "单双排", 421: "单双排", 422: "单双排", 430: "匹配赛",
    440: "灵活排位", 450: "大乱斗", 490: "快速匹配", 700: "冠军杯赛",
    900: "无限火力", 1020: "克隆赛", 1700: "斗魂竞技场", 1900: "无限火力", 2400: "海克斯大乱斗",
}


_LOL_TIERS: dict[int, str] = {
    0: "最强王者", 1: "傲世宗师", 2: "超凡大师", 3: "璀璨钻石",
    4: "流光翡翠", 5: "华贵铂金", 6: "荣耀黄金", 7: "不屈白银",
    8: "英勇黄铜", 9: "坚韧黑铁", 255: "",
}
VAL_TIERS: dict[int, str] = {
    0: "无段位", 3: "黑铁1", 4: "黑铁2", 5: "黑铁3", 6: "青铜1", 7: "青铜2", 8: "青铜3",
    9: "白银1", 10: "白银2", 11: "白银3", 12: "黄金1", 13: "黄金2", 14: "黄金3",
    15: "铂金1", 16: "铂金2", 17: "铂金3", 18: "钻石1", 19: "钻石2", 20: "钻石3",
    21: "超凡1", 22: "超凡2", 23: "超凡3", 24: "神话1", 25: "神话2", 26: "神话3",
    27: "辐能战魂",
}
VAL_MODES: dict[str, str] = {
    "competitive": "竞技排位", "unrated": "普通模式", "swiftplay": "极速模式",
    "spikerush": "爆能快攻", "deathmatch": "死斗模式", "hurm": "团队死斗",
    "ggteam": "武装升级", "premier": "无畏契约联赛", "custom": "自定义",
}


class WeGameApiError(RuntimeError):
    """User-safe WeGame API failure."""

    def __init__(self, message: str, *, code: str = "") -> None:
        super().__init__(message)
        self.code = code


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _is_lol_win(value: Any) -> bool:
    return str(value or "").strip().lower() in {"win", "1", "true", "yes"}


def resolve_lol_area(text: str) -> tuple[int, str] | None:
    key = (text or "").strip().lower()
    if not key:
        return None
    if key.isdigit() and int(key) in LOL_AREAS:
        aid = int(key)
        return aid, LOL_AREAS[aid]
    for aid, name in LOL_AREAS.items():
        if key == name.lower():
            return aid, name
    if key in _LOL_AREA_ALIASES:
        aid = _LOL_AREA_ALIASES[key]
        return aid, LOL_AREAS[aid]
    return None


def lol_area_name(area_id: int) -> str:
    return LOL_AREAS.get(int(area_id), f"大区{area_id}")


def lol_queue_name(queue_id: Any, fallback: str = "") -> str:
    qid = _safe_int(queue_id, -1)
    if qid in LOL_QUEUES:
        return LOL_QUEUES[qid]
    return fallback.strip() or "英雄联盟"


def format_duration(seconds: int) -> str:
    mins = max(1, int(seconds) // 60)
    return f"{mins} 分钟"


def parse_timestamp_seconds(value: Any) -> int:
    num = _safe_float(value, 0.0)
    if num <= 0:
        return 0
    if num > 10_000_000_000:
        num /= 1000.0
    return int(num)


def format_cst_time(ts_seconds: int) -> str:
    if ts_seconds <= 0:
        return "近期"
    return datetime.fromtimestamp(ts_seconds, CST).strftime("%Y-%m-%d %H:%M")


def format_lol_game_level(raw: Any) -> str:
    if isinstance(raw, dict):
        tier = _LOL_TIERS.get(_safe_int(raw.get("tier"), 255), "")
        rank_num = _safe_int(raw.get("rank"), -1)
        romans = {0: "I", 1: "II", 2: "III", 3: "IV"}
        return f"{tier}{romans.get(rank_num, '')}" if tier else ""
    return ""



class WeGameClientBase:
    """Shared authenticated aiohttp client for WeGame Pallas APIs."""

    def __init__(
        self,
        cookie_header: str = "",
        *,
        trpc_caller: str,
        referer: str,
        timeout_seconds: float = 15.0,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self.cookie_header = self._normalize_cookie(cookie_header)
        self.trpc_caller = trpc_caller
        self.referer = referer
        self.timeout_seconds = timeout_seconds
        self._external_session = session is not None
        self._session = session
        self._cooldown_until = 0.0

    @staticmethod
    def _normalize_cookie(raw: str) -> str:
        txt = (raw or "").strip()
        if txt.lower().startswith("cookie:"):
            txt = txt[7:].strip()
        return txt

    @property
    def configured(self) -> bool:
        return bool(self.cookie_header)

    def update_cookie(self, raw_cookie: str) -> None:
        self.cookie_header = self._normalize_cookie(raw_cookie)

    def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
            self._external_session = False
        return self._session

    async def close(self) -> None:
        if not self._external_session and self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None

    async def post(self, endpoint: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.cookie_header:
            raise WeGameApiError("尚未在 AstrBot 插件面板配置对应的 WeGame Cookie", code="NO_COOKIE")
        if time.monotonic() < self._cooldown_until:
            rem = max(1, int(self._cooldown_until - time.monotonic()))
            raise WeGameApiError(f"WeGame 接口限流保护冷却中（剩余 {rem} 秒）", code="COOLDOWN")
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": WEGAME_ORIGIN,
            "Referer": self.referer,
            "trpc-caller": self.trpc_caller,
            "User-Agent": BROWSER_UA,
            "Cookie": self.cookie_header,
        }
        sess = self._get_session()
        timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
        try:
            async with sess.post(WEGAME_API_V1 + endpoint, json=body or {}, headers=headers, timeout=timeout) as resp:
                if resp.status == 429:
                    self._cooldown_until = time.monotonic() + 300.0
                    raise WeGameApiError("WeGame 请求频率受限 (HTTP 429)，已自动进入冷却", code="429")
                if resp.status in {401, 403}:
                    raise WeGameApiError("WeGame Cookie 已过期，请在插件面板更新 Cookie", code=str(resp.status))
                if resp.status != 200:
                    raise WeGameApiError(f"WeGame HTTP {resp.status}", code=str(resp.status))
                payload = await resp.json(content_type=None)
        except asyncio.TimeoutError as exc:
            raise WeGameApiError("WeGame 接口请求超时，请稍后重试", code="TIMEOUT") from exc
        except aiohttp.ClientError as exc:
            raise WeGameApiError(f"WeGame 网络请求异常：{type(exc).__name__}", code="NET") from exc
        except ValueError as exc:
            raise WeGameApiError("WeGame 返回了非 JSON 响应", code="JSON") from exc

        if not isinstance(payload, dict):
            raise WeGameApiError("WeGame 响应结构异常")
        result = payload.get("result")
        code_str = "0"
        msg = ""
        if isinstance(result, dict):
            code_str = str(result.get("error_code") if result.get("error_code") is not None else "0")
            msg = str(result.get("error_message") or "")
        elif result is not None:
            code_str = str(result)
            msg = str(payload.get("error_message") or payload.get("msg") or "")
        if code_str not in {"0", ""}:
            if code_str in {"8000009", "8000021"} or "隐藏" in msg or "隐私" in msg:
                raise WeGameApiError(msg or "该召唤师/特工已在 WeGame 隐藏战绩", code=code_str)
            raise WeGameApiError(msg.strip() or f"WeGame 接口错误 ({code_str})", code=code_str)
        return payload



class WeGameLolClient(WeGameClientBase):
    """CN League of Legends client backed by wegame.pallas.game.LolBattle."""

    def __init__(
        self,
        cookie_header: str = "",
        *,
        data_dir: Path,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        super().__init__(
            cookie_header,
            trpc_caller="wegame.pallas.web.LolBattle",
            referer=f"{WEGAME_ORIGIN}/helper/lol/v2/index.html",
            session=session,
        )
        self._champ_cache_path = Path(data_dir) / "wegame-lol-champions.json"
        self._champions: dict[int, str] = {}

    def champion_name(self, champion_id: Any) -> str:
        cid = _safe_int(champion_id, 0)
        if cid <= 0:
            return "未知英雄"
        hit = self._champions.get(cid)
        if hit:
            return hit
        rec = resolve_riot_hero("lol", cid)
        return rec.cn_name if rec is not None else f"英雄#{cid}"

    @staticmethod
    def clean_nickname(nickname: str) -> str:
        cleaned = "".join(
            ch for ch in unicodedata.normalize("NFKC", nickname or "")
            if unicodedata.category(ch) not in {"Cf", "Cc"}
        )
        collapsed = " ".join(cleaned.split()).strip()
        return re.sub(r"\s*#\s*(\d{3,8})$", r"#\1", collapsed)

    async def search_player(self, nickname: str) -> list[LolSummonerProfile]:
        raw_nick = self.clean_nickname(nickname)
        if not raw_nick:
            return []
        want_tag, base_nick = "", raw_nick
        if "#" in raw_nick:
            left, right = raw_nick.rsplit("#", 1)
            if left.strip() and right.strip().isdigit():
                base_nick, want_tag = left.strip(), right.strip()
        q_nick = f"{base_nick}#{want_tag}" if want_tag else base_nick
        data = await self.post("wegame.pallas.game.LolBattle/SearchPlayer", {"nickname": q_nick, "from_src": "lol_helper"})
        players = data.get("players")
        if (not isinstance(players, list) or not players) and want_tag:
            data = await self.post("wegame.pallas.game.LolBattle/SearchPlayer", {"nickname": base_nick, "from_src": "lol_helper"})
            players = data.get("players")
        if not isinstance(players, list):
            return []
        out: list[LolSummonerProfile] = []
        for item in players:
            if not isinstance(item, dict):
                continue
            openid = str(item.get("openid") or "").strip()
            area_id = _safe_int(item.get("area"), 0)
            if not openid or area_id <= 0:
                continue
            tag_raw = item.get("tag_num")
            tag_str = str(tag_raw).strip() if tag_raw not in (None, "", 0, "0") else ""
            if want_tag and tag_str != want_tag:
                continue
            r_name = str(item.get("name") or base_nick).strip()
            if tag_str and "#" not in r_name:
                r_name = f"{r_name}#{tag_str}"
            out.append(
                LolSummonerProfile(
                    area_id=area_id, area_name=lol_area_name(area_id), openid=openid,
                    name=r_name, level=_safe_int(item.get("level"), 0),
                    icon_id=_safe_int(item.get("icon_id"), 0), tag_num=tag_str,
                )
            )
        return out

    async def get_battle_list(self, area_id: int, openid: str, *, count: int = 8, offset: int = 0) -> list[dict[str, Any]]:
        try:
            data = await self.post(
                "wegame.pallas.game.LolBattle/GetBattleList",
                {"account_type": 2, "area": int(area_id), "id": str(openid), "count": max(1, min(int(count), 8)), "offset": max(0, int(offset)), "from_src": "lol_helper"},
            )
        except WeGameApiError as exc:
            if exc.code == "8000004":
                return []
            raise
        rows = data.get("battles")
        return [b for b in rows if isinstance(b, dict)] if isinstance(rows, list) else []

    async def get_battle_detail(self, area_id: int, openid: str, game_id: str) -> dict[str, Any]:
        data = await self.post(
            "wegame.pallas.game.LolBattle/GetBattleDetail",
            {"account_type": 2, "area": int(area_id), "id": str(openid), "game_id": str(game_id), "from_src": "lol_helper"},
        )
        det = data.get("battle_detail")
        return det if isinstance(det, dict) else {}

    async def query_stats_snapshot(
        self,
        area_id: int,
        openid: str,
        summoner_name: str,
        *,
        level: int = 0,
        count: int = 8,
    ) -> LolStatsSnapshot:
        raw = await self.get_battle_list(area_id, openid, count=count)
        items: list[LolBattleSummary] = []
        wins = remakes = tk = td = ta = 0
        for b in raw[:count]:
            is_remake = bool(_safe_int(b.get("was_early_surrender"), 0))
            won = False if is_remake else _is_lol_win(b.get("win"))
            if is_remake:
                remakes += 1
            elif won:
                wins += 1
            k, d, a = _safe_int(b.get("kills"), 0), _safe_int(b.get("deaths"), 0), _safe_int(b.get("assists"), 0)
            tk, td, ta = tk + k, td + d, ta + a
            start_ts = parse_timestamp_seconds(b.get("game_start_time"))
            dur = _safe_int(b.get("game_time_played"), 0)
            end_ts = start_ts + dur if start_ts > 0 else 0
            s_raw = _safe_float(b.get("game_score"), 0.0)
            s_val = s_raw / 10000.0 if s_raw > 100 else s_raw
            badge = "MVP" if _safe_int(b.get("was_mvp")) else ("SVP" if _safe_int(b.get("was_svp")) else "")
            if _safe_int(b.get("penta_kills")) > 0:
                badge = (badge + " 五杀").strip()
            items.append(
                LolBattleSummary(
                    game_id=str(b.get("game_id") or ""),
                    mode=lol_queue_name(b.get("game_queue_id"), str(b.get("game_mode_name") or "")),
                    champion=self.champion_name(b.get("champion_id")),
                    won=won, kills=k, deaths=d, assists=a,
                    duration_seconds=dur, ended_at_ts=end_ts, ended_at_text=format_cst_time(end_ts),
                    game_score=s_val, badge=badge, rank_text=format_lol_game_level(b.get("game_level")),
                    is_remake=is_remake,
                )
            )
        total = len(items)
        losses = max(0, total - wins - remakes)
        decided = wins + losses
        wr = f"{wins / decided * 100:.0f}%" if decided else "--"
        avg_kda = f"{tk / total:.1f}/{td / total:.1f}/{ta / total:.1f}" if total else "--"
        rm_suf = f" {remakes}重开" if remakes else ""
        return LolStatsSnapshot(
            summoner_name=summoner_name, area_name=lol_area_name(area_id), level=level,
            record_text=f"近{total}场 {wins}胜 {losses}负{rm_suf}",
            win_rate_text=wr, avg_kda_text=avg_kda,
            fetched_at=datetime.now(CST).strftime("%Y-%m-%d %H:%M"), matches=tuple(items),
        )

    def build_match_snapshot(
        self,
        detail: dict[str, Any],
        *,
        area_id: int,
        group_members_by_openid: dict[str, tuple[str, str]],
        fallback_battle: dict[str, Any] | None = None,
    ) -> RiotCnMatchSnapshot:
        fb = fallback_battle or {}
        game_id = str(detail.get("game_id") or fb.get("game_id") or "LOL-MATCH")
        start_ts = parse_timestamp_seconds(detail.get("game_start_time") or fb.get("game_start_time"))
        dur_sec = _safe_int(detail.get("game_time_played") or fb.get("game_time_played"), 0)
        ended_ts = start_ts + dur_sec if start_ts > 0 else 0
        mode = lol_queue_name(detail.get("game_queue_id") or fb.get("game_queue_id"), str(fb.get("game_mode_name") or ""))
        is_remake = bool(_safe_int(detail.get("was_early_surrender") or fb.get("was_early_surrender"), 0))
        teams_raw = detail.get("team_details") if isinstance(detail.get("team_details"), list) else []
        players_raw = detail.get("player_details") if isinstance(detail.get("player_details"), list) else []

        team_map: dict[str, int] = {}
        team_kills = {1: 0, 2: 0}
        win_team: int | None = 0 if is_remake else None
        for idx, t in enumerate(teams_raw[:2], start=1):
            if not isinstance(t, dict):
                continue
            tid = str(t.get("teamId") or ("100" if idx == 1 else "200"))
            slot = 1 if tid == "100" else (2 if tid == "200" else idx)
            team_map[tid] = slot
            team_kills[slot] = _safe_int(t.get("totalKills"), 0)
            if not is_remake and _is_lol_win(t.get("win")):
                win_team = slot

        rows: list[RiotCnPlayerRow] = []
        tracked_ids: list[str] = []
        for p in players_raw:
            if not isinstance(p, dict):
                continue
            pid = str(p.get("openid") or "").strip()
            tid = str(p.get("teamId") or "100")
            t_num = team_map.get(tid, 1 if tid == "100" else 2)
            k = _safe_int(p.get("championsKilled"), 0)
            d = _safe_int(p.get("numDeaths"), 0)
            a = _safe_int(p.get("assists"), 0)
            s_raw = _safe_float(p.get("gameScore"), 0.0)
            s_val = s_raw / 10000.0 if s_raw > 100 else s_raw
            dmg = _safe_int(p.get("totalDamageToChampions"), 0)
            cs = _safe_int(p.get("allMinionsKilled"), 0) or (_safe_int(p.get("minionsKilled"), 0) + _safe_int(p.get("neutralMinionsKilled"), 0))
            gold = _safe_int(p.get("goldEarned"), 0)
            honour = p.get("battleHonour") if isinstance(p.get("battleHonour"), dict) else {}
            badges: list[str] = []
            if honour.get("isMvp"):
                badges.append("MVP")
            if honour.get("isSvp"):
                badges.append("SVP")
            if honour.get("isPentaKills") or _safe_int(p.get("pentaKills"), 0) > 0:
                badges.append("五杀")
            elif _safe_int(p.get("quadraKills"), 0) > 0:
                badges.append("四杀")
            elif _safe_int(p.get("tripleKills"), 0) > 0:
                badges.append("三杀")
            is_mem = pid in group_members_by_openid
            uid, m_lbl = group_members_by_openid.get(pid, ("", ""))
            if is_mem:
                tracked_ids.append(pid)
            won = None if is_remake else (t_num == win_team if win_team in {1, 2} else (_is_lol_win(p.get("win")) if p.get("win") is not None else None))
            rows.append(
                RiotCnPlayerRow(
                    player_id=pid, name=unquote(str(p.get("name") or "召唤师")).strip(), team=t_num,
                    hero=self.champion_name(p.get("championId")), kills=k, deaths=d, assists=a,
                    primary_metric_label="评分", primary_metric_value=f"{s_val:.1f}" if s_val > 0 else "--",
                    secondary_metric_label="对英雄伤害", secondary_metric_value=f"{dmg / 1000:.1f}k" if dmg >= 1000 else str(dmg),
                    tertiary_label="补刀/经济", tertiary_value=f"{cs}刀 · {gold / 1000:.1f}k",
                    badges=tuple(badges), is_group_member=is_mem, user_id=uid, member_label=m_lbl, won=won,
                )
            )
        rows.sort(key=lambda r: (r.team, not r.is_group_member, -_safe_float(r.primary_metric_value, 0.0), -r.kills))
        if team_kills[1] == 0 and team_kills[2] == 0:
            team_kills[1] = sum(r.kills for r in rows if r.team == 1)
            team_kills[2] = sum(r.kills for r in rows if r.team == 2)
        map_cn = "斗魂竞技场" if "竞技场" in mode else ("嚎哭深渊" if "大乱斗" in mode else "召唤师峡谷")
        return RiotCnMatchSnapshot(
            game="lol", match_id=game_id, mode=mode, map_name=map_cn, area_name=lol_area_name(area_id),
            ended_at_ts=ended_ts, ended_at_text=format_cst_time(ended_ts), duration_text=format_duration(dur_sec),
            team1_name="蓝色方", team1_score=str(team_kills[1]), team2_name="红色方", team2_score=str(team_kills[2]),
            winning_team=win_team, players=tuple(rows), tracked_ids=tuple(tracked_ids),
            extra_note=format_lol_game_level(fb.get("game_level")), is_remake=is_remake,
        )


_VAL_MAP_NAMES: dict[str, str] = {
    "ascent": "亚海悬城", "bind": "源工重镇", "haven": "隐世修所", "split": "霓虹町",
    "icebox": "森寒冬港", "breeze": "微风岛屿", "fracture": "裂变峡谷", "pearl": "深海明珠",
    "lotus": "莲华古城", "sunset": "日落之城", "abyss": "幽邃地窟",
    "duality": "源工重镇", "triad": "隐世修所", "bonsai": "霓虹町", "port": "森寒冬港",
    "foxtrot": "微风岛屿", "canyon": "裂变峡谷", "pitt": "深海明珠", "jam": "莲华古城",
    "juliett": "日落之城", "infinity": "幽邃地窟",
}


class WeGameValClient(WeGameClientBase):
    """CN VALORANT client backed by wegame.pallas.game.ValBattle."""

    def __init__(
        self,
        cookie_header: str = "",
        *,
        data_dir: Path,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        super().__init__(
            cookie_header,
            trpc_caller="wegame.pallas.web.Valorant",
            referer=f"{WEGAME_ORIGIN}/helper/valorant/",
            session=session,
        )
        self._catalog_path = Path(data_dir) / "wegame-val-gameinfo.json"
        self._agents: dict[str, str] = {}
        self._maps: dict[str, str] = dict(_VAL_MAP_NAMES)
        self._catalog_loaded_at = 0.0

    async def ensure_catalog(self) -> None:
        if self._agents and (time.time() - self._catalog_loaded_at) < 86400:
            return
        if self._catalog_path.is_file():
            try:
                cached = json.loads(self._catalog_path.read_text(encoding="utf-8"))
                if isinstance(cached, dict) and isinstance(cached.get("data"), dict):
                    self._apply_catalog(cached["data"])
                    self._catalog_loaded_at = float(cached.get("fetched_at") or time.time())
                    if (time.time() - self._catalog_loaded_at) < 86400:
                        return
            except (OSError, ValueError):
                pass
        try:
            sess = self._get_session()
            async with sess.get(VAL_GAMEINFO_URL, headers={"User-Agent": BROWSER_UA}, timeout=aiohttp.ClientTimeout(total=8.0)) as resp:
                if resp.status == 200:
                    live = await resp.json(content_type=None)
                    if isinstance(live, dict) and isinstance(live.get("agents"), list):
                        self._apply_catalog(live)
                        self._catalog_loaded_at = time.time()
                        self._catalog_path.parent.mkdir(parents=True, exist_ok=True)
                        self._catalog_path.write_text(json.dumps({"fetched_at": self._catalog_loaded_at, "data": live}, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            logger.debug(f"esports_poster: WeGame val catalog fallback ({type(exc).__name__})")

    def _apply_catalog(self, data: dict[str, Any]) -> None:
        for row in data.get("agents") or []:
            if isinstance(row, dict):
                nm_obj = row.get("name")
                cn = str(nm_obj.get("cn") or nm_obj.get("zh-CN") or "") if isinstance(nm_obj, dict) else str(nm_obj or "")
                if cn.strip():
                    for kf in ("id", "guid", "uuid", "characterId", "code"):
                        v = str(row.get(kf) or "").strip().lower()
                        if v:
                            self._agents[v] = cn.strip()
        for row in data.get("maps") or []:
            if isinstance(row, dict):
                nm_obj = row.get("name")
                cn = str(nm_obj.get("cn") or nm_obj.get("zh-CN") or "") if isinstance(nm_obj, dict) else str(nm_obj or "")
                if cn.strip():
                    for kf in ("id", "guid", "mapId", "mapUrl", "code"):
                        v = str(row.get(kf) or "").strip().lower()
                        if v:
                            self._maps[v] = cn.strip()

    def agent_name(self, agent_id: Any) -> str:
        raw = str(agent_id or "").strip()
        if not raw:
            return "未知特工"
        hit = self._agents.get(raw.lower())
        if hit:
            return hit
        rec = resolve_riot_hero("valorant", raw)
        return rec.cn_name if rec is not None else raw[:12]

    def map_name(self, map_id: Any) -> str:
        raw = str(map_id or "").strip()
        if not raw:
            return "未知地图"
        low = raw.lower()
        if low in self._maps:
            return self._maps[low]
        tail = low.rsplit("/", 1)[-1]
        if tail in self._maps:
            return self._maps[tail]
        for k, v in self._maps.items():
            if k.endswith(tail):
                return v
        return raw.rsplit("/", 1)[-1] or "未知地图"

    @staticmethod
    def tier_name(tier: Any) -> str:
        val = _safe_int(tier, 0)
        return VAL_TIERS.get(val, f"段位{val}" if val > 0 else "无段位")

    async def _val_post(self, endpoint: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = dict(body or {})
        payload.setdefault("from_src", "valorant_web")
        raw = await self.post(endpoint, payload)
        nested = raw.get("data")
        return nested if isinstance(nested, dict) else raw

    async def get_role_info(self, subject: str = "") -> ValRoleInfo:
        body: dict[str, Any] = {"subject": subject} if subject else {}
        data = await self._val_post("wegame.pallas.game.ValBattle/GetRoleInfo", body)
        role = data.get("role_info") if isinstance(data.get("role_info"), dict) else data
        subj = str(role.get("subject") or subject or "").strip()
        name = str(role.get("name") or role.get("role_name") or "").strip()
        if not subj:
            raise WeGameApiError("WeGame 无畏契约未返回角色 subject")
        return ValRoleInfo(subject=subj, name=name, level=_safe_int(role.get("level"), 0))

    async def get_battle_list(self, subject: str = "", *, size: int = 10) -> list[dict[str, Any]]:
        body: dict[str, Any] = {"size": max(1, min(int(size), 20))}
        if subject:
            body["subject"] = subject
        try:
            data = await self._val_post("wegame.pallas.game.ValBattle/GetBattleList", body)
        except WeGameApiError as exc:
            if exc.code == "8000004":
                return []
            raise
        rows = data.get("battles") or data.get("data") or []
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []

    async def get_battle_detail(self, event_id: str, subject: str = "") -> dict[str, Any]:
        body: dict[str, Any] = {"apEventId": str(event_id)}
        if subject:
            body["subject"] = subject
        return await self._val_post("wegame.pallas.game.ValBattle/GetBattleDetail", body)

    @staticmethod
    def event_id_of(battle: dict[str, Any]) -> str:
        for key in ("apEventId", "ap_event_id", "event_id", "eventId", "matchId"):
            val = battle.get(key)
            if val:
                return str(val).strip()
        return ""

    async def query_valorant_snapshot(self, subject: str, riot_id: str, *, size: int = 10) -> ValorantSnapshot:
        await self.ensure_catalog()
        battles = await self.get_battle_list(subject, size=size)
        matches: list[ValorantMatch] = []
        wins = losses = draws = tk = td = ta = rr_total = 0
        acs_list: list[float] = []
        latest_rank = "无段位"
        for b in battles[:size]:
            rds = _safe_int(b.get("roundsPlayed"), 0)
            won_r = _safe_int(b.get("roundsWon"), 0)
            lost_r = max(0, rds - won_r)
            wf = b.get("wonMatch")
            if won_r > lost_r or _safe_int(wf, 0) == 1:
                res, wins = "胜利", wins + 1
            elif won_r < lost_r or (wf is not None and _safe_int(wf, 0) == 0 and won_r != lost_r):
                res, losses = "失败", losses + 1
            else:
                res, draws = "平局", draws + 1
            k, d, a = _safe_int(b.get("statsKills"), 0), _safe_int(b.get("statsDeaths"), 0), _safe_int(b.get("statsAssists"), 0)
            tk, td, ta = tk + k, td + d, ta + a
            acs = _safe_float(b.get("statsScore"), 0.0) / max(1, rds)
            acs_list.append(acs)
            tier = _safe_int(b.get("CompetitiveTierAfter") or b.get("competitiveTierAfter") or b.get("competitiveTier"), 0)
            r_str = self.tier_name(tier) if tier > 0 else "--"
            if latest_rank == "无段位" and tier > 0:
                latest_rank = r_str
            rr_raw = b.get("CompetitiveTierRankedRatingEarned")
            if rr_raw in (None, ""):
                rr_raw = b.get("competitiveTierRankedRatingEarned")
            if rr_raw not in (None, ""):
                rr_n = _safe_int(rr_raw, 0)
                rr_total += rr_n
                rr_s = f"{rr_n:+d} RR"
            else:
                rr_s = "--"
            st = parse_timestamp_seconds(b.get("gameStartMillis"))
            dm = _safe_int(b.get("gameLengthMillis"), 0)
            ds = dm // 1000 if dm > 36000 else dm
            matches.append(
                ValorantMatch(
                    agent=self.agent_name(b.get("characterId")), result=res, score=f"{won_r}:{lost_r}",
                    kda=f"{k}/{d}/{a}", acs=f"{acs:.0f}", map_name=self.map_name(b.get("mapId")),
                    rank=r_str, rr_change=rr_s, ended_at=format_cst_time(st + ds if st else 0),
                    duration=format_duration(ds), highlight="MVP" if _safe_int(b.get("isMatchMvp"), 0) else "",
                )
            )
        tot = len(matches)
        return ValorantSnapshot(
            riot_id=riot_id, rank=latest_rank,
            record=f"{wins}胜 {losses}负" + (f" {draws}平" if draws else ""),
            win_rate=f"{wins / tot * 100:.0f}%" if tot else "--",
            kda=f"{tk / tot:.1f}/{td / tot:.1f}/{ta / tot:.1f}" if tot else "--",
            acs=f"{sum(acs_list) / len(acs_list):.0f}" if acs_list else "--",
            rr_change=f"{rr_total:+d} RR" if tot else "--",
            source_updated_at="WeGame 国服直连", fetched_at=datetime.now(CST).strftime("%Y-%m-%d %H:%M"),
            matches=tuple(matches),
        )

    async def build_match_snapshot(
        self,
        detail: dict[str, Any],
        *,
        event_id: str,
        group_members_by_subject: dict[str, tuple[str, str]],
        fallback_battle: dict[str, Any] | None = None,
    ) -> RiotCnMatchSnapshot:
        await self.ensure_catalog()
        fb = fallback_battle or {}
        battle = detail.get("battle_detail") if isinstance(detail.get("battle_detail"), dict) else detail
        view = battle.get("playerGameView") if isinstance(battle.get("playerGameView"), dict) else {}
        start_ts = parse_timestamp_seconds(view.get("gameStartMillis") or fb.get("gameStartMillis"))
        dur_ms = _safe_int(view.get("gameLengthMillis") or fb.get("gameLengthMillis"), 0)
        dur_sec = dur_ms // 1000 if dur_ms > 36000 else dur_ms
        ended_ts = start_ts + dur_sec if start_ts > 0 else 0
        rounds_played = _safe_int(view.get("roundsPlayed") or fb.get("roundsPlayed"), 0)
        own_r = _safe_int(view.get("roundsWon") or fb.get("roundsWon"), 0)
        oth_r = max(0, rounds_played - own_r)
        own_tid = str(view.get("playerTeamId") or fb.get("playerTeamId") or "Blue")
        oth_tid = "Red" if own_tid.lower() == "blue" else "Blue"
        team_map = {own_tid: 1, oth_tid: 2}
        t1_sc, t2_sc = own_r, oth_r
        win_team: int | None = 1 if t1_sc > t2_sc else (2 if t2_sc > t1_sc else (0 if rounds_played > 0 else None))
        players_raw = battle.get("players") if isinstance(battle.get("players"), list) else []
        is_rm = 0 < rounds_played <= 2 and t1_sc == t2_sc
        if is_rm:
            win_team = 0

        rows: list[RiotCnPlayerRow] = []
        tracked_ids: list[str] = []
        for p in players_raw:
            if not isinstance(p, dict):
                continue
            subj = str(p.get("subject") or "").strip()
            tid = str(p.get("teamId") or "")
            if tid not in team_map:
                team_map[tid] = 1 if len(team_map) % 2 == 0 else 2
            t_num = team_map[tid]
            nm = str(p.get("name") or p.get("gameName") or "特工").strip()
            tg = str(p.get("tagLine") or p.get("tag") or "").strip()
            disp = f"{nm}#{tg}" if tg and "#" not in nm else nm
            k, d, a = _safe_int(p.get("statsKills"), 0), _safe_int(p.get("statsDeaths"), 0), _safe_int(p.get("statsAssists"), 0)
            pr = _safe_int(p.get("statsRoundsPlayed"), 0) or rounds_played or 1
            acs = _safe_float(p.get("statsScore"), 0.0) / max(1, pr)
            fk = _safe_int(p.get("firstKillCount"), 0)
            t_after = _safe_int(p.get("competitiveTierAfter") or p.get("CompetitiveTierAfter") or p.get("competitiveTier"), 0)
            rr_raw = p.get("competitiveTierRankedRatingEarned")
            if rr_raw in (None, ""):
                rr_raw = p.get("CompetitiveTierRankedRatingEarned")
            t_str = self.tier_name(t_after) if t_after > 0 else ""
            rk_txt = f"{t_str} {_safe_int(rr_raw, 0):+d}RR".strip() if rr_raw not in (None, "") else (t_str or "--")
            badges: list[str] = []
            if _safe_int(p.get("isMatchMvp"), 0) or _safe_int(p.get("mvp"), 0):
                badges.append("MVP")
            elif _safe_int(p.get("svp"), 0):
                badges.append("SVP")
            if _safe_int(p.get("aceCount"), 0) > 0:
                badges.append("ACE")
            is_mem = subj in group_members_by_subject
            uid, m_lbl = group_members_by_subject.get(subj, ("", ""))
            if is_mem:
                tracked_ids.append(subj)
            won = None if is_rm else (bool(_safe_int(p.get("wonMatch"), 0)) if p.get("wonMatch") is not None else ((t_num == win_team) if win_team in {1, 2} else None))
            rows.append(
                RiotCnPlayerRow(
                    player_id=subj, name=disp, team=t_num, hero=self.agent_name(p.get("characterId")),
                    kills=k, deaths=d, assists=a, primary_metric_label="ACS", primary_metric_value=f"{acs:.0f}",
                    secondary_metric_label="首杀", secondary_metric_value=str(fk),
                    tertiary_label="段位/RR", tertiary_value=rk_txt, badges=tuple(badges),
                    is_group_member=is_mem, user_id=uid, member_label=m_lbl, won=won,
                )
            )
        rows.sort(key=lambda r: (r.team, not r.is_group_member, -_safe_float(r.primary_metric_value, 0.0), -r.kills))
        mid = str(view.get("matchId") or fb.get("matchId") or event_id)
        q_raw = str(view.get("queueId") or fb.get("queueId") or "").lower()
        return RiotCnMatchSnapshot(
            game="valorant", match_id=mid, mode=VAL_MODES.get(q_raw, q_raw or "无畏契约"),
            map_name=self.map_name(view.get("mapId") or fb.get("mapId")), area_name="国服",
            ended_at_ts=ended_ts, ended_at_text=format_cst_time(ended_ts), duration_text=format_duration(dur_sec),
            team1_name="队伍 A", team1_score=str(t1_sc), team2_name="队伍 B", team2_score=str(t2_sc),
            winning_team=win_team, players=tuple(rows), tracked_ids=tuple(tracked_ids),
            extra_note="提前重开" if is_rm else "", is_remake=is_rm,
            dedup_ids=tuple(dict.fromkeys(x for x in (mid, str(event_id).strip()) if x)),
        )
