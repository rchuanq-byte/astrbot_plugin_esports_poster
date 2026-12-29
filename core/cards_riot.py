"""Swiss Minimalist Editorial (r51) HTML/CSS templates for VALORANT and League of Legends."""

from __future__ import annotations

from collections import Counter
import html
from pathlib import Path
import re
from typing import Any

from .avatars import (
    resolve_riot_hero,
    resolve_riot_hero_avatar,
    resolve_valorant_agent_role,
)
from .cards_cs2 import HUD_FONT_STACK, OUTCOME_PALETTES, DataUriRegistry
from .models import (
    LolStatsSnapshot,
    MvalShopSnapshot,
    RiotCnMatchSnapshot,
    RiotCnPlayerRow,
    ValorantSnapshot,
)

_VAL_ROLE_CLASS: dict[str, str] = {
    "决斗": "role-duelist",
    "控场": "role-controller",
    "先锋": "role-initiator",
    "哨卫": "role-sentinel",
}
_SPEAKER_RE = re.compile(r"^([^：:\n]{2,42}[）)])\s*([：:])\s*(.+)$")


def _esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _fnum(val: Any) -> float:
    txt = str(val or "").strip().lower().replace(",", "")
    m = re.search(r"-?[0-9]+(?:\.[0-9]+)?", txt)
    if not m:
        return 0.0
    num = float(m.group(0))
    return num * 1000.0 if "k" in txt else num


def _display_hero_name(game: str, raw_hero: str) -> str:
    txt = str(raw_hero or "").strip()
    if txt.isdigit() or txt.startswith(("英雄#", "特工#")) or re.fullmatch(
        r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", txt
    ):
        rec = resolve_riot_hero("lol" if game == "lol" else "valorant", txt)
        if rec is not None:
            return rec.cn_name
    return txt or ("未知英雄" if game == "lol" else "未知特工")


def _outcome_theme(match: RiotCnMatchSnapshot) -> dict[str, str]:
    if getattr(match, "is_remake", False):
        pal = OUTCOME_PALETTES["draw"]
        return {"kind": "draw", "slab": pal["slab"], "accent": pal["accent"], "stamp": "重开", "label": "提前重开"}
    members = match.group_members
    if members:
        wins = [m.won for m in members if m.won is not None]
        if wins and all(wins):
            pal = OUTCOME_PALETTES["win"]
            return {"kind": "win", "slab": pal["slab"], "accent": pal["accent"], "stamp": "胜", "label": "胜利"}
        if wins and not any(wins):
            pal = OUTCOME_PALETTES["loss"]
            return {"kind": "loss", "slab": pal["slab"], "accent": pal["accent"], "stamp": "败", "label": "失利"}
        if wins:
            pal = OUTCOME_PALETTES["draw"]
            return {"kind": "draw", "slab": pal["slab"], "accent": pal["accent"], "stamp": "内战", "label": "群友内战"}
    if match.winning_team == 0:
        pal = OUTCOME_PALETTES["draw"]
        return {"kind": "draw", "slab": pal["slab"], "accent": pal["accent"], "stamp": "平", "label": "平局"}
    return {"kind": "neutral", "slab": "#27272A", "accent": "#A1A1AA", "stamp": "完赛", "label": "赛后战报"}


def _split_fk_hs(sec: str) -> tuple[str, str]:
    if "(" in sec and ")" in sec:
        fk, rest = sec.split("(", 1)
        return fk.strip() or "0", rest.split(")", 1)[0].strip() or "--"
    return sec.strip() or "0", "--"


def _avatar_meta(game: str, hero: str) -> tuple[str, str, str]:
    if game == "lol":
        return "lol-av", "#A1A1AA", ""
    role_cn, _ = resolve_valorant_agent_role(hero)
    r_cls = _VAL_ROLE_CLASS.get(role_cn, "role-sentinel")
    return f"val-av {r_cls}", "#A1A1AA", role_cn


def _render_riot_spotlight(
    match: RiotCnMatchSnapshot,
    tdmg: dict[int, float],
    tkills: dict[int, int],
    reg: DataUriRegistry,
    cache_dir: Path | None = None,
) -> str:
    tracked = set(match.tracked_ids)
    members = [p for p in match.players if p.is_group_member or (p.player_id and p.player_id in tracked)]
    if not members:
        return ""
    lead = max(members, key=lambda r: (_fnum(r.primary_metric_value), r.kills))
    nm = lead.member_label or lead.name
    disp_hero = _display_hero_name(match.game, lead.hero)
    av_kind_cls, acc_hex, role_cn = _avatar_meta(match.game, lead.hero)
    av_uri = resolve_riot_hero_avatar(
        match.game,
        lead.hero,
        icon_url=lead.hero_icon_url,
        accent_hex=acc_hex,
        cache_dir=cache_dir,
    )
    av_cls = reg.register(av_uri)

    sub_parts = [_esc(disp_hero)]
    if match.game != "lol" and role_cn and role_cn != "特工":
        sub_parts.append(_esc(role_cn))
    if lead.badges:
        sub_parts.extend(_esc(b) for b in lead.badges)

    if match.game == "lol":
        tk = max(1, tkills.get(lead.team, 0) or sum(x.kills for x in match.players if x.team == lead.team))
        kp = min(100.0, (lead.kills + lead.assists) / tk * 100.0) if tk > 0 else 0.0
        pdmg = _fnum(lead.secondary_metric_value)
        tot_d = max(1.0, tdmg.get(lead.team, 0.0))
        dp = min(100.0, pdmg / tot_d * 100.0) if tdmg.get(lead.team, 0.0) > 0 else 0.0
        kpis = (
            (f"{lead.kills}/{lead.deaths}/{lead.assists}", "K / D / A"),
            (f"{kp:.0f}%", "参团率"),
            (f"{dp:.1f}%", "伤害占比"),
            (lead.primary_metric_value, "对局评分"),
        )
    else:
        fk_t, hs_t = _split_fk_hs(lead.secondary_metric_value)
        kd_v = lead.kills / max(1, lead.deaths)
        hs_disp = hs_t if hs_t != "--" else f"{kd_v:.2f}"
        hs_lbl = "爆头率" if hs_t != "--" else "K / D"
        kpis = (
            (lead.primary_metric_value, "ACS 评分"),
            (f"{lead.kills}/{lead.deaths}/{lead.assists}", "K / D / A"),
            (fk_t, "首杀"),
            (hs_disp, hs_lbl),
        )
    kpi_html = "".join(f'<div class="fkpi"><strong>{_esc(vl)}</strong><span>{_esc(lb)}</span></div>' for vl, lb in kpis)
    return (
        '<section class="focus-strip">'
        f'<div class="focus-left"><div class="spot-av {av_kind_cls}"><i class="av-pic {av_cls}"></i></div>'
        '<div class="focus-meta"><div class="focus-label">本局焦点</div>'
        f'<div class="focus-name"><strong>{_esc(nm)}</strong><span>{" · ".join(sub_parts)}</span></div></div></div>'
        f'<div class="focus-kpis">{kpi_html}</div></section>'
    )


