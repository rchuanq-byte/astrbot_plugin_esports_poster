"""100% fictional, sanitized showcase fixtures for zero-config /战报预览 (esports_demo)."""

from __future__ import annotations

from datetime import date

from .cards_cs2 import render_cs2_match_hud_html, render_daily_summary_html
from .cards_riot import (
    render_lol_stats_html,
    render_riot_cn_match_html,
    render_val_shop_html,
    render_valorant_html,
)
from .models import (
    DailyGroupSummary,
    DailyMemberSummary,
    LolBattleSummary,
    LolStatsSnapshot,
    MatchPlayerSnapshot,
    MatchSnapshot,
    MvalShopItem,
    MvalShopSnapshot,
    PosterRenderSpec,
    RiotCnMatchSnapshot,
    RiotCnPlayerRow,
    ValorantMatch,
    ValorantSnapshot,
)


def build_demo_cs2_match(*, win: bool = True) -> tuple[MatchSnapshot, str]:
    t1_rows = (
        MatchPlayerSnapshot("76561198000000101", "突破阿泽", "", 1, "A", win, "26", "5", "13", "2.00", "1.52", "104.5", "16.2", "2240", "+26", True, False, "", "58%", "2", "1", "1", "5", "2", "82%"),
        MatchPlayerSnapshot("76561198000000102", "白给小牛", "", 1, "A", win, "25", "6", "14", "1.79", "1.45", "100.3", "15.3", "2215", "+25", False, False, "", "52%", "2", "-", "-", "3", "1", "79%"),
        MatchPlayerSnapshot("76561198000000103", "残局大师", "", 1, "A", False, "24", "7", "15", "1.60", "1.38", "96.1", "14.4", "2190", "+24", False),
        MatchPlayerSnapshot("76561198000000104", "烟中恶鬼", "", 1, "A", False, "23", "5", "16", "1.44", "1.31", "91.9", "13.5", "2165", "+23", False),
        MatchPlayerSnapshot("76561198000000105", "狙神老K", "", 1, "A", False, "22", "6", "17", "1.29", "1.24", "87.7", "12.6", "2140", "+22", False),
    )
    t2_rows = (
        MatchPlayerSnapshot("76561198000000201", "对面大哥", "", 2, "B", not win, "21", "7", "13", "1.62", "1.17", "83.5", "11.7", "2115", "-19", False, True, "", "58%", "1", "1", "-", "3", "1", "74%"),
        MatchPlayerSnapshot("76561198000000202", "急停标兵", "", 2, "B", not win, "20", "5", "14", "1.43", "1.10", "79.3", "10.8", "2090", "-20", False),
        MatchPlayerSnapshot("76561198000000203", "静音摸排", "", 2, "B", False, "19", "6", "15", "1.27", "1.03", "75.1", "9.9", "2065", "-21", False),
        MatchPlayerSnapshot("76561198000000204", "闪光艺术家", "", 2, "B", False, "18", "7", "16", "1.12", "0.96", "70.9", "9.0", "2040", "-22", False),
        MatchPlayerSnapshot("76561198000000205", "守包铁卫", "", 2, "B", False, "17", "5", "17", "1.00", "0.89", "66.7", "8.1", "2015", "-23", False),
    )
    if win:
        snap = MatchSnapshot(
            match_id="PVP@DEMO-CS2-WIN", steam_id="76561198000000101", name="突破阿泽", avatar_url="",
            map_name="荒漠迷城", mode="完美天梯", result="win", result_label="胜利",
            own_score="13", opponent_score="9", team1_score="13", team2_score="9",
            team1_name="破晓小队", team2_name="远征军团", kills="26", assists="5", deaths="13",
            kd="2.00", rating="1.52", we="16.2", pvp_score="2240", score_change="+26",
            duration="38 分钟", ended_at="2026-12-30 21:40", k4="1", k5="1", mvp=True,
            players=t1_rows + t2_rows, source="pvp", adr="104.5", hs_rate="58%",
            first_kills="5", clutches="2", half_score="7:5 / 6:4",
        )
        comm = "突破阿泽｜胜利｜破晓小队\n五次首杀撕开A区防线，残局双杀一锤定音。\n白给小牛｜胜利｜破晓小队\n中路烟闪协同到位，下半场稳住经济节奏。\n不想被点评可发送 /关闭锐评"
    else:
        snap = MatchSnapshot(
            match_id="PVP@DEMO-CS2-LOSS", steam_id="76561198000000201", name="对面大哥", avatar_url="",
            map_name="核子危机", mode="完美天梯", result="loss", result_label="失败",
            own_score="8", opponent_score="13", team1_score="13", team2_score="8",
            team1_name="铁幕防线", team2_name="夜巡小队", kills="21", assists="7", deaths="13",
            kd="1.62", rating="1.17", we="11.7", pvp_score="2115", score_change="-19",
            duration="35 分钟", ended_at="2026-12-30 22:15", k4="1", k5="-", mvp=False,
            players=t1_rows + t2_rows, source="pvp", adr="83.5", hs_rate="58%",
            half_score="8:4 / 5:4", svp=True,
        )
        comm = "对面大哥｜失败｜夜巡小队\n外场交出全场最高伤害与四杀，无奈内场回防失守。\n不想被点评可发送 /关闭锐评"
    return snap, comm


