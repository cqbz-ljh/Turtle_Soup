# 海龟汤

由 TrueFalse 创建的多人海龟汤推理游戏。房主创建房间并选择题目，AI 仅根据完整汤底主持推理，玩家可实时提问、聊天和提交故事还原。

## 功能

- 多人房间与 Socket.IO 有序问题队列，确保所有人看到相同的 AI 裁定顺序
- OpenAI 兼容 API 主持，支持服务器预设和用户自定义 API
- 故事广场、在线创作、JSON 上传与已发布题库
- 漫画分镜式 AI 裁定、独立玩家群聊、在线成员、个人推理笔记和故事还原
- 管理后台：房间、题库、默认 API 与公告管理
- 桌面与移动端布局

## 快速开始

### 1. 安装依赖

需要 Python 3.10 或更高版本。

```powershell
cd Turtle_Soup
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

在 Linux 或 macOS 上：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 配置 `config.json`

`config.json` 已加入 `.gitignore`，不会被提交到版本库。首次部署请复制 `config.example.json` 为 `config.json` 并按需填写。以下是安全的结构：

```json
{
  "preset": "",
  "admin": {
    "username": "admin",
    "password_hash": "管理员密码的 SHA-256 哈希"
  },
  "plaza_password_hash": "广场发布口令的 SHA-256 哈希（留空则禁止发布故事）",
  "story_counter": 71,
  "options": {
    "models": ["你的模型名称"],
    "base_urls": ["https://api.example.com/v1"],
    "api_keys": ["你的 API Key"]
  },
  "announcements": ""
}
```

默认模式仅使用 `base_urls` 与 `api_keys` 的第一项；模型列表会显示在创建房间的下拉菜单中。

生成管理员密码哈希：

```powershell
py -3.12 -c "import hashlib; print(hashlib.sha256(('haigui_salt_' + '你的管理员密码').encode()).hexdigest())"
```

将命令输出填入 `admin.password_hash`。广场发布口令（故事广场上传、在线创作与编辑共用的统一口令）用同一命令生成后填入 `plaza_password_hash`，也可以在管理后台的“广场发布口令”中直接设置。

在生产环境中还应设置固定的会话密钥（未设置时每次重启会随机生成，所有登录态失效）：

```powershell
$env:FLASK_SECRET_KEY = "使用密码管理器生成的随机长字符串"
```

也可以在同目录创建 `.env` 文件（已被 `.gitignore` 忽略）：

```text
FLASK_SECRET_KEY=使用密码管理器生成的随机长字符串
SESSION_COOKIE_SECURE=1
TRUST_PROXY_HEADERS=1
```

### 3. 启动

```powershell
py -3.12 app.py
```

应用默认监听 `0.0.0.0:5011`：

- 本机访问：[http://127.0.0.1:5011/](http://127.0.0.1:5011/)
- 管理后台：[http://127.0.0.1:5011/admin](http://127.0.0.1:5011/admin)
- 故事广场：[http://127.0.0.1:5011/story_plaza](http://127.0.0.1:5011/story_plaza)

## 使用说明

### 创建与加入房间

1. 在首页创建房间，填写昵称并选择默认 API 或输入自定义 OpenAI 兼容 API。
2. 房主上传题目或从故事广场加载题目。
3. 点击顶部复制按钮，复制六码邀请码，其他玩家在“加入房间”中填入邀请码和昵称。
4. 玩家提交的问题会进入房间队列，AI 依次按海龟汤规则裁定“是”“不是”或“不重要”。
5. AI 的裁定组成公共问答分镜；“我的推理笔记”仅保存在各自浏览器中，可自行编辑或删除。
6. 任意玩家提交还原后，AI 按胜利条件裁定；正确或大致正确会让全房间结案并公开汤底。

房间与聊天记录只存放在内存中。最后一名用户离开 30 秒后，房间会自动删除；服务重启或每日凌晨 3 点清理任务执行后，剩余房间也会清空。

### 服务器预设 API

先配置 `config.json` 的 `admin.password_hash`，重启服务后访问 `/admin` 登录。在“全局配置”中填写模型、代理地址与 API Key 并保存。保存后新建房间选择“默认配置”即可使用服务器 API，用户不会看到该 Key。

请只填写可信任的 HTTPS OpenAI 兼容地址。默认 API 可能产生费用，公网开放前务必设置额度、管理员密码和访问限制。

### 题库

已发布题目保存在 `upload/json/release/`（该目录为运行时数据，不纳入版本库）。每个文件包含广场展示信息与 AI 主持所需的完整汤底：

```json
{
  "name": "题目名称",
  "id": "#00071",
  "surface": "汤面",
  "data": {
    "surface": "汤面",
    "answer": "汤底",
    "victory_condition": "玩家需要还原的核心条件",
    "additional": "可选补充"
  }
}
```

也可以在故事广场在线创作或上传符合页面要求的 JSON，但需要正确的全局发布口令（由管理员在后台设置）。题面公开不代表汤底也应公开，发布前请确认 `answer` 与 `victory_condition` 完整且准确。

### 已导入数据集

历史题库曾从 `TurtleBench-extended-zh`（`nycu-ai113-dl-final-project/TurtleBench-extended-zh`，Apache License 2.0）导入去重故事：按汤面去重、每面只保留一个汤底版本，避免冲突答案。当前发布目录中的题目由管理员维护。

## 让其他人访问

### 同一 Wi-Fi

在其他设备打开本机局域网地址，例如：

```text
http://192.168.x.x:5011/
```

如果无法访问，请在 Windows 防火墙中放行专用网络的 TCP `5011` 入站连接：

```powershell
New-NetFirewallRule -DisplayName "Turtle Soup 5011" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 5011 -Profile Private
```

### 不同网络

不要直接将 `5011` 端口裸露到公网。临时演示可使用 Cloudflare Tunnel：

```powershell
cloudflared tunnel --url http://localhost:5011
```

它会输出一个 HTTPS 地址，关闭命令后地址失效。只与固定朋友联机时，也可使用 Tailscale 等虚拟组网方案。对公网长期部署时，请放在 HTTPS 反向代理之后，并补充身份认证、限流和 API 费用控制。

应用内置了基于 IP 的限流（内存存储）：管理登录 5 次/10 分钟、建房 10 次/分钟、入房 30 次/分钟、广场发布类接口 5 次/分钟，超限返回 429。限流依赖真实客户端 IP：

- 部署在 HTTPS 反向代理（Caddy/nginx/Cloudflare Tunnel）之后时，设置环境变量 `TRUST_PROXY_HEADERS=1` 以启用 `ProxyFix`，否则限流可被伪造的 `X-Forwarded-For` 绕过。
- 启用 HTTPS 后设置 `SESSION_COOKIE_SECURE=1`，让会话 Cookie 仅通过 HTTPS 传输。

## 管理后台

`/admin` 提供以下能力：

- 查看及强制关闭活跃房间
- 浏览、搜索和删除已发布题目
- 更新模型、Base URL、API Key 与首页公告
- 设置故事广场全局发布口令

管理员接口会返回敏感配置，因此必须设置非空管理员密码。API Key 当前保存在本地 `config.json`，应为该文件设置访问权限，并将其排除在公开仓库之外。

## 项目结构

```text
Turtle_Soup/
├── app.py                     # 应用装配、共享状态与启动入口
├── config.json                # 本地配置，可能包含敏感信息（不入库）
├── config.example.json        # 安全配置模板
├── requirements.txt
├── requirements-dev.txt       # 测试依赖（pytest）
├── server/
│   ├── admin_routes.py        # 管理后台、服务器预设与公告接口
│   ├── config_store.py        # 线程安全配置持久化
│   ├── plaza_routes.py        # 故事广场与题目管理接口
│   ├── prompts.py             # AI 主持人提示词构建
│   ├── ratelimit.py           # 全局限流器
│   ├── room_routes.py         # 建房、入房与兼容 HTTP 接口
│   ├── security.py            # 密码、路径与 API 地址校验
│   └── socket_handlers.py     # 问题队列、AI 裁定与在线状态事件
├── static/
│   ├── admin.js               # 管理后台交互
│   ├── main.js                # 房间、判定、笔记与群聊交互
│   ├── story_plaza.js         # 故事广场与直接开局交互
│   └── css/style.css
├── templates/                # 首页、故事广场与管理页面
└── upload/json/
    ├── norelease/            # 待审核题目
    └── release/              # 已发布题目
```

运行测试：

```powershell
pip install -r requirements-dev.txt
python -m pytest tests -q
```

## 注意事项

- API Key 仅应保存在本机或受保护的部署环境；不要截图、粘贴到聊天记录或提交到版本库。
- 服务器重启、每日凌晨清理或房间连续 30 秒无人在线时，当前房间会失效；题库 JSON 不受影响。
- 外网访问前应先测试 AI 配额、管理员登录与 Windows 防火墙规则。
- 旧的轮询式 AI/聊天 HTTP 接口（`/chat`、`/api/send_message` 等）已随重构移除，实时功能全部走 Socket.IO；游戏内 AI 裁定与讨论区不受影响。
- 项目使用 Flask-SocketIO 的 `threading` 模式，不依赖 Eventlet。
