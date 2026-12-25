# 额度岛 QuotaIsland

> 常驻桌面的模型额度悬浮窗：圆环一眼看清各家模型套餐还剩多少、什么时候重置。冰蓝液态玻璃双主题、类 iOS 灵动岛胶囊收起、插件热插拔、托盘常驻。

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078d4)
![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)

![预览](preview.png)

灵动胶囊（极简显示，高 48px，跟随主题）：

![极简](preview_mini.png) ![深色胶囊](preview_mini_dark.png)

深色主题：

![深色](preview_dark.png)

## 特性

- **灵动胶囊（类 iOS 灵动岛）**：点顶栏「收起」按钮或双击顶栏 → 面板带着弹簧回弹「收」成一颗悬浮胶囊；点一下胶囊再「弹」回完整面板。窗口矩形不动、逐帧 `SetWindowRgn` 改可见形状，无黑边拖影
- **悬停展开**：设置里可开启；鼠标移入胶囊即展开、移出面板即收起，开启时自动隐藏顶栏「收起」按钮，适合当桌面小组件随手瞟一眼
- **双主题 + 液态玻璃**：浅色「冰蓝」/ 深色「深海」，面板与胶囊配色都跟随主题；面板整体透明度 50%–100% 可调
- **圆环额度展示**：多档限额画成同心圆环（5 小时 / 每周 / 每月 一卡看全），显示剩余 %、重置倒计时、套餐/余额明细
- **托盘常驻**：通知区动态圆环图标（弧长 = 最少剩余量，颜色随状态变绿蓝/橙/红），右键菜单：显示/隐藏、灵动胶囊、主题、立即刷新、检查更新、窗口置顶、开机自启、退出；左键单击显示/隐藏
- **插件热插拔**：`providers/` 下一个 `.py` 就是一个厂商适配器，放着即生效、删掉即卸载；**插件目录可自定义**（设置里直接改路径或用「选择…」挑文件夹，留空恢复默认）
- **在线更新**：设置页或托盘菜单检查 GitHub Release；安装版下载安装包静默升级，便携版下载单文件 exe 自动替换；下载后强制校验 GitHub 提供的 SHA-256，通过后重启应用
- **苹果式形变**：展开/收起使用同一条 520ms 轻微过冲弹簧时间线，圆角从胶囊半高平滑过渡到面板 16px（展开不再被 999px 圆角 clamp 成弧形）；动画期间可立即反向切换，配置保存异步防抖，原生 region 不再逐帧重算，收起不保留被裁切的旧面板，展开时旧胶囊内容轻缩放淡出
- **页面切换**：模型编辑、添加额度源、设置页统一使用旧内容淡出、新内容淡入和原生窗口区域弹簧过渡，避免整块 DOM 替换造成闪烁
- **卡片菜单**：三点按钮局部切换编辑/删除菜单，不重绘整页；打开时变为关闭图标，支持再次点击、空白处和 Esc 关闭
- **设置页**：自动刷新频率、主题、透明度、置顶、悬停展开、开机自启、插件管理与目录编辑；自定义冰蓝下拉
- **窗口自我管理**：无边框圆角悬浮窗、不进任务栏/Alt-Tab、悬浮置顶可关、位置记忆、开机自启（写注册表 Run）

## 下载与安装

Windows 10 / 11 x64（依赖系统自带的 WebView2，Win11 自带；Win10 一般已随 Edge 安装）：

- **安装版**：运行 `QuotaIsland-Setup-1.2.1.exe`，按向导安装到当前用户目录（`%LOCALAPPDATA%\Programs\QuotaIsland`，无需管理员）。会创建开始菜单快捷方式，可选桌面图标与开机自启；可在「设置 → 应用」或开始菜单里卸载
- **绿色版**：`QuotaIsland.exe` 单文件，放任意文件夹双击即用（`QuotaIsland-1.2.1-portable-win64.zip`）。首次运行会在 exe 同目录生成 `providers/`、`instances.json` 等，整个文件夹可拷走
- 数据位置：exe 所在目录可写就放旁边；不可写（如装在 `C:\Program Files`）时自动改用 `%APPDATA%\QuotaIsland`

## 使用

1. 启动后点顶栏 `＋` 选厂商、填名称与 API Key（**留空则回退读环境变量**，如 `STEPFUN_API_KEY`）→ 保存即开始读取
2. 卡片右上 `···` 可编辑 / 删除；左下小字是重置时间与倒计时
3. 顶栏「收起」→ 变成灵动胶囊；点胶囊展开；按住顶栏或胶囊可拖动窗口；双击顶栏空白也能收起
4. 托盘图标：单击显示/隐藏，右键出菜单
5. 设置（齿轮）：自动刷新、主题、透明度、置顶、悬停展开、开机自启、插件目录（可改/选择文件夹/留空恢复默认）、重新扫描、打开插件目录、插件模板

环境变量回退顺序：`secrets.json` > 实例 options > 进程环境变量 > 程序目录 `.env` > 用户目录 `~/.env` > 插件字段 default。

