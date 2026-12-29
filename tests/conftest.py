"""Pytest configuration stubbing astrbot.api modules for standalone offline testing."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
from types import ModuleType
from typing import Any


class _StubLogger:
    def info(self, msg: Any, *args: Any, **kwargs: Any) -> None:
        pass

    def warning(self, msg: Any, *args: Any, **kwargs: Any) -> None:
        pass

    def error(self, msg: Any, *args: Any, **kwargs: Any) -> None:
        pass

    def debug(self, msg: Any, *args: Any, **kwargs: Any) -> None:
        pass


_TEST_DATA_ROOT = Path(tempfile.mkdtemp(prefix="esports_poster_test_"))


class StarTools:
    _override_dir: Path | None = None

    @classmethod
    def get_data_dir(cls, plugin_name: str | None = None) -> Path:
        base = cls._override_dir or _TEST_DATA_ROOT
        target = base / (plugin_name or "astrbot_plugin_esports_poster")
        target.mkdir(parents=True, exist_ok=True)
        return target


class Context:
    def __init__(self, provider: Any = None) -> None:
        self._provider = provider
        self.sent_messages: list[tuple[str, Any]] = []

    def get_using_provider(self, umo: str | None = None) -> Any:
        return self._provider

    async def send_message(self, session: str, message_chain: Any) -> bool:
        self.sent_messages.append((session, message_chain))
        return True


class Star:
    def __init__(self, context: Context) -> None:
        self.context = context

    async def html_render(
        self,
        tmpl: str,
        data: dict[str, Any],
        return_url: bool = True,
        options: dict[str, Any] | None = None,
        umo: str | None = None,
    ) -> str:
        return "https://render.astrbot.local/fallback_poster.png"


def register(name: str, author: str, desc: str, version: str, repo: str | None = None):
    def _decorator(cls: Any) -> Any:
        cls._star_meta = {"name": name, "author": author, "desc": desc, "version": version, "repo": repo}
        return cls

    return _decorator


class MessageChain:
    def __init__(self) -> None:
        self.parts: list[tuple[str, str]] = []

    def message(self, text: str) -> MessageChain:
        self.parts.append(("plain", text))
        return self

    def file_image(self, path: str) -> MessageChain:
        self.parts.append(("file_image", path))
        return self

    def url_image(self, url: str) -> MessageChain:
        self.parts.append(("url_image", url))
        return self



class AstrMessageEvent:
    def __init__(
        self,
        message_str: str = "",
        *,
        sender_id: str = "user_1001",
        sender_name: str = "测试玩家",
        group_id: str = "group_2001",
        umo: str = "aiocqhttp:GroupMessage:group_2001",
    ) -> None:
        self.message_str = message_str
        self._sender_id = sender_id
        self._sender_name = sender_name
        self._group_id = group_id
        self.unified_msg_origin = umo

    def get_sender_id(self) -> str:
        return self._sender_id

    def get_sender_name(self) -> str:
        return self._sender_name

    def get_group_id(self) -> str:
        return self._group_id

    def plain_result(self, text: str) -> dict[str, str]:
        return {"type": "plain", "text": text}

    def image_result(self, path_or_url: str) -> dict[str, str]:
        return {"type": "image", "ref": path_or_url}


class _FilterNamespace:
    @staticmethod
    def command(name: str, alias: set[str] | None = None, **kwargs: Any):
        def _dec(fn: Any) -> Any:
            fn._astr_command = {"name": name, "alias": set(alias or ())}
            return fn

        return _dec


def _install_astrbot_stubs() -> None:
    if "astrbot.api" in sys.modules:
        return
    m_astrbot = ModuleType("astrbot")
    m_api = ModuleType("astrbot.api")
    m_star = ModuleType("astrbot.api.star")
    m_event = ModuleType("astrbot.api.event")

    m_api.logger = _StubLogger()
    m_api.AstrBotConfig = dict
    m_star.Context = Context
    m_star.Star = Star
    m_star.StarTools = StarTools
    m_star.register = register
    m_event.AstrMessageEvent = AstrMessageEvent
    m_event.MessageChain = MessageChain
    m_event.filter = _FilterNamespace()

    sys.modules["astrbot"] = m_astrbot
    sys.modules["astrbot.api"] = m_api
    sys.modules["astrbot.api.star"] = m_star
    sys.modules["astrbot.api.event"] = m_event


_install_astrbot_stubs()

REPO_PARENT = str(Path(__file__).resolve().parent.parent.parent)
if REPO_PARENT not in sys.path:
    sys.path.insert(0, REPO_PARENT)
