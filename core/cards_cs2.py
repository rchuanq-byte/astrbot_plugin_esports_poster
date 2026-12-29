"""Swiss Minimalist Editorial (r51) HTML/CSS templates for CS2 (5EPlay & Perfect World)."""

from __future__ import annotations

import html
import math
from typing import Any

from .models import (
    DailyGroupSummary,
    MatchHistorySnapshot,
    MatchSnapshot,
    StatsSnapshot,
)

HUD_FONT_STACK = (
    '"Noto Sans CJK SC", "Microsoft YaHei UI", "PingFang SC", '
    '"Liberation Sans", "DejaVu Sans", sans-serif'
)

OUTCOME_PALETTES: dict[str, dict[str, str]] = {
    "win": {"slab": "#0D6B56", "accent": "#2EB897", "stamp": "胜", "label": "胜利"},
    "loss": {"slab": "#9E1F28", "accent": "#E0525E", "stamp": "败", "label": "失败"},
    "draw": {"slab": "#3A3A40", "accent": "#A1A1AA", "stamp": "平", "label": "平局"},
}

_MAP_CATALOG: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("mirage", "荒漠迷城", "迷城"), "Mirage", "荒漠迷城"),
    (("inferno", "炼狱小镇", "小镇"), "Inferno", "炼狱小镇"),
    (("dust2", "dust ii", "炙热沙城", "沙二"), "Dust2", "炙热沙城II"),
    (("ancient", "远古遗迹", "遗迹"), "Ancient", "远古遗迹"),
    (("anubis", "阿努比斯"), "Anubis", "阿努比斯"),
    (("nuke", "核子危机", "核子"), "Nuke", "核子危机"),
    (("vertigo", "殒命大厦", "大厦"), "Vertigo", "殒命大厦"),
    (("overpass", "死亡游乐园", "游乐园"), "Overpass", "死亡游乐园"),
    (("train", "列车停放站", "火车"), "Train", "列车停放站"),
    (("cache", "死城之谜"), "Cache", "死城之谜"),
)


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _num(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    txt = str(val).strip().rstrip("%")
    if not txt or txt == "-":
        return None
    try:
        res = float(txt)
    except (TypeError, ValueError):
        return None
    return res if math.isfinite(res) else None


class DataUriRegistry:
    """Deduplicate data:image/... URIs into single CSS background-image classes."""

    def __init__(self) -> None:
        self._map: dict[str, str] = {}

    def register(self, uri: str | None) -> str:
        if not uri or not uri.startswith("data:image/"):
            return ""
        cls = self._map.get(uri)
        if cls is None:
            cls = f"dimg-{len(self._map)}"
            self._map[uri] = cls
        return cls

    def css(self) -> str:
        return "".join(
            f'.{cls}{{background-image:url("{_esc(uri)}");background-size:cover;background-position:center;}}'
            for uri, cls in self._map.items()
        )


def cs2_map_theme(raw_map: str) -> tuple[str, str]:
    cleaned = (raw_map or "未知地图").strip()
    low = cleaned.casefold()
    for keys, code, cn_name in _MAP_CATALOG:
        if any(k in low for k in keys):
            return code, cn_name
    return cleaned, cleaned


def cs2_platform_meta(match: MatchSnapshot) -> tuple[str, str, str]:
    mode = match.mode.casefold()
    is_off = (
        match.source == "official"
        or match.match_id.upper().startswith(("LOCAL@", "MM@"))
        or "官匹" in mode
        or "国服竞技" in mode
    )
    if match.source == "fivee":
        return ("5E对战", "5E对战平台", "5E")
    if is_off:
        return ("CS2 官匹", "CS2 官方匹配", "MM")
    return ("完美世界", "完美世界竞技平台", "PW")


def cs2_outcome_theme(match: MatchSnapshot) -> dict[str, Any]:
    s1, s2 = _num(match.team1_score), _num(match.team2_score)
    winner = (
        1
        if (s1 is not None and s2 is not None and s1 > s2)
        else (2 if (s1 is not None and s2 is not None and s2 > s1) else 0)
    )
    mem_teams = {pl.team for pl in match.players if pl.is_group_member and pl.team in {1, 2}}
    if len(mem_teams) == 2 and winner in {1, 2}:
        kind, stamp, badge = "draw", "内战", "群友内战"
    elif len(mem_teams) == 1 and winner in {1, 2}:
        only_team = next(iter(mem_teams))
        kind = "win" if only_team == winner else "loss"
        stamp = "胜" if kind == "win" else "败"
        badge = "胜利" if kind == "win" else "失败"
    elif match.result == "win":
        kind, stamp, badge = "win", "胜", match.result_label or "胜利"
    elif match.result == "loss":
        kind, stamp, badge = "loss", "败", match.result_label or "失败"
    elif match.result == "draw" or (s1 is not None and s1 == s2):
        kind, stamp, badge = "draw", "平", "平局"
    else:
        kind, stamp, badge = "draw", "完赛", match.result_label or "完赛"

    pal = OUTCOME_PALETTES[kind]
    return {
        "kind": kind,
        "slab": pal["slab"],
        "accent": pal["accent"],
        "stamp": stamp,
        "badge": badge,
        "winner": winner,
    }


def _cs2_honor_marks(
    *,
    mvp: bool = False,
    svp: bool = False,
    k5: str = "-",
    k4: str = "-",
    k3: str = "-",
    clutches: str = "-",
    first_kills: str = "-",
    compact: bool = False,
) -> list[str]:
    marks: list[str] = []
    if mvp:
        marks.append("MVP")
    elif svp:
        marks.append("SVP")
    if k5 not in {"-", "0", ""}:
        marks.append("五杀" if (compact or k5 == "1") else f"五杀×{_esc(k5)}")
    if k4 not in {"-", "0", ""}:
        marks.append("四杀" if (compact or k4 == "1") else f"四杀×{_esc(k4)}")
    if k3 not in {"-", "0", ""} and (not compact or k5 in {"-", "0"}):
        marks.append("三杀" if (compact or k3 == "1") else f"三杀×{_esc(k3)}")
    if clutches not in {"-", "0", ""}:
        marks.append(f"残局×{_esc(clutches)}")
    if first_kills not in {"-", "0", ""} and not compact:
        marks.append(f"首杀×{_esc(first_kills)}")
    return marks


def _render_cs2_spotlight_strip(match: MatchSnapshot) -> str:
    members = [pl for pl in match.players if pl.is_group_member]
    if not members:
        return ""
    lead = max(members, key=lambda pl: (_num(pl.rating) or -1.0, _num(pl.kills) or -1.0))
    k5 = lead.k5 if lead.k5 != "-" else (match.k5 if lead.steam_id == match.steam_id else "-")
    k4 = lead.k4 if lead.k4 != "-" else (match.k4 if lead.steam_id == match.steam_id else "-")
    k3 = lead.k3 if lead.k3 != "-" else (match.k3 if lead.steam_id == match.steam_id else "-")
    cl = lead.clutches if lead.clutches != "-" else (match.clutches if lead.steam_id == match.steam_id else "-")
    fk = lead.first_kills if lead.first_kills != "-" else (match.first_kills if lead.steam_id == match.steam_id else "-")
    marks = _cs2_honor_marks(mvp=lead.mvp, svp=lead.svp, k5=k5, k4=k4, k3=k3, clutches=cl, first_kills=fk)
    marks_html = f'<span class="focus-marks">{" · ".join(marks)}</span>' if marks else ""
    we_lbl = "RWS" if match.source == "fivee" else "WE"
    elo_lbl = "5E 分" if match.source == "fivee" else "完美分"
    fourth_lbl = "爆头率" if lead.hs_rate != "-" else ("KAST" if lead.kast != "-" else we_lbl)
    fourth_val = lead.hs_rate if lead.hs_rate != "-" else (lead.kast if lead.kast != "-" else lead.we)
    elo_cls = "pos" if lead.score_change.startswith("+") else (
        "neg" if lead.score_change.startswith("-") and lead.score_change != "-" else ""
    )
    chg_span = (
        f' <em class="{elo_cls}">{_esc(lead.score_change)}</em>'
        if lead.score_change not in {"-", "0", ""}
        else ""
    )
    mates_txt = ""
    if len(members) > 1:
        extra = "　".join(
            f"{_esc(m.name)} {_esc(m.kills)}/{_esc(m.assists)}/{_esc(m.deaths)} (R {_esc(m.rating)})"
            for m in members
            if m.steam_id != lead.steam_id
        )
        mates_txt = f'<span class="focus-sep">｜</span><span>同局：{extra}</span>'
    return (
        '<section class="focus-strip">'
        '<div class="focus-who">'
        '<div class="focus-label">本局焦点</div>'
        f'<div class="focus-name"><strong>{_esc(lead.name)}</strong>{marks_html}</div>'
        f'<div class="focus-sub"><span>{elo_lbl} {_esc(lead.pvp_score)}{chg_span}</span>{mates_txt}</div>'
        "</div>"
        '<div class="focus-kpis">'
        f'<div class="fkpi"><strong>{_esc(lead.rating)}</strong><span>Rating</span></div>'
        f'<div class="fkpi"><strong>{_esc(lead.kills)}/{_esc(lead.assists)}/{_esc(lead.deaths)}</strong><span>K / A / D</span></div>'
        f'<div class="fkpi"><strong>{_esc(lead.adr)}</strong><span>ADR</span></div>'
        f'<div class="fkpi"><strong>{_esc(fourth_val)}</strong><span>{fourth_lbl}</span></div>'
        "</div></section>"
    )


_CS2_MATCH_EDITORIAL_CSS = f"""
*{{box-sizing:border-box}}html,body{{margin:0;padding:0;background:#0D0D0F}}
body{{font-family:{HUD_FONT_STACK};color:#F4F4F5;font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}}
.match-card{{width:1120px;background:#0D0D0F;overflow:hidden;position:relative}}
.slab{{background:var(--slab);padding:42px 52px 38px;display:flex;justify-content:space-between;align-items:flex-end;gap:36px;border-bottom:1px solid rgba(255,255,255,.14)}}
.slab-left{{min-width:0;flex:1}}
.slab-kicker{{margin:0 0 10px;font-size:13px;font-weight:500;letter-spacing:.14em;color:rgba(255,255,255,.78)}}
.slab h1{{margin:0;font-size:44px;line-height:1.12;font-weight:700;color:#FAFAFA;letter-spacing:-.02em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.slab-meta{{margin-top:12px;font-size:13.5px;color:rgba(255,255,255,.76);letter-spacing:.02em}}
.slab-right{{display:flex;align-items:center;gap:26px;flex:0 0 auto}}
.slab-stamp{{font-size:76px;line-height:1;font-weight:700;color:#FFFFFF;letter-spacing:-.02em}}
.slab-stamp.two{{font-size:48px;letter-spacing:.05em}}
.slab-div{{width:1px;height:64px;background:rgba(255,255,255,.28)}}
.slab-score{{display:flex;align-items:baseline;gap:12px;white-space:nowrap}}
.slab-score strong{{font-size:80px;line-height:.96;font-weight:700;letter-spacing:-.04em;color:#FFFFFF}}
.slab-score strong.dim{{color:rgba(255,255,255,.72)}}
.slab-score span{{font-size:50px;font-weight:400;color:rgba(255,255,255,.45);transform:translateY(-6px)}}
.canvas{{padding:36px 52px 42px}}
.focus-strip{{display:flex;justify-content:space-between;align-items:flex-end;gap:32px;padding:0 0 26px;margin-bottom:30px;border-bottom:1px solid rgba(255,255,255,.09)}}
.focus-who{{min-width:0;flex:1}}
.focus-label{{font-size:11px;font-weight:500;letter-spacing:.16em;color:#6E6E77;margin-bottom:7px}}
.focus-name{{display:flex;align-items:baseline;flex-wrap:wrap;gap:12px}}
.focus-name strong{{font-size:24px;font-weight:700;color:#F4F4F5;max-width:320px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.focus-marks{{font-size:13px;font-weight:500;color:#A1A1AA;letter-spacing:.04em}}
.focus-sub{{margin-top:7px;font-size:12.5px;color:#8E8E96;display:flex;align-items:center;flex-wrap:wrap;gap:8px}}
.focus-sub em{{font-style:normal;font-weight:700}}
.focus-sep{{color:#3F3F46}}
.focus-kpis{{display:flex;gap:38px;text-align:right;flex:0 0 auto}}
.fkpi strong{{display:block;font-size:30px;line-height:1.05;font-weight:700;color:#F4F4F5;letter-spacing:-.02em}}
.fkpi span{{display:block;margin-top:6px;font-size:11px;font-weight:500;color:#6E6E77;letter-spacing:.06em}}
.pos,.positive{{color:#2EB897!important}}.neg,.negative{{color:#E0525E!important}}
"""


_CS2_SCOREBOARD_CSS = """
.teams{display:grid;grid-template-columns:1fr 1fr;gap:44px}
.team-col{min-width:0}
.team-header{display:flex;align-items:baseline;justify-content:space-between;padding-bottom:12px;border-bottom:1px solid rgba(255,255,255,.12)}
.team-header>div{display:flex;align-items:baseline;min-width:0;gap:10px}
.team-header strong{max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:17px;font-weight:700;color:#D4D4D8}
.team-win .team-header strong{color:#F4F4F5}
.team-header b{font-size:26px;font-weight:700;color:#71717A;line-height:1}
.team-win .team-header b{color:#F4F4F5}
.winner{color:#2EB897;font-size:11.5px;font-weight:700;letter-spacing:.08em}
.table-head,.player-row{display:grid;grid-template-columns:18px minmax(134px,1fr) 68px 36px 44px 40px 34px 52px;align-items:center;column-gap:5px}
.table-head{min-height:34px;padding:0 8px 0 12px;color:#6E6E77;font-size:10.5px;font-weight:500;text-align:right;border-bottom:1px solid rgba(255,255,255,.06)}
.table-head span:nth-child(1),.table-head span:nth-child(2){text-align:left}
.player-row{min-height:52px;padding:7px 8px 7px 12px;color:#8E8E96;border-bottom:1px solid rgba(255,255,255,.055);font-size:12.5px;text-align:right}
.player-row.group-member{background:rgba(255,255,255,.032);box-shadow:inset 3px 0 0 var(--accent);color:#F4F4F5}
.rank{text-align:left;color:#52525B;font-size:11px}
.player-name{min-width:0;text-align:left}
.player-name strong{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#A1A1AA;font-size:13px;font-weight:500}
.player-row.group-member .player-name strong{color:#F4F4F5;font-weight:700}
.player-sub{display:block;margin-top:2px;font-size:10.5px;color:#71717A;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.member-mark{color:var(--accent);font-weight:700}
.rating-val{font-weight:700;color:#D4D4D8}
.player-row.group-member .rating-val{color:#F4F4F5}
.pvp-score{font-size:12px}
.pvp-score small{display:block;margin-top:1px;font-size:10px;font-weight:700}
.empty-team{padding:28px 0;color:#6E6E77;text-align:center;font-size:12.5px}
.epigraph{margin-top:32px;padding:2px 0 2px 20px;border-left:2px solid rgba(255,255,255,.22)}
.commentary-body{display:grid;grid-template-columns:minmax(168px,.65fr) minmax(0,2.35fr);column-gap:18px;row-gap:7px}
.commentary-player{grid-column:1;color:#F4F4F5;font-size:12.5px;font-weight:700;line-height:1.65}
.commentary-text{grid-column:2;color:#D4D4D8;font-size:13px;line-height:1.65}
.commentary-text.full{grid-column:1/-1;color:#D4D4D8;font-size:13.5px;line-height:1.72}
.commentary-note{grid-column:1/-1;margin-top:4px;color:#52525B;font-size:11px}
footer{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-top:30px;padding-top:14px;border-top:1px solid rgba(255,255,255,.07);color:#52525B;font-size:11px;letter-spacing:.04em}
.foot-left{max-width:740px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
"""


def _render_cs2_team_rows(match: MatchSnapshot, team: int) -> str:
    rows: list[str] = []
    for idx, pl in enumerate((p for p in match.players if p.team == team), start=1):
        marks = _cs2_honor_marks(
            mvp=pl.mvp, svp=pl.svp, k5=pl.k5, k4=pl.k4, k3=pl.k3, clutches=pl.clutches, compact=True
        )
        sub_parts: list[str] = []
        if pl.is_group_member:
            sub_parts.append('<span class="member-mark">群成员</span>')
        if marks:
            sub_parts.extend(marks[:2])
        sub_html = f'<span class="player-sub">{" · ".join(sub_parts)}</span>' if sub_parts else ""
        chg_cls = (
            "positive"
            if pl.score_change.startswith("+")
            else ("negative" if pl.score_change.startswith("-") and pl.score_change != "-" else "")
        )
        chg_html = (
            f'<small class="{chg_cls}">{_esc(pl.score_change)}</small>'
            if pl.score_change not in {"-", "0", ""}
            else ""
        )
        row_cls = "player-row group-member" if pl.is_group_member else "player-row"
        rows.append(
            f'<div class="{row_cls}">'
            f'<div class="rank">{idx}</div>'
            f'<div class="player-name"><strong>{_esc(pl.name)}</strong>{sub_html}</div>'
            f'<div>{_esc(pl.kills)}/{_esc(pl.assists)}/{_esc(pl.deaths)}</div>'
            f'<div>{_esc(pl.kd)}</div>'
            f'<div class="rating-val">{_esc(pl.rating)}</div>'
            f'<div>{_esc(pl.adr)}</div>'
            f'<div>{_esc(pl.we)}</div>'
            f'<div class="pvp-score">{_esc(pl.pvp_score)}{chg_html}</div>'
            "</div>"
        )
    return "".join(rows) or '<div class="empty-team">暂无该队玩家数据</div>'


def _render_cs2_commentary(commentary: str | None) -> str:
    if not commentary:
        return ""
    lines = [ln.strip() for ln in commentary.splitlines() if ln.strip()]
    while lines and ("赛后 AI 锐评" in lines[0] or "赛后锐评" in lines[0]):
        lines.pop(0)
    lines = [ln for ln in lines if not ln.startswith("赛果核对：")]
    if not lines:
        return ""
    parts: list[str] = []
    paired_player = False
    for ln in lines:
        if ln.startswith("不想被点评"):
            parts.append(f'<div class="commentary-note">{_esc(ln)}</div>')
            paired_player = False
        elif "｜" in ln:
            parts.append(f'<div class="commentary-player">{_esc(ln)}</div>')
            paired_player = True
        else:
            cls = "commentary-text" if paired_player else "commentary-text full"
            parts.append(f'<div class="{cls}">{_esc(ln)}</div>')
    return (
        '<section class="epigraph" data-testid="match-commentary">'
        f'<div class="commentary-body">{"".join(parts)}</div></section>'
    )


def render_cs2_match_hud_html(
    match: MatchSnapshot,
    *,
    avatar_data_uri: str | None = None,
    commentary: str | None = None,
) -> str:
    if not match.players:
        return render_cs2_single_match_hud_html(match, avatar_data_uri=avatar_data_uri)
    plat_lbl, source_footer, _ = cs2_platform_meta(match)
    _, map_disp = cs2_map_theme(match.map_name)
    thm = cs2_outcome_theme(match)
    winner = thm["winner"]
    we_lbl = "RWS" if match.source == "fivee" else "WE"
    elo_lbl = "5E 分" if match.source == "fivee" else "完美分"

    def team_col(team: int, name: str, score: str) -> str:
        is_win = winner == team
        win_tag = '<span class="winner">胜方</span>' if is_win else ""
        c_cls = f"team-col team-{team}" + (" team-win" if is_win else "")
        return (
            f'<section class="{c_cls}">'
            f'<header class="team-header"><div><strong>{_esc(name)}</strong>{win_tag}</div><b>{_esc(score)}</b></header>'
            f'<div class="table-head"><span>#</span><span>玩家</span><span>K / A / D</span><span>K/D</span><span>Rating</span><span>ADR</span><span>{we_lbl}</span><span>{elo_lbl}</span></div>'
            f'<div class="team-rows">{_render_cs2_team_rows(match, team)}</div></section>'
        )

    mem_names = "、".join(pl.name for pl in match.players if pl.is_group_member)
    foot_left = (
        f"群成员 · {_esc(mem_names)}  ·  共 {len(match.players)} 名玩家"
        if mem_names
        else f"共 {len(match.players)} 名玩家"
    )
    mode_lbl = "竞技对局" if match.mode == plat_lbl else match.mode
    kicker = f"{_esc(plat_lbl)}  ·  {_esc(mode_lbl)}"
    map_title = (
        f"{_esc(map_disp)} · {_esc(match.map_name)}"
        if map_disp and map_disp not in match.map_name
        else _esc(match.map_name)
    )
    dur_part = f"  ·  {_esc(match.duration)}" if match.duration and match.duration != "-" else ""
    half_part = f"  ·  半场 {_esc(match.half_score)}" if match.half_score else ""
    meta_html = f"{_esc(match.ended_at)}{dur_part}{half_part}"
    mem_teams = {pl.team for pl in match.players if pl.is_group_member and pl.team in {1, 2}}
    flip = mem_teams == {2}
    t_left = (2, match.team2_name, match.team2_score) if flip else (1, match.team1_name, match.team1_score)
    t_right = (1, match.team1_name, match.team1_score) if flip else (2, match.team2_name, match.team2_score)
    two_cls = " two" if len(thm["stamp"]) > 1 else ""
    sc_l_cls = ' class="dim"' if (winner in {1, 2} and winner != t_left[0]) else ""
    sc_r_cls = ' class="dim"' if (winner in {1, 2} and winner != t_right[0]) else ""
    spotlight_html = _render_cs2_spotlight_strip(match)
    comm_html = _render_cs2_commentary(commentary)

    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><link rel="icon" href="data:,"><style>'
        + _CS2_MATCH_EDITORIAL_CSS
        + _CS2_SCOREBOARD_CSS
        + f":root{{--slab:{thm['slab']};--accent:{thm['accent']}}}"
        + "</style></head><body>"
        + f'<main id="match-card" class="match-card outcome-{thm["kind"]}" data-testid="match-card">'
        + f'<header class="slab"><div class="slab-left"><p class="slab-kicker">{kicker}</p>'
        + f'<h1>{map_title}</h1><div class="slab-meta">{meta_html}</div></div>'
        + f'<div class="slab-right"><div class="slab-stamp{two_cls}">{_esc(thm["stamp"])}</div>'
        + '<div class="slab-div"></div>'
        + f'<div class="slab-score"><strong{sc_l_cls}>{_esc(t_left[2])}</strong><span>:</span><strong{sc_r_cls}>{_esc(t_right[2])}</strong></div></div></header>'
        + '<div class="canvas">'
        + spotlight_html
        + f'<div class="teams">{team_col(*t_left)}{team_col(*t_right)}</div>'
        + comm_html
        + f'<footer><span class="foot-left">{foot_left}</span><span>{_esc(source_footer)}  ·  {_esc(match.match_id)}</span></footer>'
        + "</div></main></body></html>"
    )


