"""Zero-Key AI Post-Match Epigraph Commentary powered by AstrBot's active LLM provider."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from astrbot.api import logger

from .models import DailyGroupSummary, MatchSnapshot, RiotCnMatchSnapshot
from .storage import EsportsStorage

_RESULT_CLAIM = re.compile(
    r"胜利|获胜|取胜|赢了|赢得|赢下(?:比赛|对局)|拿下(?:比赛|对局)|"
    r"失利|失败|落败|败北|战败|惜败|输掉|输了|输给|没赢|未能(?:获胜|取胜)"
)
_SCORE_CLAIM = re.compile(r"(?<!\d)\d{1,3}\s*[:：]\s*\d{1,3}(?!\d)")
_OUTCOME_LABELS = {"win": "胜利", "loss": "失败", "draw": "平局", "unknown": "完赛"}


def _parse_json_comments(answer: str, target_ids: set[str], id_field: str) -> dict[str, str] | None:
    txt = (answer or "").strip()
    if txt.startswith("```"):
        lines = txt.splitlines()
        txt = "\n".join(lines[1:-1]).strip() if len(lines) >= 3 else ""
    try:
        payload = json.loads(txt)
    except (TypeError, ValueError):
        s, e = txt.find("{"), txt.rfind("}")
        if s < 0 or e <= s:
            return None
        try:
            payload = json.loads(txt[s : e + 1])
        except ValueError:
            return None
    if not isinstance(payload, dict) or not isinstance(payload.get("comments"), list):
        return None
    out: dict[str, str] = {}
    for item in payload["comments"]:
        if not isinstance(item, dict):
            return None
        pid = str(item.get(id_field) or "").strip()
        comment = " ".join(str(item.get("comment") or "").split())
        if (
            pid not in target_ids
            or pid in out
            or len(comment) < 5
            or _RESULT_CLAIM.search(comment)
            or _SCORE_CLAIM.search(comment)
        ):
            return None
        out[pid] = comment
    return out if set(out) == target_ids else None


class EsportsCommentaryService:
    """Calls context.get_using_provider(umo).text_chat(...) with strict fact-verification."""

    def __init__(self, context: Any, storage: EsportsStorage, *, enabled: bool = True) -> None:
        self.context = context
        self.storage = storage
        self.enabled = enabled

    async def _ask_llm(self, system_prompt: str, user_prompt: str, *, umo: str | None = None) -> str:
        if not self.enabled or self.context is None:
            return ""
        try:
            provider = self.context.get_using_provider(umo=umo)
        except TypeError:
            provider = self.context.get_using_provider()
        if provider is None:
            return ""
        try:
            resp = await asyncio.wait_for(
                provider.text_chat(prompt=user_prompt, system_prompt=system_prompt),
                timeout=18.0,
            )
            return str(getattr(resp, "completion_text", None) or getattr(resp, "result_text", "") or "").strip()
        except Exception as exc:
            logger.debug(f"esports_poster: LLM commentary skipped ({type(exc).__name__}: {exc})")
            return ""

    async def generate_cs2_commentary(
        self,
        match: MatchSnapshot,
        *,
        member_user_map: dict[str, str] | None = None,
        umo: str | None = None,
    ) -> str | None:
        if not self.enabled or not match.players:
            return None
        s1 = int(match.team1_score) if match.team1_score.isdigit() else -1
        s2 = int(match.team2_score) if match.team2_score.isdigit() else -1
        win_team = 1 if s1 > s2 >= 0 else (2 if s2 > s1 >= 0 else (0 if s1 == s2 >= 0 else None))
        umap = member_user_map or {}

        targets: list[dict[str, Any]] = []
        for pl in match.players:
            if not pl.is_group_member:
                continue
            uid = umap.get(pl.steam_id) or umap.get(pl.domain.casefold()) or ""
            if uid and not self.storage.is_commentary_enabled(uid):
                continue
            outcome = (
                "draw"
                if win_team == 0
                else ("win" if win_team in {1, 2} and pl.team == win_team else ("loss" if win_team in {1, 2} else "unknown"))
            )
            targets.append(
                {
                    "steam_id": pl.steam_id,
                    "name": pl.name,
                    "team_name": match.team1_name if pl.team == 1 else match.team2_name,
                    "outcome": outcome,
                    "kad": f"{pl.kills}/{pl.assists}/{pl.deaths}",
                    "rating": pl.rating,
                    "adr": pl.adr,
                    "mvp": pl.mvp,
                    "svp": pl.svp,
                }
            )
        if not targets:
            return None

        sys_p = (
            "你是友善风趣的 CS2 赛后杂志卷首语解说。程序已核对好赛果，你绝对禁止在 comment 中提及任何胜负词（如胜利/赢了/失败/输了/惜败）或比分数字（如 13:9）。"
            "只根据 K/A/D、Rating、ADR、MVP/SVP 为每位目标写一句 25~65 字有梗且不伤人的精炼点评。"
            '严格只输出纯 JSON：{"comments":[{"steam_id":"...","comment":"..."}]}。'
        )
        payload = json.dumps({"map": match.map_name, "mode": match.mode, "targets": targets}, ensure_ascii=False)
        t_ids = {str(t["steam_id"]) for t in targets}
        parsed: dict[str, str] | None = None
        for attempt in range(2):
            prompt = payload if attempt == 0 else payload + "\n注意：严禁包含比分或胜负词，严格输出纯 JSON。"
            ans = await self._ask_llm(sys_p, prompt, umo=umo)
            if not ans:
                return None
            parsed = _parse_json_comments(ans, t_ids, "steam_id")
            if parsed is not None:
                break
        if parsed is None:
            return None

        lines: list[str] = []
        for t in targets:
            sid = str(t["steam_id"])
            out_lbl = _OUTCOME_LABELS.get(str(t["outcome"]), "完赛")
            lines.append(f"{t['name']}｜{out_lbl}｜{t['team_name']}")
            lines.append(parsed[sid][:110])
        lines.append("不想被点评可发送 /关闭锐评")
        return "\n".join(lines)

    async def generate_riot_commentary(
        self,
        match: RiotCnMatchSnapshot,
        *,
        umo: str | None = None,
    ) -> str | None:
        if not self.enabled or getattr(match, "is_remake", False):
            return None
        targets: list[dict[str, Any]] = []
        seen: set[str] = set()
        for p in match.group_members:
            if not p.player_id or p.player_id in seen:
                continue
            if p.user_id and not self.storage.is_commentary_enabled(p.user_id):
                continue
            seen.add(p.player_id)
            outcome = "draw" if match.winning_team == 0 else ("win" if p.won is True else ("loss" if p.won is False else "unknown"))
            targets.append(
                {
                    "player_id": p.player_id,
                    "name": p.member_label or p.name,
                    "hero": p.hero,
                    "kda": f"{p.kills}/{p.deaths}/{p.assists}",
                    p.primary_metric_label: p.primary_metric_value,
                    p.secondary_metric_label: p.secondary_metric_value,
                    "badges": list(p.badges),
                    "outcome": outcome,
                }
            )
        if not targets:
            return None

        game_cn = "英雄联盟" if match.game == "lol" else "无畏契约"
        sys_p = (
            f"你是友善幽默的{game_cn}赛后锐评官。程序已核对好赛果，comment 中严禁出现任何胜负词（如胜利/赢了/失败/输了/惜败）或比分数字。"
            "只根据英雄/特工、KDA、评分/ACS、伤害/首杀与勋章给出每人 25~65 字精炼点评。"
            '严格只输出纯 JSON：{"comments":[{"player_id":"...","comment":"..."}]}。'
        )
        payload = json.dumps({"game": game_cn, "map": match.map_name, "mode": match.mode, "targets": targets}, ensure_ascii=False)
        t_ids = {str(t["player_id"]) for t in targets}
        parsed: dict[str, str] | None = None
        for attempt in range(2):
            prompt = payload if attempt == 0 else payload + "\n注意：严禁包含比分或胜负词，严格输出纯 JSON。"
            ans = await self._ask_llm(sys_p, prompt, umo=umo)
            if not ans:
                return None
            parsed = _parse_json_comments(ans, t_ids, "player_id")
            if parsed is not None:
                break
        if parsed is None:
            return None

        lines: list[str] = []
        for t in targets:
            pid = str(t["player_id"])
            out_cn = {"win": "胜", "loss": "负", "draw": "平"}.get(str(t["outcome"]), "完赛")
            lines.append(f"{t['name']}（{t['hero']} · {out_cn}）：{parsed[pid][:110]}")
        lines.append("不想被点评可发送 /关闭锐评")
        return "\n".join(lines)

    async def generate_daily_editorial(
        self,
        summary: DailyGroupSummary,
        *,
        umo: str | None = None,
    ) -> str | None:
        if not self.enabled or not summary.members:
            return None
        sys_p = (
            "你是瑞士极简电竞日报的编辑。请根据群成员今日 CS2 天梯汇总 JSON，写 1~2 句（40~90字）客观风趣的今日卷首导语，"
            "点名表扬今日 Rating 或上分表现突出的群友，语气温暖不嘲讽，不要使用 Markdown 标题。"
        )
        data = {
            "date": summary.summary_date.isoformat(),
            "unique_matches": summary.unique_matches,
            "members": [
                {"name": m.name, "matches": m.matches, "wins": m.wins, "losses": m.losses, "rating": m.avg_rating, "elo_change": m.elo_change}
                for m in summary.members[:8]
            ],
        }
        ans = await self._ask_llm(sys_p, json.dumps(data, ensure_ascii=False), umo=umo)
        return ans[:180] if ans else None
