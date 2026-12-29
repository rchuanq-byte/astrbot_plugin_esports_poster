"""Async aiohttp client for 掌上无畏契约 (app.mval.qq.com): QR login, 7-day ct refresh, ledger, scoreboard & shop."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import random
import re
import time
from typing import Any
import unicodedata
from urllib.parse import parse_qs, unquote, urlencode, urljoin, urlparse

import aiohttp
from astrbot.api import logger

from .avatars import fetch_allowlisted_image_data_uri
from .models import (
    MvalRoleInfo,
    MvalSeasonCard,
    MvalShopItem,
    MvalShopSnapshot,
    RiotCnMatchSnapshot,
    RiotCnPlayerRow,
    ValorantMatch,
    ValorantSnapshot,
)
from .storage import JsonCredentialStore

CST = timezone(timedelta(hours=8))

MVAL_API_BASE = "https://app.mval.qq.com"
MVAL_LOGIN_PATH = "/go/auth/login_by_qq?source_game_zone=agame&game_zone=agame"
MVAL_ROLE_PATH = "/go/account/get_main_role_raw"
MVAL_CARD_PATH = "/go/mine/card/val_card"
MVAL_SHOP_PATH = "/go/mlol_store/agame/user_store"
MVAL_RECORD_LIST_PATH = "/go/agame/career/record/list?source_game_zone=agame&game_zone=agame"
MVAL_SCOREBOARD_PATH = "/go/agame/career/record/scoreboard"
MVAL_MCODE = "132f0a77d34402abc8463d60100011d19b0e"

PTQR_SHOW_URL = "https://xui.ptlogin2.qq.com/ssl/ptqrshow"
PTQR_LOGIN_URL = "https://xui.ptlogin2.qq.com/ssl/ptqrlogin"
OPENMOBILE_REDIRECT_URL = "https://openmobile.qq.com/oauth2.0/m_get_redirect_url"
PTQR_AID = "716027609"
PTQR_DAID = "381"
PTQR_THIRD_AID = "102061775"
PTQR_U1_URL = "http://connect.qq.com"
PTQR_LOGIN_URL_TEMPLATE = (
    "https://xui.ptlogin2.qq.com/cgi-bin/xlogin?"
    "pt_enable_pwd=1&appid=716027609&pt_3rd_aid=102061775&daid=381"
    "&pt_skey_valid=0&style=35&force_qr=1&autorefresh=1"
    "&s_url=http%3A%2F%2Fconnect.qq.com&refer_cgi=m_authorize"
    "&ucheck=1&fall_to_wv=1&status_os=12"
    "&redirect_uri=auth%3A%2F%2Ftauth.qq.com%2F"
    "&client_id=102061775&pf=openmobile_android&response_type=token"
    "&scope=all&sdkp=a&sdkv=3.5.17.lite"
    "&sign=a6479455d3e49b597350f13f776a6288"
    "&status_machine=MjMxMTdSSzY2Qw%3D%3D&switch=1"
    "&time=1763280194&show_download_ui=true"
    "&h5sig=trobryxo8IPM0GaSQH12mowKG-CY65brFzkK7_-9EW4"
    "&loginty=6"
)

MVAL_APP_UA = (
    "mval/2.7.1.10064 Channel/10068 Manufacturer/Xiaomi "
    "Mozilla/5.0 (Linux; Android 14; 23117RK66C Build/V417IR; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
    "Chrome/120.0.6099.144 Mobile Safari/537.36"
)
QQ_OAUTH_UA = (
    "Mozilla/5.0 (Linux; Android 12; 23117RK66C Build/V417IR; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
    "Chrome/101.0.4951.61 Mobile Safari/537.36 tencent_game_emulator"
)
_AUTH_INVALID_CODES = {1001, 1003, -1001, 999999}
_AUTH_INVALID_SUBSTRINGS = (
    "登录态失效",
    "重新登录",
    "ticket expire",
    "ticket expired",
    "auth web ticket fail",
    "invalid ticket",
)



class MvalError(RuntimeError):
    """Raised when a 掌瓦 App API call or QR OAuth login fails."""

    def __init__(self, message: str, *, auth_invalid: bool = False, code: int = 0) -> None:
        super().__init__(message)
        self.auth_invalid = auth_invalid
        self.code = code


@dataclass(slots=True)
class MvalQRSession:
    user_id: str
    qr_png: bytes
    session: aiohttp.ClientSession
    ptqrtoken: int
    login_sig: str
    login_url: str
    u1_url: str
    pt_openlogin_data: str
    aegis_uid: str
    jsver: str
    pt_uistyle: str = "35"
    ptlang: str = "2052"

    async def close(self) -> None:
        if not self.session.closed:
            with suppress(Exception):
                await self.session.close()


def has_mval_credentials(account: dict[str, Any] | None) -> bool:
    if not isinstance(account, dict):
        return False
    return bool(account.get("userId") and (account.get("tid") or account.get("ct")))


def _mval_code(payload: dict[str, Any]) -> int:
    for key in ("result", "ret", "code"):
        val = payload.get(key)
        if val is not None and val != "":
            try:
                return int(val)
            except (TypeError, ValueError):
                continue
    return 0


def _mval_msg(payload: dict[str, Any]) -> str:
    return str(payload.get("errMsg") or payload.get("msg") or payload.get("error_message") or "").strip()


def _is_mval_auth_invalid(payload: dict[str, Any], http_status: int = 200) -> bool:
    if http_status in {401, 403}:
        return True
    if _mval_code(payload) in _AUTH_INVALID_CODES:
        return True
    msg_low = _mval_msg(payload).lower()
    return any(tok in msg_low for tok in _AUTH_INVALID_SUBSTRINGS)


def build_mval_headers(account: dict[str, Any], *, cookie_variant: str = "real_token") -> dict[str, str]:
    uin = str(account.get("uin") or "0").lstrip("o")
    openid = str(account.get("openid") or "")
    user_id = str(account.get("userId") or "")
    tid = str(account.get("tid") or "")
    acctype = str(account.get("acctype") or "qc")
    appid = str(account.get("appid") or PTQR_THIRD_AID)
    account_type = str(account.get("account_type") or "5")
    token = (
        str(account.get("access_token") or "null")
        if cookie_variant in {"real_token", "qc_compat"} and account.get("access_token")
        else "null"
    )
    cookies = [
        "clientType=9",
        f"uin=o{uin}",
        f"appid={appid}",
        f"acctype={acctype}",
        f"openid={openid}",
        f"access_token={token}",
        f"userId={user_id}",
        f"accountType={account_type}",
        f"tid={tid}",
    ]
    for extra_key in ("ctt", "sk"):
        val = str(account.get(extra_key) or "").strip()
        if val:
            cookies.append(f"{extra_key}={val}")
    return {
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Content-Type": "application/json",
        "User-Agent": MVAL_APP_UA,
        "GH-HEADER": "1-2-105-160-0",
        "Cache-Control": "no-cache",
        "Cookie": "; ".join(cookies),
    }


def _calc_ptqrtoken(qrsig: str) -> int:
    token = 0
    for ch in qrsig:
        token += (token << 5) + ord(ch)
    return token & 2147483647


def _parse_ptui_callback(text: str) -> dict[str, str] | None:
    m = re.search(r"ptuiCB\('([^']*)','([^']*)','([^']*)','([^']*)','([^']*)'", text or "")
    if not m:
        return None
    return {
        "code": m.group(1),
        "redirect_url": m.group(3).replace("\\/", "/").replace("\\x26", "&"),
        "message": m.group(5),
    }


def _extract_jsver(html_text: str) -> str:
    for pat in (
        r"/monorepo/([0-9A-Za-z]+)/ptlogin/js/login_10\.js",
        r"/monorepo/([0-9A-Za-z]+)/ptlogin/js/",
        r"https://qq-web\.cdn-go\.cn/monorepo/([0-9A-Za-z]+)",
    ):
        m = re.search(pat, html_text or "")
        if m:
            return m.group(1)
    return "28d22679"


def _get_session_cookie(sess: aiohttp.ClientSession, name: str, domain_hint: str = "") -> str:
    for morsel in sess.cookie_jar:
        if morsel.key == name and morsel.value:
            dom = str(morsel.get("domain") or "")
            if not domain_hint or domain_hint in dom or not dom:
                return str(morsel.value)
    return ""


def _build_pt_openlogin_data(login_url: str, idt: str) -> str:
    q = parse_qs(urlparse(login_url).query, keep_blank_values=True)

    def gp(k: str, d: str = "") -> str:
        return (q.get(k, []) or [d])[0]

    items = [
        ("which", ""), ("refer_cgi", gp("refer_cgi", "m_authorize")),
        ("response_type", gp("response_type", "token")), ("client_id", gp("client_id", PTQR_THIRD_AID)),
        ("state", ""), ("display", ""), ("openapi", "1011"), ("switch", gp("switch", "1")),
        ("src", "1"), ("sdkv", gp("sdkv", "3.5.17.lite")), ("sdkp", gp("sdkp", "a")),
        ("tid", idt), ("pf", gp("pf", "openmobile_android")), ("need_pay", "0"),
        ("browser", "0"), ("browser_error", ""), ("serial", ""), ("token_key", ""),
        ("redirect_uri", gp("redirect_uri", "auth://tauth.qq.com/")),
        ("sign", gp("sign", "")), ("time", gp("time", "")), ("status_version", ""),
        ("status_os", gp("status_os", "12")), ("status_machine", gp("status_machine", "")),
        ("page_type", "1"), ("has_auth", "1"), ("update_auth", "1"),
        ("auth_time", str(int(time.time() * 1000))), ("loginfrom", ""),
        ("h5sig", gp("h5sig", "")), ("loginty", gp("loginty", "6")),
    ]
    return urlencode(items)


def _extract_login_data_from_url(raw_url: str) -> dict[str, Any]:
    def norm(u: str) -> str:
        return (u or "").replace("\\/", "/").replace("\\x26", "&").strip()

    def parse_part(raw: str) -> dict[str, str]:
        out: dict[str, str] = {}
        if raw:
            for k, v in parse_qs(raw.replace("#&", "&").lstrip("&"), keep_blank_values=True).items():
                if v:
                    out[k] = v[0]
        return out

    merged: dict[str, str] = {}
    visited: set[str] = set()
    queue = [norm(raw_url)]
    while queue:
        cand = queue.pop(0)
        if not cand or cand in visited:
            continue
        visited.add(cand)
        dec = cand
        for _ in range(3):
            nxt = unquote(dec)
            if nxt == dec:
                break
            dec = nxt
        pu = urlparse(dec)
        params: dict[str, str] = {}
        for part in (pu.query, pu.fragment):
            params.update(parse_part(part))
        if not params and ("openid=" in dec or "access_token=" in dec):
            params.update(parse_part(dec))
        for k, v in params.items():
            if v and k not in merged:
                merged[k] = v
        for nk in ("u1", "url", "redirect_uri", "redirect_url", "s_url", "jump_url", "target_url"):
            nv = params.get(nk, "")
            if nv and nv not in visited:
                queue.append(norm(nv))
    return {
        "openid": merged.get("openid", ""),
        "access_token": merged.get("access_token", ""),
        "redirect_uri_key": merged.get("redirect_uri_key", ""),
        "full_params": merged,
    }


def _extract_auth_url_from_body(body: str) -> str:
    text = (body or "").replace("\\/", "/").replace("\\x26", "&")
    cb = re.search(r"_Callback\s*\(\s*(\{.*?\})\s*\)\s*;?\s*$", text, re.DOTALL)
    if cb:
        with suppress(Exception):
            u = str(json.loads(cb.group(1)).get("url") or "")
            if u.startswith("auth://"):
                return u
    m = re.search(r"(auth://tauth\.qq\.com/[^\s\"'<>]+)", text)
    return m.group(1) if m else ""


def _extract_url_from_body(body: str) -> str:
    text = (body or "").replace("\\/", "/").replace("\\x26", "&")
    for pat in (
        r"ptuiCB\('[^']*','[^']*','([^']+)'",
        r"location\.href\s*=\s*['\"]([^'\"]+)['\"]",
        r"(auth://tauth\.qq\.com/[^\s\"'<>]+)",
        r"(https?://[^\s\"'<>]*check_sig[^\s\"'<>]*)",
    ):
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return ""


async def start_mval_qr_login(user_id: str) -> MvalQRSession:
    """Create a pure-aiohttp Mobile QQ Connect QR session for 掌上无畏契约 App."""
    sess = aiohttp.ClientSession(
        cookie_jar=aiohttp.CookieJar(unsafe=True),
        timeout=aiohttp.ClientTimeout(total=18.0),
    )
    try:
        x_headers = {
            "User-Agent": QQ_OAUTH_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Referer": "https://openmobile.qq.com/",
            "X-Requested-With": "com.tencent.apps.valorant",
        }
        async with sess.get(PTQR_LOGIN_URL_TEMPLATE, headers=x_headers) as resp:
            if resp.status != 200:
                raise MvalError(f"初始化掌瓦登录页失败 (HTTP {resp.status})")
            xhtml = await resp.text(errors="replace")

        login_sig = _get_session_cookie(sess, "pt_login_sig", "ptlogin2.qq.com")
        idt = _get_session_cookie(sess, "idt", "ptlogin2.qq.com")
        jsver = _extract_jsver(xhtml)
        aegis = _get_session_cookie(sess, "__aegis_uid", "ptlogin2.qq.com")
        pt_open_data = _build_pt_openlogin_data(PTQR_LOGIN_URL_TEMPLATE, idt)

        qr_params = {
            "s": "8", "e": "0", "appid": PTQR_AID, "type": "0",
            "t": str(random.random()), "u1": PTQR_U1_URL,
            "daid": PTQR_DAID, "pt_3rd_aid": PTQR_THIRD_AID,
        }
        qr_headers = {
            "User-Agent": QQ_OAUTH_UA,
            "Referer": PTQR_LOGIN_URL_TEMPLATE,
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            "X-Requested-With": "com.tencent.apps.valorant",
        }
        async with sess.get(PTQR_SHOW_URL, params=qr_params, headers=qr_headers) as qresp:
            if qresp.status != 200:
                raise MvalError(f"获取掌瓦二维码失败 (HTTP {qresp.status})")
            qr_png = await qresp.read()
        if not qr_png:
            raise MvalError("掌瓦二维码图片为空")
        qrsig = _get_session_cookie(sess, "qrsig")
        if not qrsig:
            raise MvalError("未获取到掌瓦二维码签名 qrsig")
        return MvalQRSession(
            user_id=str(user_id), qr_png=qr_png, session=sess,
            ptqrtoken=_calc_ptqrtoken(qrsig), login_sig=login_sig,
            login_url=PTQR_LOGIN_URL_TEMPLATE, u1_url=PTQR_U1_URL,
            pt_openlogin_data=pt_open_data, aegis_uid=aegis, jsver=jsver,
        )
    except BaseException as exc:
        await sess.close()
        if isinstance(exc, MvalError):
            raise
        raise MvalError(f"初始化掌瓦二维码异常：{exc}") from exc


async def _resolve_qq_oauth_tokens(
    sess: aiohttp.ClientSession,
    success_url: str,
    referer_url: str,
) -> dict[str, Any]:
    login_data = _extract_login_data_from_url(success_url)
    if login_data.get("openid") and login_data.get("access_token"):
        return login_data

    hop_headers = {
        "User-Agent": QQ_OAUTH_UA,
        "Accept": "*/*",
        "Referer": referer_url or "https://openmobile.qq.com/",
    }
    cur_url = (success_url or "").replace("\\/", "/").replace("\\x26", "&").strip()
    for _ in range(4):
        if not cur_url.startswith(("http://", "https://")):
            break
        try:
            async with sess.get(cur_url, headers=hop_headers, allow_redirects=False) as resp:
                loc = (resp.headers.get("Location") or "").strip()
                txt = await resp.text(errors="replace")
        except (aiohttp.ClientError, asyncio.TimeoutError):
            break
        nxt = urljoin(cur_url, loc) if loc else _extract_url_from_body(txt)
        if not nxt or nxt == cur_url:
            break
        extra = _extract_login_data_from_url(nxt)
        full_m = dict(login_data.get("full_params") or {})
        full_m.update(extra.get("full_params") or {})
        for k in ("openid", "access_token", "redirect_uri_key"):
            if not login_data.get(k) and extra.get(k):
                login_data[k] = extra[k]
        login_data["full_params"] = full_m
        if login_data.get("openid") and login_data.get("access_token"):
            return login_data
        cur_url = nxt

    cands: list[str] = []
    full_p = login_data.get("full_params") or {}
    for k in ("redirect_uri_key", "keystr", "key", "uikey", "superkey", "supertoken"):
        v = str(full_p.get(k) or "").strip()
        if v and v not in cands:
            cands.append(v)
        cv = _get_session_cookie(sess, k)
        if cv and cv not in cands:
            cands.append(cv)

    r_headers = {"User-Agent": QQ_OAUTH_UA, "Accept": "*/*", "Referer": "https://imgcache.qq.com/"}
    for keystr in cands:
        with suppress(aiohttp.ClientError, asyncio.TimeoutError):
            async with sess.get(OPENMOBILE_REDIRECT_URL, params={"keystr": keystr}, headers=r_headers, allow_redirects=False) as r:
                if r.status != 200:
                    continue
                auth_url = _extract_auth_url_from_body(await r.text(errors="replace"))
                if not auth_url:
                    continue
                ad = _extract_login_data_from_url(auth_url)
                for k in ("openid", "access_token"):
                    if not login_data.get(k) and ad.get(k):
                        login_data[k] = ad[k]
                if login_data.get("openid") and login_data.get("access_token"):
                    return login_data
    return login_data


async def _exchange_mval_credentials(openid: str, access_token: str) -> dict[str, Any]:
    headers = {
        "Cookie": "clientType=9; openid=null; access_token=null;",
        "User-Agent": MVAL_APP_UA,
        "Content-Type": "application/json",
        "GH-HEADER": "1-2-105-160-0",
    }
    body = {
        "clienttype": 9,
        "config_params": {"client_dev_name": "23117RK66C", "lang_type": 0},
        "login_info": {
            "appid": int(PTQR_THIRD_AID),
            "openid": openid,
            "qq_info_type": 5,
            "sig": access_token,
            "uin": 0,
        },
        "mappid": 10200,
        "mcode": MVAL_MCODE,
        "source_game_zone": "agame",
        "game_zone": "agame",
    }
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=18.0)) as cli:
        async with cli.post(MVAL_API_BASE + MVAL_LOGIN_PATH, headers=headers, json=body) as resp:
            if resp.status != 200:
                raise MvalError(f"兑换掌瓦凭证 HTTP {resp.status}")
            payload = await resp.json(content_type=None)
            resp_cookies = {k: str(m.value) for k, m in resp.cookies.items() if m.value}
    if not isinstance(payload, dict):
        raise MvalError("掌瓦登录返回格式异常")
    code = _mval_code(payload)
    if code != 0:
        raise MvalError(f"兑换掌瓦凭证失败：{_mval_msg(payload) or code}", code=code)
    data_obj = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    info = data_obj.get("login_info") if isinstance(data_obj.get("login_info"), dict) else data_obj
    user_id = str(info.get("user_id") or info.get("userId") or "")
    tid = str(resp_cookies.get("tid") or info.get("wt") or info.get("tid") or "")
    ct = str(info.get("ct") or "")
    ctt = str(resp_cookies.get("ctt") or info.get("ctt") or "")
    sk = str(resp_cookies.get("sk") or info.get("sk") or "")
    uin = info.get("uin") or 0
    span = int(float(info.get("refresh_wt_span") or 1800))
    if not user_id or not (tid or ct):
        raise MvalError("掌瓦登录返回缺少 userId 或票据")
    now = int(time.time())
    return {
        "userId": user_id, "tid": tid, "ct": ct, "ctt": ctt, "sk": sk,
        "openid": openid, "uin": uin, "acctype": "qc", "access_token": access_token,
        "refresh_wt_span": span, "auth_refreshed_at": now,
        "next_refresh_at": now + max(300, int(span * 0.65)),
        "needs_relogin": False, "last_auth_error": "",
    }


async def wait_mval_qr_login(
    qr_sess: MvalQRSession,
    *,
    timeout_seconds: float = 110.0,
    poll_interval_seconds: float = 2.0,
) -> dict[str, Any]:
    poll_headers = {
        "User-Agent": QQ_OAUTH_UA,
        "Referer": qr_sess.login_url,
        "Accept": "*/*",
        "X-Requested-With": "com.tencent.apps.valorant",
    }
    deadline = time.monotonic() + timeout_seconds
    try:
        while time.monotonic() < deadline:
            params: dict[str, str] = {
                "u1": qr_sess.u1_url, "from_ui": "1", "type": "1",
                "ptlang": qr_sess.ptlang, "ptqrtoken": str(qr_sess.ptqrtoken),
                "daid": PTQR_DAID, "aid": PTQR_AID, "pt_3rd_aid": PTQR_THIRD_AID,
                "pt_openlogin_data": qr_sess.pt_openlogin_data, "device": "2",
                "ptopt": "1", "pt_uistyle": qr_sess.pt_uistyle,
                "jsver": qr_sess.jsver, "r": str(random.random()),
            }
            if qr_sess.login_sig:
                params["login_sig"] = qr_sess.login_sig
            if qr_sess.aegis_uid:
                params["aegis_uid"] = qr_sess.aegis_uid
            cb = None
            with suppress(aiohttp.ClientError, asyncio.TimeoutError):
                async with qr_sess.session.get(PTQR_LOGIN_URL, params=params, headers=poll_headers) as resp:
                    cb = _parse_ptui_callback(await resp.text(errors="replace"))
            if cb:
                if cb["code"] == "0":
                    toks = await _resolve_qq_oauth_tokens(qr_sess.session, cb["redirect_url"], qr_sess.login_url)
                    oid, atok = str(toks.get("openid") or ""), str(toks.get("access_token") or "")
                    if not oid or not atok:
                        raise MvalError("扫码成功但未能提取 openid/access_token，请重试")
                    return await _exchange_mval_credentials(oid, atok)
                if cb["code"] == "65":
                    raise MvalError("掌瓦二维码已失效，请重新发送 /瓦登录")
                if cb["code"] == "68":
                    raise MvalError("你已取消扫码授权")
            await asyncio.sleep(poll_interval_seconds)
        raise MvalError("扫码超时（110 秒内未确认），请重新发送 /瓦登录")
    finally:
        await qr_sess.close()


async def _mval_auth_post(
    sess: aiohttp.ClientSession,
    path: str,
    account: dict[str, Any],
    body: dict[str, Any],
    *,
    cookie_variant: str = "default",
) -> tuple[dict[str, Any], dict[str, str], int]:
    async with sess.post(
        MVAL_API_BASE + path,
        headers=build_mval_headers(account, cookie_variant=cookie_variant),
        json=body,
        timeout=aiohttp.ClientTimeout(total=15.0),
    ) as resp:
        cookies = {k: str(m.value) for k, m in resp.cookies.items() if m.value}
        try:
            payload = await resp.json(content_type=None)
            if not isinstance(payload, dict):
                payload = {"result": -1, "msg": "non-object json"}
        except ValueError:
            payload = {"result": -1, "msg": f"HTTP {resp.status}"}
        return payload, cookies, resp.status


async def refresh_mval_account(
    store: JsonCredentialStore,
    user_id: str,
    sess: aiohttp.ClientSession,
    *,
    force: bool = False,
) -> bool:
    acct = store.get(user_id)
    if not has_mval_credentials(acct):
        return False
    assert acct is not None
    now = int(time.time())
    if not force and acct.get("needs_relogin"):
        return False
    if not force and int(float(acct.get("next_refresh_at") or 0)) > now:
        return True
    old_ct = str(acct.get("ct") or "").strip()
    if not old_ct:
        return False
    try:
        r_body = {
            "config_params": {"lang_type": 0}, "ct": old_ct, "local_is_new_user": 0,
            "user_id": str(acct.get("userId") or ""), "source_game_zone": "agame", "game_zone": "agame",
        }
        payload, cookies, status = await _mval_auth_post(sess, "/go/auth/refresh_client_ticket", acct, r_body)
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        info = data.get("ct_info") if isinstance(data.get("ct_info"), dict) else data
        new_ct = str(info.get("ct") or "").strip()
        new_tid = str(cookies.get("tid") or info.get("wt") or info.get("tid") or "").strip()
        if status != 200 or _mval_code(payload) != 0 or not new_ct or not new_tid:
            store.put(user_id, {"needs_relogin": _is_mval_auth_invalid(payload, status), "last_auth_error": _mval_msg(payload)})
            return False
        cand = {**acct, "ct": new_ct, "tid": new_tid}
        tp, tc, ts = await _mval_auth_post(sess, "/go/auth/get_client_tmp_ticket", cand, {"config_params": {"lang_type": 0}, "ct": new_ct})
        if ts == 200 and _mval_code(tp) == 0:
            td = tp.get("data") if isinstance(tp.get("data"), dict) else {}
            for k in ("ctt", "sk"):
                v = str(tc.get(k) or td.get(k) or "").strip()
                if v:
                    cand[k] = v
        span = int(float(info.get("refresh_wt_span") or acct.get("refresh_wt_span") or 1800))
        cand.update({"refresh_wt_span": span, "auth_refreshed_at": now, "next_refresh_at": now + max(300, int(span * 0.65)), "needs_relogin": False, "last_auth_error": ""})
        store.put(user_id, cand)
        return True
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        logger.debug(f"esports_poster: mval refresh network error ({exc})")
        return False


def _next_shop_countdown_text(now_dt: datetime | None = None) -> str:
    cur = (now_dt or datetime.now(CST)).astimezone(CST)
    target = cur.replace(hour=8, minute=0, second=0, microsecond=0)
    if cur >= target:
        target += timedelta(days=1)
    rem = max(60, int((target - cur).total_seconds()))
    hours, rem = divmod(rem, 3600)
    return f"{hours}小时{rem // 60:02d}分"



class MvalClient:
    """Async aiohttp client for 掌上无畏契约 App (career ledger, daily store & 10-player scoreboards)."""

    def __init__(self, store: JsonCredentialStore, *, session: aiohttp.ClientSession | None = None) -> None:
        self.store = store
        self._external_session = session is not None
        self._session = session

    def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
            self._external_session = False
        return self._session

    async def close(self) -> None:
        if not self._external_session and self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None

    def has_active_session(self, user_id: str) -> bool:
        acct = self.store.get(user_id)
        return bool(has_mval_credentials(acct) and acct and not acct.get("needs_relogin"))

    async def _post(self, user_id: str, path: str, body: dict[str, Any] | None = None, *, cookie_variant: str = "real_token") -> Any:
        acct = self.store.get(user_id)
        if not has_mval_credentials(acct):
            raise MvalError("你尚未登录掌上无畏契约，请发送 /瓦登录 扫码授权", auth_invalid=True)
        assert acct is not None
        sess = self._get_session()
        if acct.get("needs_relogin") and acct.get("ct"):
            await refresh_mval_account(self.store, user_id, sess, force=True)
            acct = self.store.get(user_id) or acct
        if acct.get("needs_relogin"):
            raise MvalError("掌上无畏契约登录态已过期，请发送 /瓦登录 重新扫码", auth_invalid=True)
        req_body = body if body is not None else {"_t": int(time.time())}
        for attempt in range(2):
            try:
                payload, _, status = await _mval_auth_post(sess, path, acct, req_body, cookie_variant=cookie_variant)
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                raise MvalError(f"掌瓦网络请求异常：{type(exc).__name__}") from exc
            code = _mval_code(payload)
            if status == 200 and code == 0:
                return payload.get("data") if "data" in payload else payload
            if _is_mval_auth_invalid(payload, status) and attempt == 0 and acct.get("ct"):
                if await refresh_mval_account(self.store, user_id, sess, force=True):
                    acct = self.store.get(user_id) or acct
                    continue
            if _is_mval_auth_invalid(payload, status):
                self.store.put(user_id, {"needs_relogin": True, "last_auth_error": _mval_msg(payload) or f"code={code}"})
                raise MvalError("掌上无畏契约登录态已失效，请发送 /瓦登录 重新扫码", auth_invalid=True, code=code)
            raise MvalError(_mval_msg(payload) or f"掌瓦接口异常 (code={code})", code=code)
        raise MvalError("掌瓦请求重试失败")

    async def get_main_role(self, user_id: str) -> MvalRoleInfo:
        data = await self._post(user_id, MVAL_ROLE_PATH, cookie_variant="default")
        root = data if isinstance(data, dict) else {}
        roles = root.get("list") or root.get("roles") or ([] if not (root.get("game_role_id") or root.get("role_id")) else [root])
        if not isinstance(roles, list) or not roles or not isinstance(roles[0], dict):
            raise MvalError("当前账号尚未在掌上无畏契约绑定国服角色")
        r = roles[0]
        info = MvalRoleInfo(
            role_id=str(r.get("game_role_id") or r.get("role_id") or ""),
            role_name=str(r.get("role_name") or r.get("name") or ""),
            tier_text=str(r.get("tier_text") or r.get("tier_name") or "未定级"),
            competitive_tier=int(r.get("competitive_tier") or 0),
            role_level=str(r.get("role_level") or r.get("level") or ""),
            avatar_url=str(r.get("avatar_url") or r.get("avatar") or r.get("head_icon") or ""),
            scene=str(r.get("scene") or r.get("role_scene") or ""),
        )
        self.store.put(user_id, {"role_id": info.role_id, "role_name": info.role_name, "tier_text": info.tier_text})
        return info

    async def get_recent_battles(
        self,
        user_id: str,
        *,
        count: int = 10,
        role: MvalRoleInfo | None = None,
    ) -> tuple[MvalRoleInfo, list[dict[str, Any]]]:
        role_info = role or await self.get_main_role(user_id)
        body = {
            "game_role_id": role_info.role_id,
            "scene": role_info.scene,
            "page_no": 1,
            "page_size": min(20, max(10, count)),
            "_t": int(time.time()),
        }
        data = await self._post(user_id, MVAL_RECORD_LIST_PATH, body, cookie_variant="real_token")
        root = data if isinstance(data, dict) else {}
        rows = root.get("battle_list") or root.get("list") or []
        out = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
        return role_info, out[:count]

    async def get_scoreboard(
        self,
        user_id: str,
        match_id: str,
        *,
        battle_id: str = "",
        scene: str = "",
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"match_id": match_id, "_t": int(time.time())}
        if battle_id:
            body["battle_id"] = battle_id
        if scene:
            body["scene"] = scene
        data = await self._post(user_id, MVAL_SCOREBOARD_PATH, body, cookie_variant="real_token")
        return data if isinstance(data, dict) else {}

    async def get_daily_shop(self, user_id: str) -> MvalShopSnapshot:
        role_info: MvalRoleInfo | None = None
        try:
            role_info = await self.get_main_role(user_id)
        except MvalError as exc:
            if exc.auth_invalid:
                raise
        acct = self.store.get(user_id) or {}
        role_name = (role_info.role_name if role_info else "") or str(acct.get("role_name") or "特工")
        tier_text = (role_info.tier_text if role_info else "") or str(acct.get("tier_text") or "")

        raw = await self._post(user_id, MVAL_SHOP_PATH, cookie_variant="real_token")
        data = raw[0] if isinstance(raw, list) and raw else raw
        root = data if isinstance(data, dict) else {}
        goods_rows = root.get("list") or root.get("daily_list") or []
        night_raw = root.get("night_list") or root.get("bonus_list") or root.get("night_market") or []
        night_rows = (night_raw.get("list") or []) if isinstance(night_raw, dict) else (night_raw if isinstance(night_raw, list) else [])
        sess = self._get_session()

        async def _build_item(row: dict[str, Any], *, night: bool) -> MvalShopItem:
            pic_url = str(row.get("goods_pic") or row.get("pic_url") or row.get("icon") or "")
            bg_url = str(row.get("bg_image") or row.get("bg_url") or "")
            pic_uri, bg_uri = await asyncio.gather(
                fetch_allowlisted_image_data_uri(pic_url, session=sess, timeout_seconds=2.8),
                fetch_allowlisted_image_data_uri(bg_url, session=sess, timeout_seconds=2.8),
            )
            return MvalShopItem(
                goods_id=str(row.get("goods_id") or row.get("id") or ""),
                goods_name=str(row.get("goods_name") or row.get("name") or "武器皮肤"),
                rmb_price=str(row.get("rmb_price") or row.get("discount_rmb") or row.get("price_text") or "--"),
                vp_price=str(row.get("vp_price") or row.get("point_price") or row.get("price") or ""),
                goods_pic=pic_url,
                bg_image=bg_url,
                pic_data_uri=pic_uri or "",
                bg_data_uri=bg_uri or "",
                discount_pct=str(row.get("discount") or row.get("discount_rate") or ""),
                is_night_market=night,
            )

        daily_items = await asyncio.gather(*(_build_item(r, night=False) for r in goods_rows[:8] if isinstance(r, dict)))
        nm_items = await asyncio.gather(*(_build_item(r, night=True) for r in night_rows[:6] if isinstance(r, dict)))
        now_dt = datetime.now(CST)
        return MvalShopSnapshot(
            user_id=str(user_id), role_name=role_name, tier_text=tier_text,
            fetched_at_text=now_dt.strftime("%Y-%m-%d %H:%M"),
            countdown_text=_next_shop_countdown_text(now_dt),
            items=tuple(daily_items), night_market_items=tuple(nm_items),
        )

    async def query_valorant_snapshot(self, user_id: str, *, size: int = 10) -> ValorantSnapshot:
        role, battles = await self.get_recent_battles(user_id, count=size)
        card: MvalSeasonCard | None = None
        if role.role_id:
            with suppress(MvalError):
                raw_c = await self._post(user_id, MVAL_CARD_PATH, {"game_role_id": role.role_id, "scene": role.scene, "_t": int(time.time())})
                if isinstance(raw_c, dict) and isinstance(raw_c.get("card"), dict):
                    co = raw_c["card"]
                    pairs: dict[str, str] = {}
                    for sk in ("left_data", "right_data"):
                        sec = co.get(sk)
                        if isinstance(sec, dict):
                            for it in sec.get("list") or []:
                                if isinstance(it, dict) and it.get("title"):
                                    pairs[str(it["title"])] = str(it.get("content") or "")
                    card = MvalSeasonCard(
                        rank_detail=str((co.get("left_data") or {}).get("title") or ""),
                        kda=next((v for k, v in pairs.items() if "KDA" in k), ""),
                        win_rate=next((v for k, v in pairs.items() if "胜率" in k and "回合" not in k), ""),
                        avg_acs=next((v for k, v in pairs.items() if "ACS" in k), ""),
                        kast=next((v for k, v in pairs.items() if "KAST" in k), ""),
                        hs_pct=next((v for k, v in pairs.items() if "精准" in k), ""),
                    )

        matches: list[ValorantMatch] = []
        wins = losses = draws = tk = td = ta = 0
        acs_vals: list[float] = []
        rank_disp = (card.rank_detail if card and card.rank_detail else "") or role.tier_text or "未定级"
        for rec in battles:
            rt = str(rec.get("result_title") or "")
            if "胜" in rt:
                res, wins = "胜利", wins + 1
            elif "败" in rt or "负" in rt:
                res, losses = "失败", losses + 1
            else:
                res, draws = "平局", draws + 1
            kp = str(rec.get("kda") or "0/0/0").split("/")
            k = int(kp[0]) if len(kp) >= 1 and kp[0].isdigit() else 0
            d = int(kp[1]) if len(kp) >= 2 and kp[1].isdigit() else 0
            a = int(kp[2]) if len(kp) >= 3 and kp[2].isdigit() else 0
            tk, td, ta = tk + k, td + d, ta + a
            av = float(rec.get("score_avg") or 0)
            if av > 0:
                acs_vals.append(av)
            um = rec.get("used_map") if isinstance(rec.get("used_map"), dict) else {}
            mcn = str(um.get("name") or "") or str(rec.get("content") or "").split("|")[-1].strip() or "未知地图"
            rw, rf = rec.get("round_won"), rec.get("round_fail")
            sc_str = f"{rw}:{rf}" if rw is not None and rf is not None else "--"
            sl = rec.get("score_level") if isinstance(rec.get("score_level"), dict) else {}
            lb = str(sl.get("level") or "")
            matches.append(
                ValorantMatch(
                    agent=str(rec.get("hero_name") or "未知"), result=res, score=sc_str,
                    kda=f"{k}/{d}/{a}", acs=f"{av:.0f}" if av > 0 else "--",
                    map_name=mcn, rank=role.tier_text or rank_disp,
                    rr_change=str(rec.get("game_mode") or "对局"),
                    ended_at=str(rec.get("time") or ""), duration="",
                    highlight=f"评分 {lb}" if lb in {"S", "SS", "SSS"} else "",
                )
            )
        tot = len(matches)
        rec_line = f"{wins}胜 {losses}负" + (f" {draws}平" if draws else "")
        wr_str = (card.win_rate if card and card.win_rate else (f"{wins / tot * 100:.0f}%" if tot else "--"))
        kda_s = f"{tk / tot:.1f}/{td / tot:.1f}/{ta / tot:.1f}" if tot else "--"
        acs_s = (card.avg_acs if card and card.avg_acs else (f"{sum(acs_vals) / len(acs_vals):.0f}" if acs_vals else "--"))
        rr_sum = f"爆头 {card.hs_pct}" if (card and card.hs_pct) else "掌瓦实时数据"
        return ValorantSnapshot(
            riot_id=role.role_name, rank=rank_disp, record=rec_line, win_rate=wr_str,
            kda=kda_s, acs=acs_s, rr_change=rr_sum, source_updated_at="掌上无畏契约直连",
            fetched_at=datetime.now(CST).strftime("%Y-%m-%d %H:%M"), matches=tuple(matches),
        )

    @staticmethod
    def build_match_snapshot(
        scoreboard_data: dict[str, Any],
        raw_battle: dict[str, Any],
        *,
        group_members_by_riot_key: dict[str, tuple[str, str]],
    ) -> RiotCnMatchSnapshot:
        def _norm(s: str) -> str:
            return unicodedata.normalize("NFKC", s or "").strip().casefold()

        board = scoreboard_data.get("scoreboard")
        if not isinstance(board, list):
            board = []
        raw_mid = str(raw_battle.get("match_id") or raw_battle.get("matchId") or "").strip()
        raw_bid = str(raw_battle.get("battle_id") or raw_battle.get("battleId") or "").strip()
        match_id = raw_mid or raw_bid or "VAL-MATCH"
        dedup_ids = tuple(dict.fromkeys(x for x in (raw_mid, raw_bid) if x))
        ts = int(float(raw_battle.get("ts") or time.time()))
        res_title = str(raw_battle.get("result_title") or "")
        me_team = "Blue"
        for p in board:
            if isinstance(p, dict) and int(p.get("is_me") or 0) == 1:
                me_team = str(p.get("team") or "Blue")
                break
        me_num = 1 if me_team.lower() != "red" else 2
        rw, rf = int(raw_battle.get("round_won") or 0), int(raw_battle.get("round_fail") or 0)
        t1_sc, t2_sc = (rw, rf) if me_num == 1 else (rf, rw)
        win_team = me_num if "胜" in res_title else ((3 - me_num) if ("败" in res_title or "负" in res_title) else 0)

        rows: list[RiotCnPlayerRow] = []
        tracked_ids: list[str] = []
        for idx, p in enumerate(board):
            if not isinstance(p, dict):
                continue
            uname = str(p.get("user_name") or "").strip()
            pid = str(p.get("role_id") or uname or f"p{idx}")
            t_num = 1 if str(p.get("team") or "Blue").lower() != "red" else 2
            ag_obj = p.get("used_agent") if isinstance(p.get("used_agent"), dict) else {}
            agent = str(ag_obj.get("name") or "未知")
            k, d, a = int(p.get("kill") or 0), int(p.get("death") or 0), int(p.get("assist") or 0)
            if k == 0 and d == 0 and a == 0 and p.get("kda"):
                kp = str(p["kda"]).split("/")
                if len(kp) >= 3:
                    k = int(kp[0]) if kp[0].isdigit() else 0
                    d = int(kp[1]) if kp[1].isdigit() else 0
                    a = int(kp[2]) if kp[2].isdigit() else 0
            acs = str(p.get("score_avg") or "0")
            fk = int(p.get("first_kill_count") or 0)
            hs = str(p.get("head_shots_rate") or "")
            sec_val = f"{fk} ({hs})" if hs else str(fk)
            badges: list[str] = []
            if int(p.get("ace") or 0) > 0:
                badges.append("ACE")
            if int(p.get("clutch") or 0) > 0:
                badges.append(f"残局×{int(p['clutch'])}")
            sl = p.get("score_level") if isinstance(p.get("score_level"), dict) else {}
            if sl.get("level") in {"S", "SS", "SSS"}:
                badges.append(f"{sl['level']}评")
            hit = group_members_by_riot_key.get(_norm(uname))
            is_mem = hit is not None or int(p.get("is_me") or 0) == 1
            uid, m_lbl = hit if hit is not None else ("", uname.split("#", 1)[0] if is_mem else "")
            if is_mem:
                tracked_ids.append(pid)
            rows.append(
                RiotCnPlayerRow(
                    player_id=pid, name=uname or f"玩家{idx + 1}", team=t_num, hero=agent,
                    kills=k, deaths=d, assists=a, primary_metric_label="ACS", primary_metric_value=acs,
                    secondary_metric_label="首杀", secondary_metric_value=sec_val,
                    tertiary_label="段位", tertiary_value=str(p.get("tier_name") or "未定级"),
                    badges=tuple(badges), is_group_member=is_mem, user_id=uid, member_label=m_lbl,
                    won=None if win_team == 0 else (t_num == win_team),
                    hero_icon_url=str(ag_obj.get("icon") or ag_obj.get("avatar") or ""),
                )
            )
        rows.sort(key=lambda r: (r.team, -float(r.primary_metric_value or 0)))
        um = raw_battle.get("used_map") if isinstance(raw_battle.get("used_map"), dict) else {}
        map_cn = str(um.get("name") or "") or str(raw_battle.get("content") or "").split("|")[-1].strip() or "未知地图"
        is_rm = 0 < (t1_sc + t2_sc) <= 2
        return RiotCnMatchSnapshot(
            game="valorant", match_id=match_id, mode=str(raw_battle.get("game_mode") or "竞技模式"),
            map_name=map_cn, area_name="国服(掌瓦)", ended_at_ts=ts,
            ended_at_text=datetime.fromtimestamp(ts, CST).strftime("%Y-%m-%d %H:%M"),
            duration_text="--", team1_name="蓝方", team1_score=str(t1_sc),
            team2_name="红方", team2_score=str(t2_sc), winning_team=win_team,
            players=tuple(rows), tracked_ids=tuple(tracked_ids),
            extra_note="提前重开" if is_rm else "", is_remake=is_rm, dedup_ids=dedup_ids,
        )