def render_cs2_single_match_hud_html(
    match: MatchSnapshot,
    *,
    avatar_data_uri: str | None = None,
) -> str:
    plat_lbl, source_footer, fallback_avatar = cs2_platform_meta(match)
    _, map_disp = cs2_map_theme(match.map_name)
    thm = cs2_outcome_theme(match)
    reg = DataUriRegistry()
    av_cls = reg.register(avatar_data_uri)
    if av_cls:
        avatar = (
            f'<div class="match-avatar"><div class="av-img {av_cls}" role="img" '
            f'aria-label="{_esc(match.name)} 头像"></div></div>'
        )
    else:
        avatar = f'<div class="match-avatar match-avatar-fallback" aria-hidden="true">{fallback_avatar}</div>'
    marks = _cs2_honor_marks(
        mvp=match.mvp,
        svp=match.svp,
        k5=match.k5,
        k4=match.k4,
        k3=match.k3,
        clutches=match.clutches,
        first_kills=match.first_kills,
    )
    marks_html = f'<span class="s-marks">{" · ".join(marks)}</span>' if marks else ""
    chg_cls = (
        "positive"
        if match.score_change.startswith("+")
        else ("negative" if match.score_change not in {"-", "0", ""} and match.score_change.startswith("-") else "")
    )
    we_lbl = "RWS" if match.source == "fivee" else "WE"
    elo_lbl = "5E 分" if match.source == "fivee" else "完美分"
    mode_lbl = "竞技对局" if match.mode == plat_lbl else match.mode
    kicker = f"{_esc(plat_lbl)}  ·  {_esc(mode_lbl)}  ·  {_esc(match.result_label)}"
    map_title = (
        f"{_esc(map_disp)} · {_esc(match.map_name)}"
        if map_disp and map_disp not in match.map_name
        else _esc(match.map_name)
    )
    dur_part = f"  ·  {_esc(match.duration)}" if match.duration and match.duration != "-" else ""
    half_part = f"  ·  半场 {_esc(match.half_score)}" if match.half_score else ""
    two_cls = " two" if len(thm["stamp"]) > 1 else ""
    own_dim = ' class="dim"' if thm["kind"] == "loss" else ""
    opp_dim = ' class="dim"' if thm["kind"] == "win" else ""

    css = (
        _CS2_MATCH_EDITORIAL_CSS
        + reg.css()
        + f""":root{{--slab:{thm['slab']};--accent:{thm['accent']}}}
.match-card.single{{width:980px}}
.s-head{{display:flex;align-items:center;justify-content:space-between;gap:24px;padding-bottom:26px;border-bottom:1px solid rgba(255,255,255,.09)}}
.s-player{{min-width:0;flex:1}}
.s-player h2{{margin:0;font-size:28px;font-weight:700;color:#F4F4F5;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.s-sub{{margin-top:7px;color:#8E8E96;font-size:12.5px;display:flex;align-items:center;gap:12px;flex-wrap:wrap}}
.s-marks{{color:#D4D4D8;font-weight:500}}
.match-avatar{{width:56px;height:56px;flex:0 0 56px;border-radius:6px;overflow:hidden;background:#18181B}}
.av-img{{width:100%;height:100%}}
.match-avatar-fallback{{display:grid;place-items:center;color:#A1A1AA;font-size:16px;font-weight:700;letter-spacing:.06em}}
.s-stats{{display:grid;grid-template-columns:repeat(6,1fr);gap:22px;padding:28px 0;border-bottom:1px solid rgba(255,255,255,.09)}}
.s-stat label{{display:block;color:#6E6E77;font-size:11px;font-weight:500;letter-spacing:.08em}}
.s-stat strong{{display:block;margin-top:8px;font-size:26px;font-weight:700;color:#F4F4F5;letter-spacing:-.02em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
footer{{display:flex;justify-content:space-between;margin-top:24px;color:#52525B;font-size:11px;letter-spacing:.04em}}
"""
    )
    return (
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><link rel="icon" href="data:,"><style>{css}</style></head><body>'
        f'<main id="match-card" class="match-card single outcome-{thm["kind"]}" data-testid="match-card">'
        f'<header class="slab"><div class="slab-left"><p class="slab-kicker">{kicker}</p>'
        f'<h1>{map_title}</h1><div class="slab-meta">{_esc(match.ended_at)}{dur_part}{half_part}</div></div>'
        f'<div class="slab-right"><div class="slab-stamp{two_cls}">{_esc(thm["stamp"])}</div><div class="slab-div"></div>'
        f'<div class="slab-score"><strong{own_dim}>{_esc(match.own_score)}</strong><span>:</span><strong{opp_dim}>{_esc(match.opponent_score)}</strong></div></div></header>'
        f'<div class="canvas"><section class="s-head"><div class="s-player"><h2>{_esc(match.name)}</h2>'
        f'<div class="s-sub"><span>账号 · {_esc(match.steam_id or "-")}</span>{marks_html}</div></div>{avatar}</section>'
        f'<section class="s-stats">'
        f'<div class="s-stat"><label>K / A / D</label><strong>{_esc(match.kills)}/{_esc(match.assists)}/{_esc(match.deaths)}</strong></div>'
        f'<div class="s-stat"><label>K / D</label><strong>{_esc(match.kd)}</strong></div>'
        f'<div class="s-stat"><label>Rating</label><strong>{_esc(match.rating)}</strong></div>'
        f'<div class="s-stat"><label>{we_lbl}</label><strong>{_esc(match.we)}</strong></div>'
        f'<div class="s-stat"><label>{elo_lbl}</label><strong>{_esc(match.pvp_score)}</strong></div>'
        f'<div class="s-stat"><label>分数变化</label><strong class="{chg_cls}">{_esc(match.score_change)}</strong></div></section>'
        f'<footer><span>对局 {_esc(match.match_id)}</span><span>{_esc(source_footer)}</span></footer></div></main></body></html>'
    )