def _render_player_row(
    match: RiotCnMatchSnapshot,
    player: RiotCnPlayerRow,
    tdmg: dict[int, float],
    tkills: dict[int, int],
    reg: DataUriRegistry,
    cache_dir: Path | None = None,
) -> str:
    is_lol = match.game == "lol"
    is_mem = player.is_group_member or (bool(player.player_id) and player.player_id in match.tracked_ids)
    row_cls = "row group-member" if is_mem else "row"
    disp_hero = _display_hero_name(match.game, player.hero)
    av_kind_cls, acc_hex, rcn = _avatar_meta(match.game, player.hero)
    av_uri = resolve_riot_hero_avatar(
        match.game,
        player.hero,
        icon_url=player.hero_icon_url,
        accent_hex=acc_hex,
        cache_dir=cache_dir,
    )
    av_cls = reg.register(av_uri)

    hero_meta = _esc(disp_hero)
    if not is_lol and rcn and rcn != "特工":
        hero_meta = f"{hero_meta}·{_esc(rcn)}"

    sub_tokens: list[str] = []
    if is_mem:
        lbl = player.member_label.strip() if player.member_label else ""
        base_nm = player.name.split("#", 1)[0].strip()
        tag = f"群友·{lbl}" if (lbl and lbl != player.name and lbl != base_nm) else "群友"
        sub_tokens.append(f'<em class="mem-mark">{_esc(tag)}</em>')
    sub_tokens.append(f'<span class="hero-meta">{hero_meta}</span>')
    if player.badges:
        sub_tokens.extend(f'<span class="b-mark">{_esc(b)}</span>' for b in player.badges)
    sub_html = f'<div class="p-sub">{" · ".join(sub_tokens)}</div>'

    kda_text = f"{player.kills}/{player.deaths}/{player.assists}"
    if is_lol:
        tk = max(1, tkills.get(player.team, 0))
        kp_v = min(100.0, (player.kills + player.assists) / tk * 100.0) if tkills.get(player.team, 0) > 0 else 0.0
        kda_sub = f'<small class="sub-m">参团 {kp_v:.0f}%</small>'
        pdmg = _fnum(player.secondary_metric_value)
        tot_d = tdmg.get(player.team, 0.0)
        dp = min(100.0, pdmg / tot_d * 100.0) if tot_d > 0 else 0.0
        m2_cell = f'<div class="col-m2">{_esc(player.secondary_metric_value)}<small class="sub-m">{dp:.0f}%</small></div>'
        m3_cls = "col-m3"
    else:
        kd_v = player.kills / max(1, player.deaths)
        kda_sub = f'<small class="sub-m">K/D {kd_v:.2f}</small>'
        m2_cell = f'<div class="col-m2">{_esc(player.secondary_metric_value)}</div>'
        m3_cls = (
            "col-m3 rr-pos"
            if "+" in player.tertiary_value
            else ("col-m3 rr-neg" if "-" in player.tertiary_value and "RR" in player.tertiary_value else "col-m3")
        )
    return (
        f'<div class="{row_cls}">'
        f'<div class="col-player"><span class="hero-av {av_kind_cls}"><i class="av-pic {av_cls}"></i></span>'
        f'<div class="p-info"><div class="player-name">{_esc(player.name)}</div>{sub_html}</div></div>'
        f'<div class="col-kda">{_esc(kda_text)}{kda_sub}</div>'
        f'<div class="col-m1">{_esc(player.primary_metric_value)}</div>'
        f'{m2_cell}<div class="{m3_cls}">{_esc(player.tertiary_value)}</div></div>'
    )


def _render_team_block(
    match: RiotCnMatchSnapshot,
    team_num: int,
    side: str,
    team_name: str,
    team_score: str,
    tdmg: dict[int, float],
    tkills: dict[int, int],
    reg: DataUriRegistry,
    cache_dir: Path | None = None,
) -> str:
    is_lol = match.game == "lol"
    players = [p for p in match.players if p.team == team_num]
    sample = players[0] if players else None
    is_win = match.winning_team == team_num
    if is_win:
        st = '<span class="team-st win">胜利</span>'
    elif match.winning_team in {1, 2}:
        st = '<span class="team-st loss">落败</span>'
    elif getattr(match, "is_remake", False):
        st = '<span class="team-st draw">提前重开</span>'
    elif match.winning_team == 0:
        st = '<span class="team-st draw">平局</span>'
    else:
        st = ""

    dmg_note = ""
    if is_lol:
        d_val = tdmg.get(team_num, 0.0)
        d_txt = f"{d_val / 1000:.1f}k" if d_val >= 1000 else f"{d_val:.0f}"
        dmg_note = f'<span class="team-dmg">总伤害 {d_txt}</span>'

    if players:
        rows_html = "".join(_render_player_row(match, p, tdmg, tkills, reg, cache_dir) for p in players)
    else:
        rows_html = '<div class="empty-team">暂无该队玩家数据</div>'

    unit = "击杀" if is_lol else "回合"
    p1_lbl = sample.primary_metric_label if sample else ("评分" if is_lol else "ACS")
    m2_lbl = "伤害" if is_lol else (sample.secondary_metric_label if sample else "首杀")
    m3_lbl = sample.tertiary_label if sample else ("补刀/经济" if is_lol else "段位/RR")
    cls_parts = ["team-block", "team-col", f"team-{side}", f"team-{team_num}"]
    if is_win:
        cls_parts.append("team-win")
    t_cls = " ".join(cls_parts)
    return (
        f'<section class="{t_cls}" data-team="{team_num}">'
        f'<header class="team-head"><div class="team-title"><strong>{_esc(team_name)}</strong>{st}{dmg_note}</div>'
        f'<div class="team-score"><b>{_esc(team_score)}</b> <small>{unit}</small></div></header>'
        f'<div class="table-head"><div>{"玩家 / 英雄" if is_lol else "玩家 / 特工"}</div>'
        f'<div>K/D/A</div><div>{_esc(p1_lbl)}</div><div>{_esc(m2_lbl)}</div><div>{_esc(m3_lbl)}</div></div>'
        f'<div class="rows">{rows_html}</div></section>'
    )