def build_demo_val_match(*, win: bool = True) -> tuple[RiotCnMatchSnapshot, str]:
    t1 = (
        RiotCnPlayerRow("val-p1", "凌风破晓#1024", 1, "捷风", 25, 11, 6, "ACS", "318", "首杀", "6 (38%)", "段位/RR", "神话3 +24RR", ("MVP", "ACE"), win, "demo_1", "阿凌", True if win else False),
        RiotCnPlayerRow("val-p2", "星河守望#2048", 1, "猎枭", 18, 12, 11, "ACS", "242", "首杀", "2 (27%)", "段位/RR", "神话2 +21RR", (), win, "demo_2", "小星", True if win else False),
        RiotCnPlayerRow("val-p3", "暗影猎手#3301", 1, "幽影", 16, 13, 9, "ACS", "205", "首杀", "2 (24%)", "段位/RR", "神话1 +19RR"),
        RiotCnPlayerRow("val-p4", "破晓铁壁#4402", 1, "奇乐", 14, 11, 7, "ACS", "184", "首杀", "1 (22%)", "段位/RR", "超凡3 +18RR"),
        RiotCnPlayerRow("val-p5", "霜寒圣女#5503", 1, "贤者", 11, 12, 13, "ACS", "156", "首杀", "0 (19%)", "段位/RR", "超凡3 +17RR"),
    )
    t2 = (
        RiotCnPlayerRow("val-p6", "苍穹狂飙#9001", 2, "芮娜", 19, 16, 4, "ACS", "256", "首杀", "4 (33%)", "段位/RR", "神话2 -16RR", ("SVP",), not win, "demo_6", "阿瓦", False),
        RiotCnPlayerRow("val-p7", "紫雾潜行#9002", 2, "暮蝶", 14, 17, 7, "ACS", "196", "首杀", "2 (25%)", "段位/RR", "神话1 -18RR"),
        RiotCnPlayerRow("val-p8", "追猎雷霆#9003", 2, "铁臂", 12, 17, 8, "ACS", "168", "首杀", "2 (21%)", "段位/RR", "超凡3 -19RR"),
        RiotCnPlayerRow("val-p9", "零点哨戒#9004", 2, "零", 9, 17, 5, "ACS", "138", "首杀", "1 (20%)", "段位/RR", "超凡2 -20RR"),
        RiotCnPlayerRow("val-p10", "海啸潮汐#9005", 2, "海神", 5, 17, 6, "ACS", "105", "首杀", "0 (17%)", "段位/RR", "超凡2 -21RR"),
    )
    tracked = ("val-p1", "val-p2") if win else ("val-p6",)
    snap = RiotCnMatchSnapshot(
        game="valorant",
        match_id="VAL-DEMO-WIN-01" if win else "VAL-DEMO-LOSS-01",
        mode="竞技排位",
        map_name="霓虹町" if win else "莲华古城",
        area_name="国服",
        ended_at_ts=1767093000,
        ended_at_text="2026-12-30 21:30",
        duration_text="35 分钟",
        team1_name="防守方",
        team1_score="13",
        team2_name="进攻方",
        team2_score="7",
        winning_team=1,
        players=t1 + t2,
        tracked_ids=tracked,
    )
    comm = (
        "阿凌（捷风 · 胜）：六次首杀撕裂防线，ACE收割全场。\n不想被点评可发送 /关闭锐评"
        if win
        else "阿瓦（芮娜 · 负）：孤胆四次首杀力扛正面火力，SVP尽力局。\n不想被点评可发送 /关闭锐评"
    )
    return snap, comm