def render_cs2_history_ledger_html(
    history: MatchHistorySnapshot,
    *,
    avatar_data_uri: str | None = None,
) -> str:
    fivee = history.source == "fivee"
    official = history.source == "official"
    plat_name = "5E对战平台" if fivee else ("CS2 官方匹配" if official else "完美世界竞技平台")
    we_lbl = "RWS" if fivee else "WE"
    acct_lbl = f"5E ID · {history.player_id}" if fivee else f"SteamID · {history.steam_id}"
    reg = DataUriRegistry()
    av_cls = reg.register(avatar_data_uri)
    fb_txt = "5E" if fivee else ("MM" if official else "PW")
    av_html = (
        f'<div class="top-av"><i class="av-pic {av_cls}"></i></div>'
        if av_cls
        else f'<div class="top-av top-av-fb">{fb_txt}</div>'
    )
    rows: list[str] = []
    for m in history.matches[:10]:
        cls = "win" if m.result == "win" else ("loss" if m.result == "loss" else "draw")
        stamp = "胜" if cls == "win" else ("败" if cls == "loss" else "平")
        _, map_cn = cs2_map_theme(m.map_name)
        map_disp = f"{map_cn} · {m.map_name}" if map_cn and map_cn not in m.map_name else m.map_name
        marks = _cs2_honor_marks(mvp=m.mvp, svp=m.svp, compact=True)
        if m.rank_label:
            marks.insert(0, m.rank_label)
        marks_html = f'<span class="m-marks">{" · ".join(_esc(x) for x in marks)}</span>' if marks else ""
        elo_c = "pos" if m.score_change.startswith("+") else ("neg" if m.score_change.startswith("-") and m.score_change != "-" else "")
        elo_sub = f"{m.pvp_score} ({m.score_change})" if m.pvp_score != "-" and m.score_change != "-" else (m.pvp_score if m.pvp_score != "-" else m.score_change)
        dur = f"  ·  {_esc(m.duration)}" if m.duration and m.duration != "-" else ""
        rows.append(
            f'<div class="m-row {cls}">'
            f'<div><span class="m-stamp {cls}">{stamp}</span></div>'
            f'<div class="m-score">{_esc(m.own_score)}:{_esc(m.opponent_score)}</div>'
            f'<div class="m-map"><div><strong>{_esc(map_disp)}</strong>{marks_html}</div>'
            f'<small>{_esc(m.mode)}{dur}  ·  {_esc(m.ended_at)}</small></div>'
            f'<div class="m-kad"><strong>{_esc(m.kills)}/{_esc(m.assists)}/{_esc(m.deaths)}</strong><small>K/D {_esc(m.kd)} · {we_lbl} {_esc(m.we)}</small></div>'
            f'<div class="m-rt"><strong>{_esc(m.rating)}</strong><small class="{elo_c}">{_esc(elo_sub)}</small></div></div>'
        )
    body_rows = "".join(rows) or '<div class="empty">暂无近期公开对局记录</div>'
    tot_c = "pos" if history.elo_change.startswith("+") else ("neg" if history.elo_change.startswith("-") and history.elo_change != "-" else "")
    return _assemble_cs2_ledger_doc(history, plat_name, acct_lbl, we_lbl, av_html, body_rows, tot_c, reg.css())