def _render_commentary_block(commentary: str | None) -> str:
    if not commentary or not commentary.strip():
        return ""
    lines = [ln.strip() for ln in commentary.strip().splitlines() if ln.strip()]
    while lines and ("赛后 AI 锐评" in lines[0] or "赛后锐评" in lines[0]):
        lines.pop(0)
    lines = [ln for ln in lines if not ln.startswith("赛果核对：")]
    if not lines:
        return ""
    items: list[str] = []
    for ln in lines:
        if ln.startswith("不想被点评"):
            items.append(f'<p class="c-note">{_esc(ln)}</p>')
            continue
        m = _SPEAKER_RE.match(ln)
        if m:
            items.append(f'<p><strong class="c-lead">{_esc(m.group(1) + m.group(2))}</strong> {_esc(m.group(3))}</p>')
        else:
            items.append(f"<p>{_esc(ln)}</p>")
    return f'<section class="epigraph"><div class="epigraph-body">{"".join(items)}</div></section>'


def render_riot_cn_match_html(
    match: RiotCnMatchSnapshot,
    *,
    commentary: str | None = None,
    cache_dir: Path | None = None,
) -> str:
    is_lol = match.game == "lol"
    game_cn = "英雄联盟" if is_lol else "无畏契约"
    thm = _outcome_theme(match)
    kicker_parts = [game_cn, match.mode]
    if match.area_name and match.area_name != "国服":
        kicker_parts.append(match.area_name)
    kicker = "  ·  ".join(p for p in kicker_parts if p)

    meta_parts = [match.ended_at_text]
    if match.duration_text and match.duration_text != "--":
        meta_parts.append(f"时长 {match.duration_text}")
    if match.extra_note:
        meta_parts.append(match.extra_note)
    if getattr(match, "is_remake", False) and "提前重开" not in meta_parts:
        meta_parts.append("提前重开")
    meta_text = "  ·  ".join(p for p in meta_parts if p)

    tdmg = {1: 0.0, 2: 0.0}
    tkills = {1: max(0, int(_fnum(match.team1_score))), 2: max(0, int(_fnum(match.team2_score)))}
    for pl in match.players:
        if is_lol:
            tdmg[pl.team] = tdmg.get(pl.team, 0.0) + _fnum(pl.secondary_metric_value)
    for t_no in (1, 2):
        if tkills[t_no] <= 0:
            tkills[t_no] = sum(x.kills for x in match.players if x.team == t_no)

    tracked = set(match.tracked_ids)
    mem_teams = {
        pl.team
        for pl in match.players
        if (pl.is_group_member or (pl.player_id and pl.player_id in tracked)) and pl.team in {1, 2}
    }
    flip = mem_teams == {2}
    reg = DataUriRegistry()
    spot_html = _render_riot_spotlight(match, tdmg, tkills, reg, cache_dir)
    if flip:
        left_t = _render_team_block(match, 2, "left", match.team2_name, match.team2_score, tdmg, tkills, reg, cache_dir)
        right_t = _render_team_block(match, 1, "right", match.team1_name, match.team1_score, tdmg, tkills, reg, cache_dir)
    else:
        left_t = _render_team_block(match, 1, "left", match.team1_name, match.team1_score, tdmg, tkills, reg, cache_dir)
        right_t = _render_team_block(match, 2, "right", match.team2_name, match.team2_score, tdmg, tkills, reg, cache_dir)
    comm_html = _render_commentary_block(commentary)

    return _assemble_riot_match_doc(
        thm, game_cn, kicker, meta_text, match, flip, spot_html, left_t, right_t, comm_html, reg.css()
    )