def build_demo_lol_match() -> tuple[RiotCnMatchSnapshot, str]:
    t1 = (
        RiotCnPlayerRow("lol-1", "听风吟剑破晓", 1, "亚索", 14, 3, 9, "评分", "14.8", "对英雄伤害", "38.5k", "补刀/经济", "248刀 · 17.2k", ("MVP", "五杀"), True, "demo_l1", "阿风", True),
        RiotCnPlayerRow("lol-2", "天音波回音击", 1, "盲僧", 9, 4, 14, "评分", "12.4", "对英雄伤害", "24.2k", "补刀/经济", "182刀 · 14.3k", (), True, "demo_l2", "老李", True),
        RiotCnPlayerRow("lol-3", "纳祖芒之荣耀", 1, "奎桑提", 4, 2, 12, "评分", "10.8", "对英雄伤害", "19.8k", "补刀/经济", "210刀 · 13.4k"),
        RiotCnPlayerRow("lol-4", "暴走重炮金克", 1, "金克丝", 3, 3, 11, "评分", "10.2", "对英雄伤害", "26.4k", "补刀/经济", "236刀 · 14.8k"),
        RiotCnPlayerRow("lol-5", "幽冥监牢锤石", 1, "锤石", 1, 3, 21, "评分", "11.6", "对英雄伤害", "9.6k", "补刀/经济", "38刀 · 10.6k"),
    )
    t2 = (
        RiotCnPlayerRow("lol-6", "暗裔魔剑无双", 2, "剑魔", 6, 6, 4, "评分", "10.4", "对英雄伤害", "28.9k", "补刀/经济", "219刀 · 13.9k", ("SVP",)),
        RiotCnPlayerRow("lol-7", "破败王佛耶戈", 2, "佛耶戈", 4, 7, 5, "评分", "8.1", "对英雄伤害", "18.2k", "补刀/经济", "165刀 · 11.8k"),
        RiotCnPlayerRow("lol-8", "九尾妖狐阿狸", 2, "阿狸", 3, 6, 6, "评分", "7.9", "对英雄伤害", "20.4k", "补刀/经济", "192刀 · 12.2k"),
        RiotCnPlayerRow("lol-9", "虚空之女卡莎", 2, "卡莎", 2, 6, 4, "评分", "7.2", "对英雄伤害", "17.5k", "补刀/经济", "204刀 · 11.9k"),
        RiotCnPlayerRow("lol-10", "曙光女神蕾欧", 2, "蕾欧娜", 0, 6, 8, "评分", "6.8", "对英雄伤害", "8.1k", "补刀/经济", "34刀 · 9.4k"),
    )
    snap = RiotCnMatchSnapshot(
        game="lol", match_id="LOL-DEMO-WIN-01", mode="单双排", map_name="召唤师峡谷",
        area_name="艾欧尼亚", ended_at_ts=1767096000, ended_at_text="2026-12-30 22:20",
        duration_text="30 分钟", team1_name="蓝色方", team1_score="31", team2_name="红色方",
        team2_score="15", winning_team=1, players=t1 + t2, tracked_ids=("lol-1", "lol-2"),
    )
    return snap, "阿风（亚索 · 胜）：中路对线压制辐射野区，大龙团狂风绝息斩五杀终结比赛。\n不想被点评可发送 /关闭锐评"