def _assemble_cs2_ledger_doc(
    history: MatchHistorySnapshot,
    plat_name: str,
    acct_lbl: str,
    we_lbl: str,
    av_html: str,
    body_rows: str,
    tot_c: str,
    dimg_css: str,
) -> str:
    css = f"""
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:1080px;background:#0D0D0F;color:#F4F4F5;font-family:{HUD_FONT_STACK};font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}}
.av-pic{{display:block;width:100%;height:100%;background-repeat:no-repeat;background-size:cover;background-position:center}}
#history-card{{width:1080px;padding:48px 56px 42px;background:#0D0D0F}}
.top{{display:flex;justify-content:space-between;align-items:flex-end;gap:28px;padding-bottom:28px;border-bottom:1px solid rgba(255,255,255,.12)}}
.top-id{{display:flex;align-items:center;gap:20px;min-width:0}}
.top-av{{width:56px;height:56px;flex:0 0 56px;border-radius:6px;overflow:hidden;background:#18181B}}
.top-av-fb{{display:grid;place-items:center;color:#A1A1AA;font-size:16px;font-weight:700}}
.kicker{{color:#6E6E77;font-size:12.5px;font-weight:500;letter-spacing:.16em;margin-bottom:6px}}
.name{{font-size:38px;font-weight:700;color:#FAFAFA;line-height:1.1;letter-spacing:-.02em}}
.meta{{color:#8E8E96;font-size:13.5px;margin-top:7px}}
.kpis{{display:flex;gap:36px;text-align:right;flex:0 0 auto}}
.kpi strong{{display:block;font-size:32px;line-height:1.05;font-weight:700;color:#F4F4F5;letter-spacing:-.02em}}
.kpi span{{display:block;font-size:11px;font-weight:500;color:#6E6E77;margin-top:6px;letter-spacing:.06em}}
.l-head,.m-row{{display:grid;grid-template-columns:56px 86px minmax(220px,1fr) 170px 140px;align-items:center;gap:14px}}
.l-head{{min-height:40px;padding:0 12px 0 18px;font-size:11px;font-weight:500;color:#6E6E77;border-bottom:1px solid rgba(255,255,255,.07)}}
.l-head span:nth-child(4),.l-head span:nth-child(5){{text-align:right}}
.m-row{{min-height:66px;padding:10px 12px 10px 18px;border-bottom:1px solid rgba(255,255,255,.055);--bar:#52525B;box-shadow:inset 3px 0 0 var(--bar)}}
.m-row.win{{--bar:#0D6B56}}.m-row.loss{{--bar:#9E1F28}}
.m-stamp{{display:inline-flex;align-items:center;justify-content:center;min-width:34px;height:30px;padding:0 8px;font-weight:700;font-size:15px;color:#FAFAFA;background:#3A3A40}}
.m-stamp.win{{background:#0D6B56}}.m-stamp.loss{{background:#9E1F28}}
.m-score{{font-size:21px;font-weight:700;color:#D4D4D8}}.m-row.win .m-score{{color:#F4F4F5}}
.m-map strong{{font-size:15.5px;font-weight:700;color:#F4F4F5}}.m-marks{{margin-left:10px;font-size:12px;color:#A1A1AA;font-weight:500}}
.m-map small,.m-kad small,.m-rt small{{display:block;margin-top:3px;font-size:11.5px;color:#6E6E77}}
.m-kad,.m-rt{{text-align:right}}.m-kad strong{{font-size:15px;color:#E4E4E7;font-weight:500}}
.m-rt strong{{font-size:17px;color:#F4F4F5;font-weight:700}}
.pos{{color:#2EB897!important;font-weight:700}}.neg{{color:#E0525E!important;font-weight:700}}
.empty{{padding:36px 0;text-align:center;color:#6E6E77;font-size:13.5px}}
footer{{margin-top:24px;padding-top:14px;border-top:1px solid rgba(255,255,255,.07);display:flex;justify-content:space-between;font-size:11px;color:#52525B;letter-spacing:.04em}}
{dimg_css}
"""
    rec_txt = f"近 {history.total} 场 {history.wins}胜 {history.losses}负" + (f" {history.draws}平" if history.draws else "")
    return (
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>{css}</style></head><body>'
        f'<main id="history-card" data-testid="history-card"><header class="top"><div class="top-id">{av_html}<div>'
        f'<div class="kicker">{_esc(plat_name)}  ·  近期战绩账本</div>'
        f'<div class="name">{_esc(history.name)}</div>'
        f'<div class="meta">{_esc(acct_lbl)}  ·  {_esc(rec_txt)}</div></div></div>'
        f'<div class="kpis"><div class="kpi"><strong>{_esc(history.win_rate)}</strong><span>近期胜率</span></div>'
        f'<div class="kpi"><strong>{_esc(history.avg_rating)}</strong><span>平均 Rating</span></div>'
        f'<div class="kpi"><strong class="{tot_c}">{_esc(history.elo_change)}</strong><span>ELO 净变</span></div></div></header>'
        f'<section><div class="l-head"><span>胜负</span><span>比分</span><span>地图 / 对局时间</span><span>K / A / D · {we_lbl}</span><span>Rating / ELO</span></div>{body_rows}</section>'
        f'<footer><span>CS2 近期战绩核对</span><span>{_esc(plat_name)}</span></footer></main></body></html>'
    )