def _assemble_riot_match_doc(
    thm: dict[str, str],
    game_cn: str,
    kicker: str,
    meta_text: str,
    match: RiotCnMatchSnapshot,
    flip: bool,
    spot_html: str,
    left_t: str,
    right_t: str,
    comm_html: str,
    dimg_css: str,
) -> str:
    two_cls = " two" if len(thm["stamp"]) > 1 else ""
    left_no, left_sc = (2, match.team2_score) if flip else (1, match.team1_score)
    right_no, right_sc = (1, match.team1_score) if flip else (2, match.team2_score)
    sc1_cls = ' class="dim"' if (match.winning_team in {1, 2} and match.winning_team != left_no) else ""
    sc2_cls = ' class="dim"' if (match.winning_team in {1, 2} and match.winning_team != right_no) else ""
    css = f"""
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:1200px;background:#0D0D0F}}
body{{color:#F4F4F5;font-family:{HUD_FONT_STACK};font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}}
.av-pic{{display:block;width:100%;height:100%;background-repeat:no-repeat;background-size:cover;background-position:center}}
#riot-cn-match-card{{width:1200px;background:#0D0D0F;position:relative;overflow:hidden;--slab:{thm['slab']};--accent:{thm['accent']}}}
.slab{{background:var(--slab);padding:42px 48px 38px;display:flex;justify-content:space-between;align-items:flex-end;gap:36px;border-bottom:1px solid rgba(255,255,255,.14)}}
.slab-left{{min-width:0;flex:1}}
.slab-kicker{{font-size:13px;font-weight:500;letter-spacing:.14em;color:rgba(255,255,255,.78);margin-bottom:10px}}
.slab h1{{font-size:44px;line-height:1.12;font-weight:700;color:#FAFAFA;letter-spacing:-.02em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.slab-meta{{margin-top:12px;font-size:13.5px;color:rgba(255,255,255,.76);letter-spacing:.02em}}
.slab-right{{display:flex;align-items:center;gap:26px;flex:0 0 auto}}
.slab-stamp{{font-size:76px;line-height:1;font-weight:700;color:#FFFFFF;letter-spacing:-.02em}}
.slab-stamp.two{{font-size:48px;letter-spacing:.05em}}
.slab-div{{width:1px;height:64px;background:rgba(255,255,255,.28)}}
.slab-score{{display:flex;align-items:baseline;gap:12px;white-space:nowrap}}
.slab-score strong{{font-size:80px;line-height:.96;font-weight:700;letter-spacing:-.04em;color:#FFFFFF}}
.slab-score strong.dim{{color:rgba(255,255,255,.72)}}
.slab-score span{{font-size:50px;font-weight:400;color:rgba(255,255,255,.45);transform:translateY(-6px)}}
.canvas{{padding:34px 48px 40px}}
.focus-strip{{display:flex;justify-content:space-between;align-items:center;gap:32px;padding:0 0 24px;margin-bottom:28px;border-bottom:1px solid rgba(255,255,255,.09)}}
.focus-left{{display:flex;align-items:center;gap:18px;min-width:0;flex:1}}
.spot-av{{width:48px;height:48px;flex:0 0 48px;border-radius:6px;overflow:hidden;background:#18181B}}
.focus-meta{{min-width:0;flex:1}}
.focus-label{{font-size:11px;font-weight:500;letter-spacing:.16em;color:#6E6E77;margin-bottom:6px}}
.focus-name{{display:flex;align-items:baseline;flex-wrap:wrap;gap:12px}}
.focus-name strong{{font-size:24px;font-weight:700;color:#F4F4F5;max-width:380px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.focus-name span{{font-size:13px;color:#A1A1AA;letter-spacing:.02em}}
.focus-kpis{{display:flex;gap:38px;text-align:right;flex:0 0 auto}}
.fkpi strong{{display:block;font-size:30px;line-height:1.05;font-weight:700;color:#F4F4F5;letter-spacing:-.02em}}
.fkpi span{{display:block;margin-top:6px;font-size:11px;font-weight:500;color:#6E6E77;letter-spacing:.06em}}
"""
    return _assemble_riot_match_doc_tail(
        css, thm, game_cn, kicker, meta_text, match, left_sc, right_sc, two_cls, sc1_cls, sc2_cls, spot_html, left_t, right_t, comm_html, dimg_css
    )


def _assemble_riot_match_doc_tail(
    base_css: str,
    thm: dict[str, str],
    game_cn: str,
    kicker: str,
    meta_text: str,
    match: RiotCnMatchSnapshot,
    left_sc: str,
    right_sc: str,
    two_cls: str,
    sc1_cls: str,
    sc2_cls: str,
    spot_html: str,
    left_t: str,
    right_t: str,
    comm_html: str,
    dimg_css: str,
) -> str:
    tail_css = f"""
.teams-grid{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);column-gap:44px;align-items:start}}
.team-block{{min-width:0}}
.team-head{{height:40px;display:flex;justify-content:space-between;align-items:baseline;gap:12px;padding-bottom:11px;border-bottom:1px solid rgba(255,255,255,.12);white-space:nowrap}}
.team-title{{display:flex;align-items:baseline;gap:10px;min-width:0;flex:1}}
.team-title strong{{font-size:17.5px;font-weight:700;color:#D4D4D8;max-width:230px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.team-win .team-title strong{{color:#F4F4F5}}
.team-st{{font-size:11.5px;font-weight:700;letter-spacing:.08em;flex:0 0 auto}}
.team-st.win{{color:#2EB897}}.team-st.loss{{color:#71717A}}.team-st.draw{{color:#A1A1AA}}
.team-dmg{{font-size:11.5px;color:#6E6E77;margin-left:2px;flex:0 0 auto}}
.team-score{{color:#71717A;flex:0 0 auto}}.team-score b{{font-size:26px;font-weight:700;line-height:1}}
.team-win .team-score b{{color:#F4F4F5}}
.team-score small{{font-size:11px;color:#6E6E77;margin-left:3px}}
.table-head,.row{{display:grid;grid-template-columns:minmax(0,1fr) 58px 36px 52px 90px;align-items:center;column-gap:6px}}
.game-lol .table-head,.game-lol .row{{grid-template-columns:minmax(0,1fr) 58px 36px 46px 92px}}
.table-head{{height:34px;padding:0 8px;font-size:10.5px;font-weight:500;color:#6E6E77;text-align:right;border-bottom:1px solid rgba(255,255,255,.06);white-space:nowrap}}
.table-head div:first-child{{text-align:left}}
.row{{height:60px;padding:0 8px;font-size:12.5px;color:#8E8E96;text-align:right;border-bottom:1px solid rgba(255,255,255,.055)}}
.row.group-member{{background:rgba(255,255,255,.032);box-shadow:inset 3px 0 0 var(--accent);color:#F4F4F5}}
.col-player{{display:flex;align-items:center;gap:10px;min-width:0;text-align:left}}
.hero-av{{width:34px;height:34px;flex:0 0 34px;border-radius:6px;overflow:hidden;background:#18181B}}
.p-info{{min-width:0;flex:1}}
.player-name{{font-size:13px;line-height:17px;font-weight:500;color:#B4B4BC;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.row.group-member .player-name{{font-size:13.5px;font-weight:700;color:#F4F4F5}}
.p-sub{{margin-top:2px;font-size:11px;line-height:15px;color:#6E6E77;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.row.group-member .p-sub{{color:#A1A1AA}}
.hero-meta{{color:inherit}}.b-mark{{color:#D4D4D8;font-weight:500}}
.mem-mark{{font-style:normal;color:var(--accent);font-weight:700}}
.col-kda,.col-m1,.col-m2,.col-m3{{white-space:nowrap}}
.col-kda{{font-size:13px;line-height:17px;font-weight:500}}.row.group-member .col-kda{{font-weight:700}}
.sub-m{{display:block;font-size:10.5px;line-height:14px;color:#6E6E77;margin-top:2px;font-weight:400}}
.col-m1{{font-size:13px;font-weight:700;color:#D4D4D8}}.row.group-member .col-m1{{color:#F4F4F5}}
.col-m2{{font-size:12.5px;line-height:17px}}.col-m3{{font-size:12px}}
.rr-pos{{color:#2EB897;font-weight:700}}.rr-neg{{color:#E0525E;font-weight:700}}
.empty-team{{height:300px;display:flex;align-items:center;justify-content:center;color:#6E6E77;font-size:12.5px;border-bottom:1px solid rgba(255,255,255,.055)}}
.epigraph{{margin-top:30px;padding:2px 0 2px 20px;border-left:2px solid rgba(255,255,255,.22)}}
.epigraph-body p{{font-size:13.5px;line-height:1.72;color:#D4D4D8;margin-bottom:4px}}
.epigraph-body p:last-child{{margin-bottom:0}}.epigraph-body .c-lead{{color:#F4F4F5;font-weight:700}}
.epigraph-body p.c-note{{font-size:11px;color:#52525B;margin-top:4px}}
footer{{display:flex;justify-content:space-between;margin-top:28px;padding-top:14px;border-top:1px solid rgba(255,255,255,.07);font-size:11px;color:#52525B;letter-spacing:.04em}}
{dimg_css}
"""
    return (
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8" /><style>{base_css}{tail_css}</style></head><body>'
        f'<main id="riot-cn-match-card" class="outcome-{thm["kind"]} game-{_esc(match.game)}" data-testid="riot-cn-match-card">'
        f'<header class="slab"><div class="slab-left"><div class="slab-kicker">{_esc(kicker)}</div>'
        f'<h1>{_esc(match.map_name)}</h1><div class="slab-meta">{_esc(meta_text)}</div></div>'
        f'<div class="slab-right"><div class="slab-stamp{two_cls}">{_esc(thm["stamp"])}</div><div class="slab-div"></div>'
        f'<div class="slab-score"><strong{sc1_cls}>{_esc(left_sc)}</strong><span>:</span><strong{sc2_cls}>{_esc(right_sc)}</strong></div></div></header>'
        f'<div class="canvas">{spot_html}<div class="teams-grid">{left_t}{right_t}</div>{comm_html}'
        f'<footer><span>{_esc(game_cn)}国服战报</span><span>对局 {_esc(match.match_id[:36])}</span></footer></div></main></body></html>'
    )