数据文件（都在数据目录里）：

| 文件 | 说明 |
| --- | --- |
| `config.json` | 主题 / 透明度 / 位置 / 刷新频率 / 插件目录等 |
| `instances.json` | 已添加的额度源 |
| `secrets.json` | 界面里填写的密钥（**本地明文**，注意保管，已加入 .gitignore） |
| `providers/*.py` | 厂商插件（可增删） |

## 内置插件

| 插件 | 接口 | 内容 |
| --- | --- | --- |
| `stepfun` 阶跃星辰 | `https://api.stepfun.com/step_plan/v1/usage` + `/v1/accounts` | Step Plan 套餐 Credit 剩余 + DeepSeek V4.1 Flash 专属额度 + 账户余额 |
| `opencode-go` | `https://opencode.ai/inference/go/v1/usage` | Go 订阅 5 小时 / 每周 / 每月 三档剩余百分比 |
| `deepseek` | `https://api.deepseek.com/user/balance` | API 账户余额（余额型示例） |

> 接口均为各厂商公开接口，仅本地只读查询，令牌只发往官方域名。
>
> Step Plan 的 DeepSeek V4.1 Flash 有独立的月度上限（套餐月度额度的 10%）。官方接口只返回总套餐额度、不含按模型用量，所以在 StepFun 额度源的编辑页里填一下用户中心显示的「DeepSeek 额度剩余」% 即可显示专属环；留空时只在卡片页脚提示上限。

## 编写插件

复制 `providers/_template.py` 为 `providers/我的厂商.py`，填好常量并实现 `fetch(inst, ctx)`：

```python
ID = "myvendor"            # 唯一 id（文件名建议一致）
NAME = "我的厂商"
DESC = "一句话说明"
BADGE = "我"               # 卡片角标（1-2 字）
COLOR = "#4c7dff"; COLOR2 = "#8b5cf6"
PALETTE = ["#4c7dff", "#22c55e", "#a855f7"]   # 多环时每环颜色
FIELDS = [{"key": "api_key", "label": "API Key", "secret": True, "required": True,
           "env": "MYVENDOR_API_KEY", "placeholder": "留空则读环境变量 MYVENDOR_API_KEY"}]

def fetch(inst, ctx):
    key = ctx.secret("api_key")
    if not key:
        raise RuntimeError("缺少 API Key")
    data = ctx.get("https://api.example.com/usage", key)   # 自动带浏览器 UA
    return {
        "plan": "套餐名",
        "metrics": [{
            "key": "month", "label": "每月", "kind": "quota",
            "remaining": 80, "total": 100, "unit": "次",   # 或直接给 remaining_percent
            "remaining_percent": 80.0,
            "reset_at": 1798646636000,                      # 毫秒时间戳，可省
            "status": "ok",                                 # ok / low / exhausted
            "detail": "补充说明",
        }],
        "footer": [{"level": "info", "text": "账户余额 12.00 元"}],   # info / warn / bad
    }
```

保存后在设置里点「重新扫描」（或下次刷新自动发现）即可在 `＋` 里选用。

## 从源码运行 / 构建

```bash
pip install pywebview pystray Pillow
pythonw app.pyw          # 或双击 start.bat
```

```bash
pip install pyinstaller
build.bat                # 等价于下面这条
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name QuotaIsland --icon assets\icon.ico --version-file version_info.txt ^
  --add-data "ui;ui" --add-data "providers;providers" ^
  --hidden-import pystray._win32 --hidden-import pystray._util ^
  --hidden-import webview.platforms.edgechromium app.pyw
```

安装版用 [Inno Setup 6](https://jrsoftware.org/isdl.php)：

```bash
iscc packaging\installer.iss     # 产出 dist\QuotaIsland-Setup-<版本>.exe
```

## 目录结构

```
app.pyw              窗口 + 托盘接线 + JS 桥（Api）
core/store.py        数据目录 / config / instances / secrets / .env / 插件目录解析
core/loader.py       插件扫描（按 mtime 缓存）
core/engine.py       并发抓取 + 结果归一化
core/net.py          HTTP（统一浏览器 UA 绕 Cloudflare）
core/tray.py         pystray 托盘图标（动态圆环）+ 右键菜单
providers/           厂商插件（热插拔；_ 开头不加载；_template.py 模板）
ui/                  index.html + style.css + app.js + mock.js（纯静态）
assets/icon.ico      应用图标
packaging/installer.iss  Inno Setup 安装脚本
version_info.txt     exe 版本资源
build.bat / start.bat
```

## 说明

- opencode.ai 走 Cloudflare，请求必须带浏览器 UA（`core/net.py` 已统一处理）
- 调试：`python app.pyw --debug` 开 DevTools；`UW_CDP_PORT=9333` 开 WebView2 远程调试端口；纯界面调试用浏览器打开 `ui/index.html?mock=1`
- 密钥仅保存在本地 `secrets.json`（界面表单输入时也不回显已存密钥），请勿把数据文件提交进仓库

## License

[MIT](LICENSE)