def render_cs2_career_stats_html(
    stats: StatsSnapshot,
    *,
    avatar_data_uri: str | None = None,
) -> str:
    official = stats.source == "official"
    plat_lbl = "CS2 官方匹配" if official else "完美世界竞技平台"
    score_lbl = "战绩汇总" if official else "完美天梯分"
    rt_val = _num(stats.rating)
    slab_hex = "#0D6B56" if (rt_val is None or rt_val >= 1.0) else "#27272A"
    reg = DataUriRegistry()
    av_cls = reg.register(avatar_data_uri)
    av_html = (
        f'<div class="st-av"><i class="av-pic {av_cls}"></i></div>'
        if av_cls
        else f'<div class="st-av st-av-fb">{"MM" if official else "PW"}</div>'
    )
    map_rows = "".join(
        f'<div class="mp-row"><div class="mp-top"><strong>{_esc(m.name)}</strong><span>{_esc(m.matches)} 场 · 胜率 {_esc(m.win_rate)}</span></div>'
        f'<div class="mp-bar"><i style="width:{max(4.0, min(100.0, m.win_percent or 0.0)):.1f}%"></i></div></div>'
        for m in stats.maps[:4]
    ) or '<div class="empty">暂无常用地图统计</div>'
    wp_rows = "".join(
        f'<div class="wp-row"><strong>{_esc(w.name)}</strong><span><b>{_esc(w.kills)}</b> 击杀</span></div>'
        for w in stats.weapons[:4]
    ) or '<div class="empty">暂无常用武器统计</div>'
    css = f"""
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:1040px;background:#0D0D0F;color:#F4F4F5;font-family:{HUD_FONT_STACK};font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}}
.av-pic{{display:block;width:100%;height:100%;background-repeat:no-repeat;background-size:cover;background-position:center}}
#stats-card{{width:1040px;background:#0D0D0F;overflow:hidden}}
.slab{{background:{slab_hex};padding:40px 52px 36px;display:flex;justify-content:space-between;align-items:flex-end;gap:32px;border-bottom:1px solid rgba(255,255,255,.14)}}
.id-wrap{{display:flex;align-items:center;gap:20px;min-width:0}}
.st-av{{width:64px;height:64px;flex:0 0 64px;border-radius:6px;overflow:hidden;background:rgba(0,0,0,.28)}}
.st-av-fb{{display:grid;place-items:center;font-size:18px;font-weight:700;color:#FAFAFA}}
.kicker{{font-size:12.5px;letter-spacing:.16em;color:rgba(255,255,255,.78);margin-bottom:8px}}
h1{{font-size:40px;font-weight:700;color:#FFFFFF;line-height:1.1;letter-spacing:-.02em}}
.sub{{margin-top:8px;font-size:13px;color:rgba(255,255,255,.76)}}
.rt-box{{text-align:right}}.rt-box strong{{display:block;font-size:68px;line-height:.95;font-weight:700;color:#FFFFFF;letter-spacing:-.03em}}
.rt-box span{{display:block;margin-top:8px;font-size:12px;letter-spacing:.14em;color:rgba(255,255,255,.78)}}
.canvas{{padding:34px 52px 40px}}
.kpis{{display:grid;grid-template-columns:repeat(6,1fr);gap:22px;padding-bottom:28px;border-bottom:1px solid rgba(255,255,255,.09)}}
.kpi label{{display:block;font-size:11px;color:#6E6E77;letter-spacing:.08em}}.kpi strong{{display:block;margin-top:8px;font-size:26px;color:#F4F4F5}}
.cols{{display:grid;grid-template-columns:1.15fr .85fr;gap:44px;padding:28px 0;border-bottom:1px solid rgba(255,255,255,.09)}}
.sec-t{{font-size:11.5px;letter-spacing:.14em;color:#6E6E77;margin-bottom:16px}}
.mp-row+.mp-row{{margin-top:16px}}.mp-top{{display:flex;justify-content:space-between;font-size:13.5px;margin-bottom:7px}}
.mp-top span{{color:#8E8E96}}.mp-bar{{height:4px;background:rgba(255,255,255,.08)}}.mp-bar i{{display:block;height:100%;background:#2EB897}}
.wp-row{{display:flex;justify-content:space-between;padding:11px 0;border-bottom:1px solid rgba(255,255,255,.055);font-size:14px}}
.wp-row span{{color:#8E8E96}}.wp-row b{{color:#F4F4F5;font-size:16px}}
.ep{{margin-top:24px;padding-left:18px;border-left:2px solid rgba(255,255,255,.22);color:#D4D4D8;font-size:13.5px}}
footer{{display:flex;justify-content:space-between;margin-top:26px;padding-top:14px;border-top:1px solid rgba(255,255,255,.07);color:#52525B;font-size:11px;letter-spacing:.04em}}
.empty{{color:#6E6E77;font-size:13px;padding:12px 0}}
{reg.css()}
"""
    return _finish_cs2_career_html(stats, plat_lbl, score_lbl, av_html, map_rows, wp_rows, css)