def build_demo_poster_spec(kind: str = "cs2") -> tuple[str, PosterRenderSpec]:
    """Build a zero-config showcase PosterRenderSpec + human caption for /战报预览."""
    key = (kind or "cs2").strip().lower()
    if key in {"cs2_loss", "csloss", "cs2-loss"}:
        snap, comm = build_demo_cs2_match(win=False)
        return (
            "🔴 [预览 · CS2 战败海报] 核子危机 8:13（瑞士绯红顶栏 · 10人同局对比）",
            PosterRenderSpec("demo-cs2-loss", render_cs2_match_hud_html(snap, commentary=comm), "#match-card", 1120),
        )
    if key in {"val", "valorant", "瓦", "无畏契约"}:
        snap, comm = build_demo_val_match(win=True)
        return (
            "🟢 [预览 · 无畏契约 5v5 战报] 霓虹町 13:7（离线特工头像 · 左右同屏对比）",
            PosterRenderSpec("demo-val-win", render_riot_cn_match_html(snap, commentary=comm), "#riot-cn-match-card", 1200),
        )
    if key in {"val_loss", "valloss", "val-loss"}:
        snap, comm = build_demo_val_match(win=False)
        return (
            "🔴 [预览 · 无畏契约 5v5 惜败海报] 莲华古城 7:13（离线特工头像 · 瑞士绯红顶栏）",
            PosterRenderSpec("demo-val-loss", render_riot_cn_match_html(snap, commentary=comm), "#riot-cn-match-card", 1200),
        )
    if key in {"lol", "英雄联盟", "撸"}:
        snap, comm = build_demo_lol_match()
        return (
            "🟢 [预览 · 英雄联盟 5v5 战报] 召唤师峡谷 31:15（173英雄离线头像 · 参团与伤害占比）",
            PosterRenderSpec("demo-lol-win", render_riot_cn_match_html(snap, commentary=comm), "#riot-cn-match-card", 1200),
        )
    if key in {"val_ledger", "瓦账本"}:
        v_snap = ValorantSnapshot(
            riot_id="阿瓦#88888", rank="超凡入圣 3", record="6胜 3负 1平", win_rate="60%",
            kda="1.42", acs="264", rr_change="+38 RR", source_updated_at="实时同步",
            fetched_at="2026-12-30 22:00",
            matches=(
                ValorantMatch("捷风", "胜利", "13:8", "26/12/5", "324", "莲华古城", "超凡 3", "+24RR", "12-30 21:35", "36 分钟", "MVP · ACE"),
                ValorantMatch("幽影", "失败", "9:13", "16/17/9", "212", "亚海悬城", "超凡 3", "-15RR", "12-30 20:50", "35 分钟", "SVP"),
                ValorantMatch("猎枭", "平局", "14:14", "21/18/14", "245", "日落之城", "超凡 3", "+2RR", "12-30 19:55", "46 分钟"),
                ValorantMatch("芮娜", "胜利", "13:10", "23/15/4", "288", "源工重镇", "超凡 3", "+20RR", "12-30 18:40", "38 分钟", "MVP"),
            ),
        )
        return (
            "📊 [预览 · 无畏契约近期战绩账本] 阿瓦#88888",
            PosterRenderSpec("demo-val-ledger", render_valorant_html(v_snap), "#valorant-card", 1080),
        )
    if key in {"lol_ledger", "lol账本"}:
        l_snap = LolStatsSnapshot(
            summoner_name="听风吟剑#10248", area_name="艾欧尼亚", level=342,
            record_text="近4场 3胜 1负", win_rate_text="75%", avg_kda_text="10.8/3.2/8.5",
            fetched_at="2026-12-30 22:10",
            matches=(
                LolBattleSummary("DEMO-1", "单双排", "亚索", True, 14, 3, 9, 1740, 1767093000, "12-30 21:30", 14.6, "MVP · 五杀", "璀璨钻石I"),
                LolBattleSummary("DEMO-2", "单双排", "盲僧", False, 6, 6, 7, 1920, 1767090000, "12-30 20:40", 9.8, "SVP", "璀璨钻石I"),
                LolBattleSummary("DEMO-3", "灵活排位", "金克丝", True, 13, 2, 10, 1860, 1767086000, "12-30 19:35", 13.8, "MVP", "璀璨钻石II"),
                LolBattleSummary("DEMO-4", "大乱斗", "泽丽", True, 16, 6, 14, 1140, 1767082000, "12-30 18:30", 12.9, "四杀", "璀璨钻石II"),
            ),
        )
        return (
            "📊 [预览 · 英雄联盟近期战绩账本] 听风吟剑#10248",
            PosterRenderSpec("demo-lol-ledger", render_lol_stats_html(l_snap), "#lol-stats-card", 1080),
        )
    if key in {"daily", "日报", "群报"}:
        d_sum = DailyGroupSummary(
            group_id="DEMO-GROUP", summary_date=date(2026, 12, 30), unique_matches=9,
            total_bound_members=14, failed_members=0,
            members=(
                DailyMemberSummary("u1", "76561198000000101", "突破阿泽", 5, 4, 1, 0, 112, 26, 68, 1.65, 1.41, 96.4, 58.0, 3, (("荒漠迷城", 3),)),
                DailyMemberSummary("u2", "76561198000000103", "残局大师", 4, 3, 1, 0, 84, 21, 56, 1.50, 1.28, 88.2, 41.0, 1, (("炼狱小镇", 2),)),
                DailyMemberSummary("u3", "76561198000000105", "狙神老K", 6, 3, 3, 0, 108, 18, 89, 1.21, 1.14, 79.5, 12.0, 1, (("核子危机", 3),)),
                DailyMemberSummary("u4", "76561198000000102", "白给小牛", 5, 1, 4, 0, 69, 29, 88, 0.78, 0.89, 68.4, -34.0, 0, (("荒漠迷城", 3),)),
            ),
        )
        ed = "今晚全群九场天梯整体胜率过半，突破阿泽与残局大师在荒漠迷城手感滚烫；白给小牛虽遭遇连败，但道具协同依旧在线。"
        return (
            "📰 [预览 · CS2 每日群报] 瑞士极简主义群战绩汇总",
            PosterRenderSpec("demo-daily", render_daily_summary_html(d_sum, commentary=ed), "#daily-summary-card", 1100),
        )
    if key in {"shop", "商店"}:
        import base64

        def _w_svg(accent: str, label: str) -> str:
            svg = (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 110">'
                f'<line x1="28" y1="54" x2="332" y2="54" stroke="{accent}" stroke-width="4"/>'
                '<rect x="92" y="38" width="152" height="22" fill="#27272A" stroke="#A1A1AA" stroke-width="1.5"/>'
                '<polygon points="62,44 92,40 92,68 48,78" fill="#3F3F46"/>'
                '<polygon points="166,60 186,60 176,94 156,94" fill="#3F3F46"/>'
                '<rect x="244" y="45" width="76" height="8" fill="#52525B"/>'
                f'<text x="180" y="24" text-anchor="middle" fill="#71717A" font-family="Segoe UI,sans-serif" font-size="11" letter-spacing="3">{label}</text>'
                "</svg>"
            )
            return f"data:image/svg+xml;base64,{base64.b64encode(svg.encode('utf-8')).decode('ascii')}"

        shop = MvalShopSnapshot(
            user_id="demo_u", role_name="凌风破晓#1024", tier_text="神话 3",
            fetched_at_text="2026-12-30 22:00", countdown_text="09小时59分",
            items=(
                MvalShopItem("1", "掠夺印象 狂徒", "¥119", "1775", pic_data_uri=_w_svg("#E0525E", "VANDAL · REAVER")),
                MvalShopItem("2", "紫金狂潮 幻象", "¥119", "1775", pic_data_uri=_w_svg("#2EB897", "PHANTOM · PRIME")),
                MvalShopItem("3", "奇点 正义", "¥159", "2175", pic_data_uri=_w_svg("#D4D4D8", "SHERIFF · SINGULARITY")),
                MvalShopItem("4", "混沌序幕 暴徒", "¥159", "2175", pic_data_uri=_w_svg("#E0525E", "VANDAL · PRELUDE")),
            ),
        )
        return (
            "🛒 [预览 · 掌瓦每日商店] 凌风破晓#1024",
            PosterRenderSpec("demo-shop", render_val_shop_html(shop), "#poster-card", 980),
        )
    snap, comm = build_demo_cs2_match(win=True)
    return (
        "🟢 [预览 · CS2 胜利海报] 荒漠迷城 13:9（可选参数：cs2 / cs2_loss / val / val_loss / lol / val_ledger / lol_ledger / daily / shop）",
        PosterRenderSpec("demo-cs2-win", render_cs2_match_hud_html(snap, commentary=comm), "#match-card", 1120),
    )
