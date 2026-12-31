<div align="center">

<img src="logo.png" width="112" height="112" alt="astrbot_plugin_esports_poster logo" />

# 极简电竞战报海报 · Esports Poster

**Swiss Minimalist Editorial (`r51`) All-in-One Esports Match & Ledger Posters for AstrBot**

[![AstrBot](https://img.shields.io/badge/AstrBot-%3E%3D4.0.0-0D6B56?style=flat-square)](https://github.com/AstrBotDevs/AstrBot)
[![Python](https://img.shields.io/badge/Python-3.10%2B-18181B?style=flat-square)](https://www.python.org/)
[![Games](https://img.shields.io/badge/Games-CS2%20%7C%20VALORANT%20%7C%20LoL-9E1F28?style=flat-square)](#海报画廊--visual-showcase)
[![License](https://img.shields.io/badge/License-MIT-27272A?style=flat-square)](LICENSE)
[![GitHub Stars](https://img.shields.io/github/stars/rchuanq-byte/astrbot_plugin_esports_poster?style=flat-square&color=B45309&label=GitHub%20Stars)](https://github.com/rchuanq-byte/astrbot_plugin_esports_poster)

**CS2 (5E对战平台免配置直连 / 完美世界竞技平台) · 无畏契约 Valorant (掌瓦扫码 / WeGame) · 英雄联盟 LOL 国服**  
零毛玻璃 · 零霓虹污染 · 100% 离线矢量与 203 枚内置英雄/特工高清头像 · 原生复用 AstrBot 大模型赛后锐评

</div>

> **⭐ 喜欢这套瑞士极简主义 (Swiss Minimalist Editorial) 视觉设计吗？**  
> 如果这款插件让你的群聊战报更清爽耐看，欢迎在 GitHub 右上角点亮一颗 **[⭐ Star](https://github.com/rchuanq-byte/astrbot_plugin_esports_poster)** 支持后续游戏接口维护与版式更新！同时也欢迎搭配体验姊妹插件 👉 **[`rchuanq-byte/astrbot_plugin_group_wrapped`（群聊年度总结与极简日报词云）](https://github.com/rchuanq-byte/astrbot_plugin_group_wrapped)**。

---

## 海报画廊 · Visual Showcase

采用**瑞士国际主义排版美学 (Swiss Minimalist Editorial)**：以哑光黑曜石画布 (`#0D0D0F`) 搭配高饱和**翡翠绿胜利顶栏 (`#0D6B56`)** 与**绯红惜败顶栏 (`#9E1F28`)**，通过 `1px` 极细分割线与等宽表格数字 (`tabular-nums`) 呈现印刷级 5v5 左右同屏数据对比。

### 2×2 胜负同屏战报对比 (CS2 & 无畏契约 5v5 Left-vs-Right)

| 翡翠绿 · 胜利海报 (`#0D6B56`) | 绯红 · 战败海报 (`#9E1F28`) |
| :---: | :---: |
| ![CS2 胜利海报](docs/images/art_r50_cs2_win.png) | ![CS2 战败海报](docs/images/art_r50_cs2_loss.png) |
| **CS2 10人同屏战报**（Rating / ADR / WE / 首杀残局 / AI 卷首锐评） | **CS2 10人同屏惜败海报**（群成员自动左置高亮 · SVP 标记） |
| ![无畏契约 胜利海报](docs/images/art_r51_val_win.png) | ![无畏契约 战败海报](docs/images/art_r51_val_loss.png) |
| **无畏契约 5v5 战报**（30 特工离线头像 · ACS / 首杀爆头 / RR 变化） | **无畏契约 5v5 惜败海报**（职责色标 · 同局群友自动聚合） |

### 英雄联盟 5v5 战报、每日群报与十场战绩账本

| 英雄联盟国服 5v5 左右同屏战报 | CS2 每日群报汇总 (`cs每日群报`) |
| :---: | :---: |
| ![英雄联盟 5v5 战报](docs/images/art_r51_lol_win.png) | ![CS2 每日群报](docs/images/art_r50_daily_digest.png) |
| **173 英雄内置 WebP 头像**（参团率 · 团队伤害占比 · 补刀经济） | **全群今日天梯汇总**（独立对局去重 · 三项荣誉榜 · AI 卷首导语） |
| ![无畏契约十场账本](docs/images/art_r50_val_ledger.png) | ![英雄联盟十场账本](docs/images/art_r50_lol_ledger.png) |
| **无畏契约近期排位账本 (`/瓦战绩`)** | **英雄联盟召唤师战绩账本 (`/lol战绩`)** |


---

## 一键安装与 3 秒即刻体验 · Quick Start

### 方式一：AstrBot WebUI 插件市场一键安装（推荐）

1. 打开 **AstrBot 管理面板 (WebUI)** → 进入左侧 **插件市场 (Plugin Market)**。
2. 搜索 **`astrbot_plugin_esports_poster`** 或 **极简电竞战报海报**，点击 **安装**（或点击右上角「通过链接安装」填入 `https://github.com/rchuanq-byte/astrbot_plugin_esports_poster`）。
3. **无需配置任何 Token 或 API Key**，直接在任意聊天窗口发送：
   ```text
   /战报预览
   /战报预览 val
   /战报预览 lol
   /战报预览 daily
   ```
   3 秒内即可实时渲染全套瑞士极简风高清战报海报！

### 方式二：可选高清离线渲染加速（Playwright）

本插件内置 **双引擎自适应渲染器 (Dual Render Engine)**：
- **默认零额外依赖**：若宿主环境未安装 Playwright，自动无缝调用 AstrBot 内置 `html_render` 接口完成出图。
- **本地 `<1.2s` Retina 2x 离线加速**：若容器或宿主机安装了 `playwright`（或系统自带 Chrome / Edge），插件将以严格离线 CSP 策略在本地直出 2 倍超采样 PNG：
  ```bash
  pip install playwright
  playwright install chromium
  ```

---

## 指令速查表 · Command Reference

| 分类 | 指令（支持别名） | 功能说明 | 是否需要配置 |
| :--- | :--- | :--- | :---: |
| **即刻预览** | `/战报预览 [类型]`<br>别名：`esports_demo` | 实时渲染内置展示海报。可选参数：`cs2` / `cs2_loss` / `val` / `val_loss` / `lol` / `val_ledger` / `lol_ledger` / `daily` / `shop` | **免配置** |
| **帮助菜单** | `/电竞帮助`<br>别名：`战报帮助` | 查看插件完整指令速查与状态提示 | **免配置** |
| **CS2 (5E对战)** | `/5e绑定 <昵称或5E ID>` | 绑定 5E 对战平台公开账号（自动识别重名并解析唯一 domain） | **免配置** |
| **CS2 (5E对战)** | `/5e战绩 [昵称或ID]` | 生成近 10 场 5E 天梯/优先排位瑞士极简战绩账本海报 | **免配置** |
| **CS2 (5E对战)** | `/5e上局 [昵称或ID]` | 生成最新一局 **10 人左右分栏 5v5 战报海报**（含 RWS / ADR / 残局 / AI 锐评） | **免配置** |
| **CS2 (完美世界)** | `/完美绑定 <SteamID64>` | 绑定 17 位数字 `SteamID64`（以 `7656119` 开头） | 选配 `pw_token` |
| **CS2 (完美世界)** | `/完美战绩 [SteamID64]` | 生成完美世界竞技平台赛季生涯海报（Rating / 常用地图胜率 / 主力武器） | 需 `pw_token` |
| **CS2 (完美世界)** | `/完美上局 [SteamID64]` | 生成完美世界最新一局 **10 人左右分栏 5v5 战报海报**（含 WE / 完美分变化 / AI 锐评） | 需 `pw_token` |
| **CS2 (完美世界)** | `/cs每日群报`<br>别名：`完美日报` | 汇总本群全体绑定成员今日完美平台战绩（同局去重 + 荣誉三甲 + AI 卷首语） | 需 `pw_token` |
| **无畏契约** | `/瓦登录`<br>别名：`掌瓦登录` | 生成掌上无畏契约手机 QQ 扫码二维码，扫码后凭证安全持久化并支持 7 天自动续期 | **免配置** |
| **无畏契约** | `/瓦战绩` | 生成无畏契约近 10 场排位瑞士极简账本海报（内置 30 位特工离线高清头像） | 扫码或 Cookie |
| **无畏契约** | `/瓦上局` | 生成无畏契约最新一局 **5v5 左右分栏战报海报**（ACS / 首杀爆头 / 段位 RR / AI 锐评） | 扫码或 Cookie |
| **无畏契约** | `/瓦商店`<br>别名：`掌瓦商店` | 查询掌上无畏契约今日每日商店 4 款刷新皮肤及夜市专属折扣海报 | 掌瓦扫码即可 |
| **英雄联盟** | `/lol绑定 [大区] <召唤师名>` | 绑定英雄联盟国服全部 30 个大区召唤师（支持 `艾欧尼亚`、`电一`、`峡谷` 等简称与 `#编号`） | 需 `wegame_lol_cookie` |
| **英雄联盟** | `/lol战绩 [大区 召唤师名]` | 生成英雄联盟近期对局账本海报（内置 173 位英雄离线 WebP 头像） | 需 `wegame_lol_cookie` |
| **英雄联盟** | `/lol上局 [大区 召唤师名]` | 生成英雄联盟最新一局 **5v5 左右分栏战报海报**（参团率 / 伤害占比 / 补刀经济 / AI 锐评） | 需 `wegame_lol_cookie` |
| **自动播报** | `/开启战报播报` / `/关闭战报播报` | 为当前群聊开启/关闭赛后自动播报（5E / 完美 / 瓦 / LoL 同局群友自动合并去重） | **免配置** |
| **锐评偏好** | `/开启锐评` / `/关闭锐评` | 随时开启或关闭针对你个人的赛后 AI 锐评（尊重每位群成员意愿） | **免配置** |


---

## WebUI 插件配置说明 · Configuration (`_conf_schema.json`)

安装后无需手改任何配置文件，直接在 **AstrBot WebUI → 插件管理 → 极简电竞战报海报 → 配置** 中按需填写即可：

- **`enable_ai_commentary`**（默认 `true`）：**零 Key 赛后 AI 锐评**。直接复用你已在 AstrBot 中配置好的当前对话大模型 (`context.get_using_provider()`)，无需重复申请任何 OpenAI / DeepSeek / Gemini Key。内置严格的反幻觉比分校验器，若模型擅自篡改比分或编造胜负词会自动拦截重写。
- **`enable_auto_broadcast`**（默认 `true`）与 **`broadcast_poll_interval_seconds`**（默认 `90` 秒）：后台定时轮询已执行 `/开启战报播报` 群聊中的绑定玩家最新对局。首次开启时自动标记历史对局为已读，绝不刷屏旧记录；多人双排/五排同局自动合并为单张海报并基于 SQLite 持久化去重。
- **`prefer_local_playwright`**（默认 `true`）与 **`render_scale_factor`**（默认 `2`）：优先调用本地 Playwright + Retina 2x 超采样离线出图，不可用时自动降级至 AstrBot 内置 `html_render`（内置 Jinja2 `{% raw %}` 沙箱保护，杜绝玩家昵称特殊花括号触发模板注入）。
- **`pw_token`** / **`pw_appversion`** / **`pw_my_steam_id`**（选填）：填入完美世界竞技平台 App 请求头中的 `token` 后解锁完美天梯生涯、10 人战报与每日群报。
- **`wegame_lol_cookie`** / **`wegame_val_cookie`**（选填）：填入浏览器登录 `https://www.wegame.com.cn` 后的 `Cookie` 请求头字符串，即可启用国服英雄联盟 30 大区查询与 WeGame 无畏契约 5v5 战报。

---

## 架构亮点 · Architecture Highlights

1. **Swiss Minimalist Editorial (`r51`) 视觉设计语言**  
   摒弃传统游戏插件杂乱的渐变毛玻璃、霓虹描边与外部网页字体依赖。全量采用 `#0D0D0F` 哑光深黑底色、`#0D6B56` 瑞士翡翠绿（胜）与 `#9E1F28` 瑞士绯红（败）高对比信息顶栏、焦点玩家 4 维核心 KPI 横幅，以及左列友方高亮的 5v5 对称计分板。
2. **`527.5 KiB` 离线英雄与特工肖像包 (`assets/riot_avatars/`)**  
   随仓库内置 **173 位英雄联盟全英雄** 与 **30 位无畏契约全特工** 的高压缩 WebP 头像与中英文多别名映射清单 (`manifest.json`)，通过 CSS `DataUriRegistry` 单次注入复用，即使在完全断网或无海外 CDN 的内网容器内也能在毫秒级渲染完整头像，同时支持新赛季英雄安全白名单自动预热缓存。
3. **100% 异步非阻塞与规范化存储 (`AstrBot v4+` 原生标准)**  
   全链路基于 `aiohttp` 异步网络请求（零同步阻塞 I/O），所有 SQLite 绑定关系、自动播报去重账本、掌瓦扫码会话与临时渲染产物统一收纳于 `StarTools.get_data_dir()`，并在插件卸载或重载 (`terminate()`) 时优雅关闭所有 HTTP 连接池、后台任务与浏览器实例。

---

## ✨ 同作者极简美学系列插件 (More Swiss Minimalist Plugins)

同一套 **Swiss Minimalist Editorial** 印刷级视觉体系，拒绝花哨毛玻璃与荧光污染，为你的 AstrBot 群聊打造统一克制的数据海报体验：

| 插件仓库 | 核心定位与功能简介 | 适用场景 |
| :--- | :--- | :--- |
| **[`rchuanq-byte/astrbot_plugin_group_wrapped`](https://github.com/rchuanq-byte/astrbot_plugin_group_wrapped)** | **群聊年度总结与极简日报词云**：一键回溯群聊历史生成跨年年度总结长卷、每日群报、周报默契榜与瑞士排版词云海报 | 活跃水群 / 跨年年度盘点 / 每日群报 / 瑞士词云 |
| **[`rchuanq-byte/astrbot_plugin_esports_poster`](https://github.com/rchuanq-byte/astrbot_plugin_esports_poster)** | **极简电竞战报海报**：支持 CS2（5E 免配置 / 完美世界）、无畏契约 Valorant（掌瓦扫码战绩与每日商店 / WeGame）与英雄联盟 LOL 国服 5v5 战报及零 Key AI 锐评 | 开黑车队 / 天梯战绩 / 每日商店 / 赛后播报 |

---

## English Overview

**`astrbot_plugin_esports_poster`** brings museum-grade **Swiss Minimalist Editorial (`r51`)** post-match scoreboards, 10-match ranked ledgers, daily group digests, and daily weapon store cards for **Counter-Strike 2** (5EPlay zero-token public API & Perfect World Arena), **VALORANT** (Mobile VALORANT QR login & WeGame CN), and **League of Legends** (WeGame CN) to [AstrBot](https://github.com/AstrBotDevs/AstrBot).

- **Instant 0-Config Demo**: Run `/esports_demo` (`/战报预览 [cs2|val|lol|daily|shop]`) immediately after install to render live Retina 2x posters in under 3 seconds.
- **Offline-First Self-Contained Cards**: Bundles 203 WebP portraits (173 LoL champions + 30 VALORANT agents in `527.5 KiB`) under a strict `default-src 'none'; img-src data:` offline Content-Security-Policy.
- **Dual Render Engine**: Renders locally via headless Playwright (`chromium` / `msedge` / `chrome`) in `<1.2s`, seamlessly falling back to AstrBot's built-in `self.html_render(...)` when Playwright is absent.
- **Zero-Key Fact-Checked AI Epigraph**: Reuses AstrBot's active LLM (`context.get_using_provider()`) with deterministic regex fact guards so scores and outcomes are never hallucinated.
- **Sister Plugin**: Pair with [**`rchuanq-byte/astrbot_plugin_group_wrapped`**](https://github.com/rchuanq-byte/astrbot_plugin_group_wrapped) for matching Swiss Minimalist group chat annual wrapped scrolls, daily/weekly digests, and typographic word clouds.

---

## 致谢与开源协议 · Credits & License

- 开源协议：[MIT License](LICENSE) © 2026 [rchuanq-byte](https://github.com/rchuanq-byte)
- 感谢 [AstrBotDevs/AstrBot](https://github.com/AstrBotDevs/AstrBot) 提供优雅现代的多平台插件与原生大模型生态。
- 感谢 `astrbot_plugin_valorant_analysis` 及 AstrBot 社区开发者在无畏契约数据可视化领域的开源探索与启发。