def _finish_cs2_career_html(
    stats: StatsSnapshot,
    plat_lbl: str,
    score_lbl: str,
    av_html: str,
    map_rows: str,
    wp_rows: str,
    css: str,
) -> str:
    summary_txt = stats.summary or "保持手感，下一局继续突破。"
    season_part = f"赛季 {stats.season}  ·  " if stats.season and stats.season != "-" else ""
    return (
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>{css}</style></head><body>'
        f'<main id="stats-card" data-testid="stats-card"><header class="slab"><div class="id-wrap">{av_html}<div>'
        f'<div class="kicker">{_esc(plat_lbl)}  ·  生涯数据档案</div><h1>{_esc(stats.name)}</h1>'
        f'<div class="sub">{_esc(season_part)}SteamID · {_esc(stats.steam_id)}</div></div></div>'
        f'<div class="rt-box"><strong>{_esc(stats.rating)}</strong><span>PW RATING</span></div></header>'
        f'<div class="canvas"><section class="kpis">'
        f'<div class="kpi"><label>{_esc(score_lbl)}</label><strong>{_esc(stats.score)}</strong></div>'
        f'<div class="kpi"><label>总胜率</label><strong>{_esc(stats.win_rate)}</strong></div>'
        f'<div class="kpi"><label>K / D</label><strong>{_esc(stats.kd)}</strong></div>'
        f'<div class="kpi"><label>场均 ADR</label><strong>{_esc(stats.adr)}</strong></div>'
        f'<div class="kpi"><label>爆头率</label><strong>{_esc(stats.headshot_rate)}</strong></div>'
        f'<div class="kpi"><label>总场次</label><strong>{_esc(stats.matches)}</strong></div></section>'
        f'<section class="cols"><div><div class="sec-t">常用地图胜率</div>{map_rows}</div>'
        f'<div><div class="sec-t">主力武器击杀</div>{wp_rows}</div></section>'
        f'<div class="ep">{_esc(summary_txt)}  ·  总 K/A/D {_esc(stats.kills)}/{_esc(stats.assists)}/{_esc(stats.deaths)}</div>'
        f'<footer><span>RWS {_esc(stats.rws)}  ·  MVP {_esc(stats.mvp)}</span><span>{_esc(plat_lbl)}</span></footer></div></main></body></html>'
    )


