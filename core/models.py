"""Normalized immutable data models for CS2, VALORANT, and League of Legends cards."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

MatchResult = Literal["win", "loss", "draw", "finished"]
MatchHistorySource = Literal["pvp", "official", "mixed", "fivee"]
CacheStatus = Literal["live", "fresh", "stale"]


@dataclass(frozen=True, slots=True)
class MatchPlayerSnapshot:
    steam_id: str
    name: str
    avatar_url: str
    team: int
    team_id: str
    is_group_member: bool
    kills: str
    assists: str
    deaths: str
    kd: str
    rating: str
    adr: str
    we: str
    pvp_score: str
    score_change: str
    mvp: bool
    svp: bool = False
    domain: str = ""
    hs_rate: str = "-"
    k3: str = "-"
    k4: str = "-"
    k5: str = "-"
    first_kills: str = "-"
    clutches: str = "-"
    kast: str = "-"


@dataclass(frozen=True, slots=True)
class MatchSnapshot:
    match_id: str
    steam_id: str
    name: str
    avatar_url: str
    map_name: str
    mode: str
    result: MatchResult
    result_label: str
    own_score: str
    opponent_score: str
    team1_score: str
    team2_score: str
    team1_name: str
    team2_name: str
    kills: str
    assists: str
    deaths: str
    kd: str
    rating: str
    we: str
    pvp_score: str
    score_change: str
    duration: str
    ended_at: str
    k4: str
    k5: str
    mvp: bool
    players: tuple[MatchPlayerSnapshot, ...]
    source: Literal["pvp", "official", "fivee"]
    adr: str = "-"
    hs_rate: str = "-"
    k3: str = "-"
    first_kills: str = "-"
    clutches: str = "-"
    kast: str = "-"
    half_score: str = ""
    svp: bool = False
    rank_label: str = ""


@dataclass(frozen=True, slots=True)
class MatchHistorySnapshot:
    steam_id: str
    name: str
    avatar_url: str
    total: int
    wins: int
    losses: int
    draws: int
    win_rate: str
    avg_rating: str
    elo_change: str
    matches: tuple[MatchSnapshot, ...]
    source: MatchHistorySource = "mixed"
    player_id: str = ""


@dataclass(frozen=True, slots=True)
class MapSnapshot:
    name: str
    matches: str
    win_rate: str
    win_percent: float | None


@dataclass(frozen=True, slots=True)
class WeaponSnapshot:
    name: str
    kills: str


@dataclass(frozen=True, slots=True)
class StatsSnapshot:
    name: str
    avatar_url: str
    steam_id: str
    season: str
    score: str
    rating: str
    matches: str
    win_rate: str
    win_percent: float | None
    kd: str
    kills: str
    assists: str
    deaths: str
    adr: str
    headshot_rate: str
    headshot_percent: float | None
    rws: str
    mvp: str
    maps: tuple[MapSnapshot, ...]
    weapons: tuple[WeaponSnapshot, ...]
    summary: str
    source: Literal["pvp", "official"] = "pvp"


@dataclass(frozen=True, slots=True)
class DailyMemberSummary:
    user_id: str
    steam_id: str
    name: str
    matches: int
    wins: int
    losses: int
    draws: int
    kills: int
    assists: int
    deaths: int
    kd: float | None
    avg_rating: float | None
    avg_adr: float | None
    elo_change: float | None
    mvp_count: int
    maps: tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class DailyGroupSummary:
    group_id: str
    summary_date: date
    unique_matches: int
    total_bound_members: int
    failed_members: int
    members: tuple[DailyMemberSummary, ...]


@dataclass(frozen=True, slots=True)
class ValorantMatch:
    agent: str
    result: str
    score: str
    kda: str
    acs: str
    map_name: str
    rank: str
    rr_change: str
    ended_at: str
    duration: str
    highlight: str = ""
    hero_icon_url: str = ""


@dataclass(frozen=True, slots=True)
class ValorantSnapshot:
    riot_id: str
    rank: str
    record: str
    win_rate: str
    kda: str
    acs: str
    rr_change: str
    source_updated_at: str
    fetched_at: str
    matches: tuple[ValorantMatch, ...]
    cache_status: CacheStatus = "live"
    cache_note: str = ""


@dataclass(frozen=True, slots=True)
class MvalRoleInfo:
    role_id: str
    role_name: str
    tier_text: str
    competitive_tier: int
    role_level: str
    avatar_url: str
    scene: str


@dataclass(frozen=True, slots=True)
class MvalSeasonCard:
    rank_detail: str = ""
    kda: str = ""
    win_rate: str = ""
    avg_acs: str = ""
    kast: str = ""
    hs_pct: str = ""
    round_win_rate: str = ""
    total_time: str = ""
    game_level: str = ""
    matches: str = ""


@dataclass(frozen=True, slots=True)
class MvalShopItem:
    goods_id: str
    goods_name: str
    rmb_price: str
    vp_price: str = ""
    goods_pic: str = ""
    bg_image: str = ""
    pic_data_uri: str = ""
    bg_data_uri: str = ""
    discount_pct: str = ""
    is_night_market: bool = False


@dataclass(frozen=True, slots=True)
class MvalShopSnapshot:
    user_id: str
    role_name: str
    tier_text: str
    fetched_at_text: str
    countdown_text: str
    items: tuple[MvalShopItem, ...]
    night_market_items: tuple[MvalShopItem, ...] = ()


@dataclass(frozen=True, slots=True)
class LolSummonerProfile:
    area_id: int
    area_name: str
    openid: str
    name: str
    level: int = 0
    icon_id: int = 0
    tag_num: str = ""

    @property
    def display_name(self) -> str:
        if self.tag_num and "#" not in self.name:
            return f"{self.name}#{self.tag_num}"
        return self.name


@dataclass(frozen=True, slots=True)
class LolBattleSummary:
    game_id: str
    mode: str
    champion: str
    won: bool
    kills: int
    deaths: int
    assists: int
    duration_seconds: int
    ended_at_ts: int
    ended_at_text: str
    game_score: float = 0.0
    badge: str = ""
    rank_text: str = ""
    is_remake: bool = False
    hero_icon_url: str = ""


@dataclass(frozen=True, slots=True)
class LolStatsSnapshot:
    summoner_name: str
    area_name: str
    level: int
    record_text: str
    win_rate_text: str
    avg_kda_text: str
    fetched_at: str
    matches: tuple[LolBattleSummary, ...]


@dataclass(frozen=True, slots=True)
class ValRoleInfo:
    subject: str
    name: str
    level: int = 0
    card: str = ""


@dataclass(frozen=True, slots=True)
class RiotCnPlayerRow:
    player_id: str
    name: str
    team: int
    hero: str
    kills: int
    deaths: int
    assists: int
    primary_metric_label: str
    primary_metric_value: str
    secondary_metric_label: str
    secondary_metric_value: str
    tertiary_label: str
    tertiary_value: str
    badges: tuple[str, ...] = ()
    is_group_member: bool = False
    user_id: str = ""
    member_label: str = ""
    won: bool | None = None
    team_made_size: int = 0
    hero_icon_url: str = ""


@dataclass(frozen=True, slots=True)
class RiotCnMatchSnapshot:
    game: Literal["lol", "valorant"]
    match_id: str
    mode: str
    map_name: str
    area_name: str
    ended_at_ts: int
    ended_at_text: str
    duration_text: str
    team1_name: str
    team1_score: str
    team2_name: str
    team2_score: str
    winning_team: int | None
    players: tuple[RiotCnPlayerRow, ...]
    tracked_ids: tuple[str, ...] = ()
    extra_note: str = ""
    is_remake: bool = False
    dedup_ids: tuple[str, ...] = ()

    @property
    def group_members(self) -> tuple[RiotCnPlayerRow, ...]:
        tracked = set(self.tracked_ids)
        return tuple(
            p for p in self.players if p.is_group_member or (bool(p.player_id) and p.player_id in tracked)
        )


@dataclass(frozen=True, slots=True)
class PosterRenderSpec:
    card_type: str
    html_document: str
    selector: str
    width: int
    height: int = 900