def render_lol_stats_html(
    snapshot: LolStatsSnapshot,
    *,
    cache_dir: Path | None = None,
) -> str:
    reg = DataUriRegistry()
    rows_html: list[str] = []
    recent = snapshot.matches[:10]
    for m in recent:
        is_remake = getattr(m, "is_remake", False)
        cls = "draw" if is_remake else ("win" if m.won else "loss")
        res_stamp = "重开" if is_remake else ("胜" if m.won else "败")
        marks = [x for x in (m.badge, m.rank_text) if x]
        marks_html = f'<span class="m-marks">{" · ".join(_esc(x) for x in marks)}</span>' if marks else ""
        score_text = f"{m.game_score:.1f}" if m.game_score > 0 else "--"
        dur_mins = max(1, m.duration_seconds // 60)
        disp_champ = _display_hero_name("lol", m.champion)
        av_uri = resolve_riot_hero_avatar(
            "lol",
            m.champion,
            icon_url=m.hero_icon_url,
            accent_hex="#A1A1AA",
            cache_dir=cache_dir,
        )
        av_cls = reg.register(av_uri)
        two_cls = " two" if len(res_stamp) > 1 else ""
        rows_html.append(
            f'<div class="m-row {cls}"><div class="m-lead"><span class="m-stamp {cls}{two_cls}">{res_stamp}</span></div>'
            f'<div class="m-hero"><span class="m-av"><i class="av-pic {av_cls}"></i></span>'
            f'<div class="m-hmeta"><div class="m-hline"><strong>{_esc(disp_champ)}</strong>{marks_html}</div>'
            f'<div class="m-sub">{_esc(m.mode)}  ·  {dur_mins} 分钟  ·  {_esc(m.ended_at_text)}</div></div></div>'
            f'<div class="m-kda">{m.kills} / {m.deaths} / {m.assists}</div>'
            f'<div class="m-score"><b>{score_text}</b><span>对局评分</span></div></div>'
        )
    if not rows_html:
        rows_html.append('<div class="empty">暂无近期可查对局记录</div>')

    sig_html = ""
    if recent:
        top_champ = Counter(m.champion for m in recent).most_common(1)[0][0]
        top_cls = reg.register(resolve_riot_hero_avatar("lol", top_champ, accent_hex="#A1A1AA", cache_dir=cache_dir))
        sig_html = f'<div class="top-av"><i class="av-pic {top_cls}"></i></div>'

    lvl = f"Lv.{snapshot.level}" if snapshot.level > 0 else ""
    return _assemble_lol_stats_doc(snapshot, lvl, sig_html, "".join(rows_html), reg.css())


def _assemble_lol_stats_doc(
    snapshot: LolStatsSnapshot,
    lvl: str,
    sig_html: str,
    rows_body: str,
    dimg_css: str,
) -> str:
    css = f"""
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:1080px;background:#0D0D0F;color:#F4F4F5;font-family:{HUD_FONT_STACK};font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}}
.av-pic{{display:block;width:100%;height:100%;background-repeat:no-repeat;background-size:cover;background-position:center}}
#lol-stats-card{{width:1080px;padding:48px 56px 42px;background:#0D0D0F}}
.top{{display:flex;justify-content:space-between;align-items:flex-end;gap:28px;padding-bottom:28px;border-bottom:1px solid rgba(255,255,255,.12)}}
.top-id{{display:flex;align-items:center;gap:20px;min-width:0}}
.top-av{{width:56px;height:56px;flex:0 0 56px;border-radius:6px;overflow:hidden;background:#18181B}}
.kicker{{color:#6E6E77;font-size:12.5px;font-weight:500;letter-spacing:.16em;margin-bottom:6px}}
.name{{font-size:38px;font-weight:700;color:#FAFAFA;line-height:1.1;letter-spacing:-.02em}}
.meta{{color:#8E8E96;font-size:14px;margin-top:7px}}
.kpis{{display:flex;gap:38px;text-align:right;flex:0 0 auto}}
.kpi-val{{font-size:32px;line-height:1.05;font-weight:700;color:#F4F4F5;letter-spacing:-.02em}}
.kpi-lbl{{font-size:11px;font-weight:500;color:#6E6E77;margin-top:6px;letter-spacing:.06em}}
.l-head,.m-row{{display:grid;grid-template-columns:68px 2.8fr 1.15fr .85fr;align-items:center;gap:16px}}
.l-head{{min-height:40px;padding:0 12px 0 18px;font-size:11px;font-weight:500;color:#6E6E77;border-bottom:1px solid rgba(255,255,255,.07)}}
.l-head span:nth-child(3),.l-head span:nth-child(4){{text-align:right}}
.m-row{{min-height:66px;padding:10px 12px 10px 18px;border-bottom:1px solid rgba(255,255,255,.055);--bar:#52525B;box-shadow:inset 3px 0 0 var(--bar)}}
.m-row.win{{--bar:#0D6B56}}.m-row.loss{{--bar:#9E1F28}}.m-row.draw{{--bar:#52525B}}
.m-stamp{{display:inline-flex;align-items:center;justify-content:center;min-width:34px;height:30px;padding:0 8px;font-weight:700;font-size:15px;color:#FAFAFA;background:#3A3A40}}
.m-stamp.win{{background:#0D6B56}}.m-stamp.loss{{background:#9E1F28}}.m-stamp.two{{font-size:12.5px;letter-spacing:.04em}}
.m-hero{{display:flex;align-items:center;gap:14px;min-width:0}}
.m-av{{width:36px;height:36px;flex:0 0 36px;border-radius:6px;overflow:hidden;background:#18181B}}
.m-hmeta{{min-width:0;flex:1}}.m-hline{{display:flex;align-items:baseline;flex-wrap:wrap;gap:10px}}
.m-hero strong{{font-size:16px;font-weight:700;color:#F4F4F5}}
.m-marks{{font-size:12px;color:#A1A1AA;font-weight:500}}
.m-sub{{font-size:12px;color:#6E6E77;margin-top:3px}}
.m-kda{{text-align:right;font-size:15.5px;font-weight:500;color:#E4E4E7}}
.m-score{{text-align:right;color:#F4F4F5;font-size:18px;font-weight:700}}.m-score b{{display:block}}
.m-score span{{display:block;margin-top:2px;font-size:10.5px;font-weight:400;color:#6E6E77}}
.empty{{padding:36px 0;text-align:center;color:#6E6E77;font-size:13.5px}}
footer{{margin-top:24px;padding-top:14px;border-top:1px solid rgba(255,255,255,.07);display:flex;justify-content:space-between;font-size:11px;color:#52525B;letter-spacing:.04em}}
{dimg_css}
"""
    return (
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8" /><style>{css}</style></head><body>'
        f'<main id="lol-stats-card" data-testid="lol-stats-card"><header class="top"><div class="top-id">{sig_html}<div>'
        f'<div class="kicker">英雄联盟  ·  召唤师战绩</div>'
        f'<div class="name">{_esc(snapshot.summoner_name)}</div>'
        f'<div class="meta">{_esc(snapshot.area_name)}  {_esc(lvl)}  ·  {_esc(snapshot.record_text)}</div></div></div>'
        f'<div class="kpis"><div><div class="kpi-val">{_esc(snapshot.win_rate_text)}</div><div class="kpi-lbl">近期胜率</div></div>'
        f'<div><div class="kpi-val">{_esc(snapshot.avg_kda_text)}</div><div class="kpi-lbl">场均 K / D / A</div></div></div></header>'
        f'<section><div class="l-head"><span>胜负</span><span>英雄 / 对局详情</span><span>K / D / A</span><span>评分</span></div>{rows_body}</section>'
        f'<footer><span>英雄联盟国服战绩</span><span>更新于 {_esc(snapshot.fetched_at)}</span></footer></main></body></html>'
    )


def render_valorant_html(
    snapshot: ValorantSnapshot,
    *,
    cache_dir: Path | None = None,
) -> str:
    cache_label = {"live": "实时查询", "fresh": "近期缓存", "stale": "历史缓存"}.get(
        snapshot.cache_status, "实时查询"
    )
    cache_class = "live" if snapshot.cache_status == "live" else ("stale" if snapshot.cache_status == "stale" else "cached")
    reg = DataUriRegistry()
    match_rows: list[str] = []
    for match in snapshot.matches[:10]:
        res_raw = str(match.result or "").strip()
        if res_raw in {"胜", "胜利"}:
            result_class, stamp_txt = "win", "胜"
        elif res_raw in {"负", "败", "失败", "失利"}:
            result_class, stamp_txt = "loss", "败"
        elif res_raw in {"重开", "提前重开"}:
            result_class, stamp_txt = "draw", "重开"
        else:
            result_class, stamp_txt = "draw", "平" if "平" in res_raw or not res_raw else _esc(res_raw[:2])
        two_cls = " two" if len(stamp_txt) > 1 else ""
        highlight = f'<span class="highlight">{_esc(match.highlight)}</span>' if match.highlight else ""
        role_cn, _ = resolve_valorant_agent_role(match.agent)
        role_cls = _VAL_ROLE_CLASS.get(role_cn, "role-sentinel")
        disp_agent = _display_hero_name("valorant", match.agent)
        av_cls = reg.register(
            resolve_riot_hero_avatar(
                "valorant",
                match.agent,
                icon_url=match.hero_icon_url,
                accent_hex="#A1A1AA",
                cache_dir=cache_dir,
            )
        )
        rr_txt = str(match.rr_change or "")
        rr_cls = "rr-pos" if "+" in rr_txt else ("rr-neg" if "-" in rr_txt and "RR" in rr_txt.upper() else "")
        time_meta = "  ·  ".join(x for x in (match.ended_at, match.duration) if x)
        match_rows.append(
            f'<article class="match-row {result_class}">'
            f'<div class="v-lead"><span class="v-stamp {result_class}{two_cls}">{stamp_txt}</span></div>'
            f'<div class="v-score">{_esc(match.score)}</div>'
            f'<div class="agent"><span class="agent-av {role_cls}" aria-hidden="true"><i class="av-pic {av_cls}"></i></span>'
            f'<div><strong>{_esc(disp_agent)}</strong>{highlight}</div></div>'
            f'<div class="v-map"><strong>{_esc(match.map_name)}</strong><small>{_esc(time_meta)}</small></div>'
            f'<div class="v-combat"><strong>{_esc(match.kda)}</strong><small>ACS {_esc(match.acs)}</small></div>'
            f'<div class="v-rank"><strong>{_esc(match.rank)}</strong><small class="{rr_cls}">{_esc(rr_txt)}</small></div>'
            "</article>"
        )
    tot_rr = str(snapshot.rr_change or "")
    tot_rr_cls = "rr-pos" if "+" in tot_rr else ("rr-neg" if "-" in tot_rr and "RR" in tot_rr.upper() else "")
    matches_html = "".join(match_rows) or '<div class="empty-state"><strong>暂无近期对局记录</strong></div>'
    cache_note = f'<p class="cache-note">{_esc(snapshot.cache_note)}</p>' if snapshot.cache_note else ""
    return _assemble_valorant_ledger_doc(snapshot, matches_html, cache_note, cache_label, cache_class, tot_rr_cls, reg.css())


def _assemble_valorant_ledger_doc(
    snapshot: ValorantSnapshot,
    matches_html: str,
    cache_note: str,
    cache_label: str,
    cache_class: str,
    tot_rr_cls: str,
    dimg_css: str,
) -> str:
    css = f"""
*{{box-sizing:border-box}}html,body{{margin:0;padding:0;background:#0D0D0F}}
body{{font-family:{HUD_FONT_STACK};font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased;color:#F4F4F5}}
.av-pic{{display:block;width:100%;height:100%;background-repeat:no-repeat;background-size:cover;background-position:center}}
.valorant-card{{width:1080px;position:relative;overflow:hidden;padding:48px 56px 42px;background:#0D0D0F}}
.page-head{{display:flex;justify-content:space-between;align-items:flex-end;gap:32px;padding-bottom:28px;border-bottom:1px solid rgba(255,255,255,.12)}}
.identity{{min-width:0;flex:1}}
.kicker{{margin:0 0 8px;color:#6E6E77;font-size:12.5px;font-weight:500;letter-spacing:.16em}}
h1{{max-width:560px;margin:0;overflow:hidden;color:#FAFAFA;font-size:40px;font-weight:700;line-height:1.1;letter-spacing:-.02em;text-overflow:ellipsis;white-space:nowrap}}
.record-line{{display:flex;align-items:baseline;gap:12px;margin-top:9px;color:#8E8E96;font-size:14px}}
.record-line strong{{color:#E4E4E7;font-size:16px;font-weight:700}}
.kpis{{display:flex;gap:36px;text-align:right;flex:0 0 auto}}
.kpi strong{{display:block;font-size:32px;line-height:1.05;font-weight:700;color:#F4F4F5;letter-spacing:-.02em}}
.kpi span{{display:block;margin-top:6px;color:#6E6E77;font-size:11px;font-weight:500;letter-spacing:.06em}}
.l-head,.match-row{{display:grid;grid-template-columns:60px 84px 196px minmax(170px,1fr) 136px 136px;align-items:center;gap:14px}}
.l-head{{min-height:40px;padding:0 12px 0 18px;color:#6E6E77;font-size:11px;font-weight:500;border-bottom:1px solid rgba(255,255,255,.07)}}
.l-head span:nth-child(5),.l-head span:nth-child(6){{text-align:right}}
.match-row{{--bar:#52525B;min-height:68px;padding:10px 12px 10px 18px;border-bottom:1px solid rgba(255,255,255,.055);box-shadow:inset 3px 0 0 var(--bar)}}
.match-row.win{{--bar:#0D6B56}}.match-row.loss{{--bar:#9E1F28}}
.v-stamp{{display:inline-flex;align-items:center;justify-content:center;min-width:34px;height:30px;padding:0 8px;font-size:15px;font-weight:700;color:#FAFAFA;background:#3A3A40}}
.v-stamp.win{{background:#0D6B56}}.v-stamp.loss{{background:#9E1F28}}.v-stamp.two{{font-size:12.5px;letter-spacing:.04em}}
.v-score{{font-size:21px;font-weight:700;color:#D4D4D8;letter-spacing:-.02em}}.match-row.win .v-score{{color:#F4F4F5}}
.agent{{min-width:0;display:flex;align-items:center;gap:13px}}
.agent-av{{width:36px;height:36px;flex:0 0 36px;overflow:hidden;border-radius:6px;background:#18181B}}
.agent>div,.v-map,.v-combat,.v-rank{{min-width:0}}
.agent strong,.v-map strong,.v-combat strong,.v-rank strong{{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.agent strong{{color:#F4F4F5;font-size:15.5px;font-weight:700}}.highlight{{display:block;margin-top:3px;color:#8E8E96;font-size:11px}}
.v-map strong{{color:#E4E4E7;font-size:14px;font-weight:500}}.v-combat,.v-rank{{text-align:right}}
.v-combat strong{{color:#E4E4E7;font-size:15px;font-weight:500}}.v-rank strong{{color:#D4D4D8;font-size:13.5px;font-weight:500}}
.v-map small,.v-combat small,.v-rank small{{display:block;margin-top:3px;color:#6E6E77;font-size:11px}}
.rr-pos{{color:#2EB897!important;font-weight:700}}.rr-neg{{color:#E0525E!important;font-weight:700}}
.empty-state{{min-height:160px;display:grid;place-content:center;color:#6E6E77;font-size:14px}}
.cache-note{{margin:20px 0 0;padding:2px 0 2px 16px;border-left:2px solid rgba(255,255,255,.22);color:#8E8E96;font-size:12px}}
footer{{display:flex;justify-content:space-between;align-items:center;margin-top:24px;padding-top:14px;border-top:1px solid rgba(255,255,255,.07);color:#52525B;font-size:11px;letter-spacing:.04em}}
.status.live{{color:#2EB897}}.status.stale{{color:#A1A1AA}}
{dimg_css}
"""
    return (
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>{css}</style></head><body>'
        f'<main id="valorant-card" class="valorant-card" data-testid="valorant-card">'
        f'<header class="page-head"><div class="identity"><p class="kicker">无畏契约  ·  排位战绩</p>'
        f'<h1>{_esc(snapshot.riot_id)}</h1><div class="record-line"><strong>{_esc(snapshot.rank)}</strong><span>{_esc(snapshot.record)}</span></div></div>'
        f'<div class="kpis"><div class="kpi"><strong>{_esc(snapshot.win_rate)}</strong><span>近十场胜率</span></div>'
        f'<div class="kpi"><strong>{_esc(snapshot.kda)}</strong><span>场均 KDA</span></div>'
        f'<div class="kpi"><strong>{_esc(snapshot.acs)}</strong><span>平均 ACS</span></div>'
        f'<div class="kpi"><strong class="{tot_rr_cls}">{_esc(snapshot.rr_change)}</strong><span>战绩指标</span></div></div></header>'
        f'<section class="match-list"><div class="l-head"><span>胜负</span><span>比分</span><span>特工</span><span>地图 / 时间</span><span>K / D / A</span><span>段位 / 详情</span></div>'
        f'{matches_html}</section>{cache_note}'
        f'<footer><span>数据状态 · {_esc(snapshot.source_updated_at)} · 更新于 {_esc(snapshot.fetched_at)}</span>'
        f'<span class="status {cache_class}">{_esc(cache_label)}</span></footer></main></body></html>'
    )


def render_val_shop_html(shop: MvalShopSnapshot) -> str:
    reg = DataUriRegistry()

    def _card_html(item: Any, idx: int) -> str:
        bg_cls = reg.register(item.bg_data_uri)
        pic_cls = reg.register(item.pic_data_uri)
        img_html = (
            f'<i class="skin-img {pic_cls}"></i>'
            if pic_cls
            else '<div class="skin-ph">VALORANT WEAPON FINISH</div>'
        )
        disc_badge = (
            f'<span class="disc">-{_esc(str(item.discount_pct).strip("-"))}</span>'
            if item.discount_pct
            else ""
        )
        vp_sub = f'<span class="vp">{_esc(item.vp_price)} VP</span>' if item.vp_price else ""
        price_txt = str(item.rmb_price or "--")
        if price_txt and not price_txt.startswith(("¥", "￥")) and price_txt[0].isdigit():
            price_txt = f"¥{price_txt}"
        card_cls = f"card {bg_cls}" if bg_cls else "card"
        return (
            f'<div class="{card_cls}"><div class="card-top"><span class="slot">#0{idx}</span>{disc_badge}</div>'
            f'<div class="img-wrap">{img_html}</div>'
            f'<div class="card-bot"><div class="skin-name">{_esc(item.goods_name)}</div>'
            f'<div class="price-box">{vp_sub}<span class="rmb">{_esc(price_txt)}</span></div></div></div>'
        )

    daily_cards = "".join(_card_html(it, i) for i, it in enumerate(shop.items, 1)) or '<div class="empty">今日商店暂未刷出商品</div>'
    nm_section = ""
    if shop.night_market_items:
        nm_cards = "".join(_card_html(it, i) for i, it in enumerate(shop.night_market_items, 1))
        nm_section = f'<div class="sec-hd">夜市专属折扣 · NIGHT MARKET</div><div class="grid">{nm_cards}</div>'

    tier_txt = f"  ·  {shop.tier_text}" if shop.tier_text else ""
    css = f"""
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:980px;background:#0D0D0F;font-family:{HUD_FONT_STACK};color:#F4F4F5;font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}}
#poster-card{{width:980px;background:#0D0D0F;overflow:hidden}}
.slab{{background:#9E1F28;padding:36px 48px 32px;display:flex;justify-content:space-between;align-items:flex-end;border-bottom:1px solid rgba(255,255,255,.14)}}
.kicker{{font-size:12px;letter-spacing:.16em;color:rgba(255,255,255,.78);margin-bottom:8px}}
h1{{font-size:36px;font-weight:700;color:#FFFFFF;letter-spacing:-.02em}}
.sub{{margin-top:8px;font-size:13px;color:rgba(255,255,255,.78)}}
.timer{{text-align:right}}.timer strong{{display:block;font-size:26px;color:#FFFFFF}}.timer span{{display:block;margin-top:6px;font-size:11.5px;color:rgba(255,255,255,.76)}}
.canvas{{padding:32px 48px 38px}}
.sec-hd{{margin:24px 0 14px;padding-bottom:10px;border-bottom:1px solid rgba(255,255,255,.09);font-size:12.5px;letter-spacing:.14em;color:#A1A1AA}}
.grid{{display:grid;grid-template-columns:repeat(2,1fr);gap:18px}}
.card{{height:212px;background-color:#141417;border:1px solid rgba(255,255,255,.09);padding:16px 20px;display:flex;flex-direction:column;justify-content:space-between;position:relative;overflow:hidden}}
.card-top{{display:flex;justify-content:space-between;align-items:center}}
.slot{{font-size:12px;font-weight:700;color:#6E6E77;letter-spacing:.08em}}
.disc{{padding:2px 8px;background:#9E1F28;color:#FAFAFA;font-size:12px;font-weight:700}}
.img-wrap{{height:108px;display:flex;align-items:center;justify-content:center}}
.skin-img{{display:block;width:90%;height:104px;background-size:contain!important;background-repeat:no-repeat!important}}
.skin-ph{{font-size:11.5px;letter-spacing:.16em;color:#52525B;font-weight:700}}
.card-bot{{display:flex;justify-content:space-between;align-items:baseline;gap:12px}}
.skin-name{{font-size:16px;font-weight:700;color:#F4F4F5;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.price-box{{display:flex;align-items:baseline;gap:10px;flex-shrink:0}}
.vp{{font-size:12px;color:#A1A1AA}}.rmb{{font-size:20px;font-weight:700;color:#2EB897}}
.empty{{grid-column:1/-1;padding:40px;text-align:center;color:#6E6E77}}
footer{{display:flex;justify-content:space-between;margin-top:28px;padding-top:14px;border-top:1px solid rgba(255,255,255,.07);font-size:11px;color:#52525B;letter-spacing:.04em}}
{reg.css()}
"""
    return (
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>{css}</style></head><body>'
        f'<main id="poster-card" data-testid="val-shop-card"><header class="slab"><div>'
        f'<div class="kicker">无畏契约  ·  掌瓦每日商店</div><h1>{_esc(shop.role_name)}</h1>'
        f'<div class="sub">每日 08:00 自动轮换{_esc(tier_txt)}</div></div>'
        f'<div class="timer"><strong>{_esc(shop.countdown_text)}</strong><span>距离刷新  ·  {_esc(shop.fetched_at_text)}</span></div></header>'
        f'<div class="canvas"><div class="grid">{daily_cards}</div>{nm_section}'
        f'<footer><span>掌上无畏契约 · 每日商店直连</span><span>无畏契约国服</span></footer></div></main></body></html>'
    )