def _extract_daily_editorial(commentary: str | None) -> str:
    if not commentary:
        return ""
    out: list[str] = []
    for raw in commentary.splitlines():
        ln = raw.strip()
        if not ln or ln.startswith(("🎮 CS2 每日群报", "📊 完美平台数据核对", "数据：", "• ")):
            continue
        out.append(ln)
    return "\n".join(out).strip()


def render_daily_summary_html(
    summary: DailyGroupSummary,
    *,
    commentary: str | None = None,
) -> str:
    members = summary.members[:14]
    tot_k = sum(m.kills for m in summary.members)
    tot_d = sum(m.deaths for m in summary.members)
    tot_w = sum(m.wins for m in summary.members)
    tot_m = sum(m.matches for m in summary.members)
    grp_kd = f"{tot_k / tot_d:.2f}" if tot_d > 0 else "-"
    grp_wr = f"{tot_w / tot_m * 100:.0f}%" if tot_m > 0 else "-"
    elo_vals = [m.elo_change for m in summary.members if m.elo_change is not None]
    net_elo = sum(elo_vals) if elo_vals else 0.0
    elo_txt = f"{net_elo:+.0f}" if elo_vals else "-"
    elo_cls = "pos" if net_elo > 0 else ("neg" if net_elo < 0 else "")

    honors_html = ""
    if members:
        mvp_m = max(members, key=lambda m: (m.avg_rating if m.avg_rating is not None else -1.0, m.kills))
        elo_m = max(members, key=lambda m: (m.elo_change if m.elo_change is not None else -9999.0, m.wins))
        grd_m = max(members, key=lambda m: (m.matches, m.kills))
        r_str = f"Rating {mvp_m.avg_rating:.2f}" if mvp_m.avg_rating is not None else f"{mvp_m.kills} 击杀"
        e_str = f"{elo_m.elo_change:+.0f} ELO" if elo_m.elo_change is not None else f"{elo_m.wins} 胜"
        g_str = f"{grd_m.matches} 场 · {grd_m.kills} 击杀"
        honors_html = (
            '<section class="honors">'
            f'<div class="honor"><span>今日最佳</span><strong>{_esc(mvp_m.name)}</strong><em>{_esc(r_str)}</em></div>'
            f'<div class="honor"><span>上分先锋</span><strong>{_esc(elo_m.name)}</strong><em>{_esc(e_str)}</em></div>'
            f'<div class="honor"><span>出战最多</span><strong>{_esc(grd_m.name)}</strong><em>{_esc(g_str)}</em></div></section>'
        )

    editorial = _extract_daily_editorial(commentary)
    ed_html = ""
    if editorial:
        paras = "".join(f"<p>{_esc(p)}</p>" for p in editorial.splitlines()[:6] if p.strip())
        ed_html = f'<section class="ed-wrap"><div class="ed-quote">{paras}</div></section>'

    rows: list[str] = []
    for idx, m in enumerate(members, 1):
        r_txt = f"{m.avg_rating:.2f}" if m.avg_rating is not None else "-"
        a_txt = f"{m.avg_adr:.1f}" if m.avg_adr is not None else "-"
        kd_txt = f"{m.kd:.2f}" if m.kd is not None else "-"
        e_t = f"{m.elo_change:+.0f}" if m.elo_change is not None else "-"
        e_c = "pos" if (m.elo_change or 0) > 0 else ("neg" if (m.elo_change or 0) < 0 else "")
        fav_map = m.maps[0][0] if m.maps else "未知地图"
        mvp_mark = f'<span class="mvp-mark">MVP×{m.mvp_count}</span>' if m.mvp_count > 0 else ""
        rows.append(
            f'<div class="d-row"><div class="d-rk">{idx:02d}</div>'
            f'<div class="d-nm"><div><strong>{_esc(m.name)}</strong>{mvp_mark}</div>'
            f'<span>常玩 {_esc(fav_map)}  ·  {m.matches} 场 {m.wins}胜 {m.losses}负 {m.draws}平</span></div>'
            f'<div>{m.kills}/{m.assists}/{m.deaths}</div>'
            f'<div>{kd_txt}</div>'
            f'<div class="d-rt">{r_txt}</div>'
            f'<div>{a_txt}</div>'
            f'<div class="d-elo {e_c}">{e_t}</div></div>'
        )
    note = (
        f'<div class="fail-note">另有 {summary.failed_members} 名成员接口暂不可用，未计入统计</div>'
        if summary.failed_members
        else ""
    )
    return _assemble_daily_summary_doc(
        summary, grp_wr, grp_kd, elo_txt, elo_cls, honors_html, ed_html, "".join(rows), note
    )


def _assemble_daily_summary_doc(
    summary: DailyGroupSummary,
    grp_wr: str,
    grp_kd: str,
    elo_txt: str,
    elo_cls: str,
    honors_html: str,
    ed_html: str,
    rows_html: str,
    note: str,
) -> str:
    date_iso = summary.summary_date.isoformat()
    css = f"""
*{{box-sizing:border-box}}html,body{{margin:0;padding:0;background:#0D0D0F}}
body{{font-family:{HUD_FONT_STACK};color:#F4F4F5;font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}}
#daily-summary-card{{width:1100px;padding:48px 56px 42px;background:#0D0D0F;overflow:hidden;position:relative}}
.head{{display:flex;justify-content:space-between;align-items:flex-end;gap:32px;padding-bottom:28px;border-bottom:1px solid rgba(255,255,255,.12)}}
.kicker{{font-size:12.5px;font-weight:500;color:#6E6E77;letter-spacing:.16em}}
h1{{margin:8px 0 8px;font-size:42px;font-weight:700;letter-spacing:-.02em;color:#FAFAFA;line-height:1.1}}
.sub{{font-size:13.5px;color:#8E8E96}}
.kpis{{display:flex;gap:38px;text-align:right;flex:0 0 auto}}
.kpi strong{{display:block;font-size:32px;line-height:1.05;font-weight:700;color:#F4F4F5;letter-spacing:-.02em}}
.kpi span{{display:block;margin-top:6px;font-size:11px;font-weight:500;color:#6E6E77;letter-spacing:.06em}}
.honors{{display:grid;grid-template-columns:repeat(3,1fr);gap:32px;padding:24px 0;border-bottom:1px solid rgba(255,255,255,.09)}}
.honor+.honor{{border-left:1px solid rgba(255,255,255,.08);padding-left:28px}}
.honor span{{display:block;font-size:11px;font-weight:500;letter-spacing:.14em;color:#6E6E77}}
.honor strong{{display:block;margin:8px 0 4px;font-size:22px;font-weight:700;color:#F4F4F5;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.honor em{{font-style:normal;font-size:13px;color:#A1A1AA}}
.ed-wrap{{padding:22px 0;border-bottom:1px solid rgba(255,255,255,.09)}}
.ed-quote{{padding-left:20px;border-left:2px solid rgba(255,255,255,.22)}}
.ed-quote p{{margin:0 0 6px;font-size:13.5px;line-height:1.72;color:#D4D4D8}}
.ed-quote p:last-child{{margin-bottom:0}}
.ledger{{margin-top:8px}}
.t-head,.d-row{{display:grid;grid-template-columns:36px minmax(240px,1fr) 112px 68px 88px 88px 84px;align-items:center;gap:12px;padding:0 8px;text-align:right}}
.t-head{{min-height:38px;font-size:10.5px;font-weight:500;color:#6E6E77;border-bottom:1px solid rgba(255,255,255,.07)}}
.t-head span:nth-child(1),.t-head span:nth-child(2){{text-align:left}}
.d-row{{min-height:58px;border-bottom:1px solid rgba(255,255,255,.055);font-size:13.5px;color:#D4D4D8}}
.d-rk{{text-align:left;color:#6E6E77;font-size:12px}}
.d-nm{{min-width:0;text-align:left}}
.d-nm>div{{display:flex;align-items:baseline;gap:10px;min-width:0}}
.d-nm strong{{font-size:15px;font-weight:700;color:#F4F4F5;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.mvp-mark{{font-size:11px;color:#A1A1AA;font-weight:500;white-space:nowrap}}
.d-nm>span{{display:block;margin-top:3px;font-size:11.5px;color:#6E6E77}}
.d-rt{{font-size:15px;font-weight:700;color:#F4F4F5}}
.d-elo{{font-size:14.5px;font-weight:700;color:#A1A1AA}}
.pos{{color:#2EB897!important}}.neg{{color:#E0525E!important}}
.fail-note{{margin-top:14px;font-size:11.5px;color:#8E8E96}}
footer{{display:flex;justify-content:space-between;margin-top:26px;padding-top:14px;border-top:1px solid rgba(255,255,255,.07);color:#52525B;font-size:11px;letter-spacing:.04em}}
"""
    return (
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><link rel="icon" href="data:,"><style>{css}</style></head><body>'
        f'<main id="daily-summary-card" data-testid="daily-summary-card">'
        f'<header class="head"><div><div class="kicker">完美世界  ·  每日战报</div>'
        f'<h1>CS2 每日群报</h1>'
        f'<div class="sub">{_esc(date_iso)}  ·  按平均 Rating 排序（同场群友对局已去重）</div></div>'
        f'<div class="kpis">'
        f'<div class="kpi"><strong>{len(summary.members)}/{summary.total_bound_members}</strong><span>出战 / 绑定</span></div>'
        f'<div class="kpi"><strong>{summary.unique_matches}</strong><span>独立对局</span></div>'
        f'<div class="kpi"><strong>{grp_wr}</strong><span>总胜率 · KD {grp_kd}</span></div>'
        f'<div class="kpi"><strong class="{elo_cls}">{elo_txt}</strong><span>ELO 净变</span></div></div></header>'
        f'{honors_html}{ed_html}'
        f'<section class="ledger"><div class="t-head"><span>#</span><span>出战群友 / 常玩地图</span><span>K / A / D</span><span>K / D</span><span>平均 Rating</span><span>平均 ADR</span><span>ELO 变化</span></div>'
        f'{rows_html}</section>{note}'
        f'<footer><span>完美世界竞技平台 · 每日战报数据核对</span><span>{_esc(date_iso)}</span></footer></main></body></html>'
    )
