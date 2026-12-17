# D2R 国服查价器：技术交接

交接日期：2026-12-15  
当前版本：0.1.37  
项目目录：`D:\Codex Project\d2r-price-desktop`  
当前分支：`main`  
当前可运行测试：539 项全部通过

---

## 1. 接手前必须知道的事

### 1.1 当前工作区才是事实来源

Git `HEAD` 是 `b8476f3`，并不包含当前完整状态。接手时工作区有：

- 44 个已跟踪文件存在未提交修改；
- 原有 6 个未跟踪源码/测试文件，另加 `docs\HANDOFF_TECHNICAL.md` 和
  `docs\gameplay-and-pricing-algorithm-reference.md`；
- 当前版本已经是 0.1.37；
- 仓库没有配置远端。

不要执行 `git reset --hard`、`git checkout -- .`、`git clean` 或直接按 `HEAD` 重建。
新 provider 应先审阅 `git status` 和 `git diff`，再把当前状态提交为一个明确的交接基线。
提交前尤其确认这些未跟踪文件必须保留：

```text
base_search_terms.py
dd373_white_filters.py
ocr_query_apply.py
test_base_search_terms.py
test_ocr_query_apply.py
test_realm_routing.py
```

### 1.2 交付物

当前便携版：

```text
dist\D2RPriceDesktop-0.1.37-portable-x64.zip
dist\D2RPriceDesktop-0.1.37-portable-x64.zip.sha256
```

SHA-256：

```text
84d65a3dda731a072470f7492d8a2c29dbf8636c690ffcf70b26fd1606b07816
```

冻结版自检已通过，结果为：

- `ok: true`
- 暗金条目 402
- 通货卡片 6
- 主窗口标题正确
- 集成 OCR 引擎可加载

### 1.3 项目约束

- Windows 原生桌面程序，技术栈为 Python + PySide6。
- 不使用本地 HTTP 服务、WebView 或浏览器页面承载主界面。
- OCR 使用本地轻量模型与规则，不依赖云端大模型；用户明确拒绝为 OCR 换更大模型。
- 查价依赖 DD373 实时页面；遇到验证时调用 Edge 辅助流程，不绕过平台验证。
- 程序只展示满足条件的挂单，不生成推荐价格。
- 源码版和冻结版的用户数据目录不同，不能用源码版缓存代替冻结版状态判断。

---

## 2. 快速启动与验证

### 2.1 源码启动

项目旁边的虚拟环境是：

```powershell
..\.venv-d2rprice\Scripts\python.exe app.py
```

也可双击 `run.bat`。窗口没有出现时使用 `启动查价器(调试).bat`。

### 2.2 全量测试

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
$env:D2R_PRICE_DISABLE_STARTUP_VERIFY = "1"
..\.venv-d2rprice\Scripts\python.exe -X utf8 -B -m unittest discover -s . -p "test_*.py"
```

当前基线：539 tests，OK。

高频回归入口：

```text
test_core.py               核心数据库、标准化、价格区间筛选
test_ui.py                 主窗口、页面切换、控件与后台线程
test_item_identity.py      装备身份识别
test_item_affixes.py       词条与数值解析
test_item_variables.py     可变词条展示
test_realm_routing.py      赛季/模式/版本路由
test_base_search_terms.py  白色底材检索词与 DD373 筛选
test_ocr_*.py              OCR 识别、带入与工作区
test_*_query.py            各业务查询模块
```

### 2.3 构建与发布

```powershell
.\build.ps1
.\release.ps1 -SkipBuild
```

`build.ps1` 会：

1. 跑全量测试，除非传 `-SkipTests`；
2. 调用 PyInstaller 和 `D2RPriceDesktop.spec`；
3. 从生产产物中删除历史样本目录；
4. 写入 `BUILD-INFO.txt`。

`release.ps1` 会复制用户说明，生成便携 ZIP 和同名 `.sha256`。
安装脚本在 `installer\D2RPriceDesktop.iss`，目前发布脚本没有自动调用 Inno Setup。

### 2.4 冻结版启动自检

冻结 EXE 是 GUI 子系统程序。PowerShell 的 `Start-Process -ArgumentList`
曾出现参数传递不稳定，推荐使用 .NET 参数表：

```powershell
$out = Join-Path (Resolve-Path "runtime").Path "smoke-test.json"
$exe = (Resolve-Path ".\dist\D2RPriceDesktop\D2RPriceDesktop.exe").Path
$psi = [System.Diagnostics.ProcessStartInfo]::new()
$psi.FileName = $exe
$psi.ArgumentList.Add("--smoke-test")
$psi.ArgumentList.Add($out)
$psi.WorkingDirectory = (Resolve-Path ".").Path
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $true
$p = [System.Diagnostics.Process]::Start($psi)
$p.WaitForExit(30000)
Get-Content $out -Raw
```

成功必须看到 `stage: "window-ready"`、`ok: true`、`frozen: true`。

### 2.5 版本升级位置

升级版本时不能只改 `app_paths.py`。当前版本号分散在：

```text
app_paths.py
assets\version_info.txt
build.ps1
release.ps1
installer\D2RPriceDesktop.iss
README-USER.txt
```

---

## 3. 代码地图

### 3.1 入口与路径

| 文件 | 职责 |
|---|---|
| `app.py` | 启动、启动验证、`--smoke-test` 自检 |
| `app_paths.py` | 资源路径、用户目录、版本号 |
| `launcher.pyw` | 旧式启动层；主程序入口仍是 `app.py` |
| `D2RPriceDesktop.spec` | 冻结版打包清单 |

用户数据目录：

- 源码版：`runtime\`
- 冻结版：`%LOCALAPPDATA%\D2RPriceDesktop\`

其中包含 `cache`、日志、验证会话和运行状态。不要提交 cookie、session 或缓存。

### 3.2 主界面

`ui.py` 是当前最大的单文件，包含：

- `MainWindow`：左侧导航、右侧输入与结果区；
- `start_*_query`：每个业务页面的参数收集和后台任务；
- `show_*`：页面切换与标题；
- 结果表渲染、验证弹窗、OCR 工作区入口；
- 约 62 万字节，修改时优先局部修补并依赖 `test_ui.py`。

主窗口通过 `open_ocr_tester()` 启动集成 `OCRWorkspace`。

### 3.3 核心标准化

`core.py` 负责：

- 加载 `vendor/d2rprice_data/final_items_v3.json`；
- 组装暗金、套装的词条与互斥组配置；
- `_standardize_listing()`：把一条 373 标题标准化；
- `run_query()`：按范围、状态和互斥条件分组；
- 暗金护身符、珠宝、底材别名和特殊简称修复；
- DD373 实时抓取路由与验证状态；
- 输出统一结果结构。

标准分组：

```text
matched        满足输入条件
outside        明确落在区间外或条件不符
unknown        缺少判断所需信息
unrecognised   无法确认物品或版本
blind          未鉴定/随机结果
bundle         赠品、搭售、任选、整套
over           超出合法范围
```

不要为了“提高命中数”把 `unknown` 强行并入 `matched`。缺失字段必须保留不确定性。

### 3.4 各业务查询模块

各模块通常都包含：

1. `*QuerySettings`：页面参数；
2. `fetch_pool()`：实时/样本抓取；
3. `standardize_listing()`：标题标准化；
4. `evaluate_rows()`：条件筛选与分组；
5. `run_query()`：串起抓取和筛选。

主要文件：

| 范围 | 文件 |
|---|---|
| 白色通用头盔 | `helmet_query.py`、`helmet_base_logic.py` |
| 白色职业头盔 | `barbarian_helm_query.py`、`druid_helm_query.py` |
| 白色胸甲 | `body_armor_query.py`、`character_body_armor_query.py` |
| 白色盾牌/职业副手 | `offhand_shield_query.py`、`class_offhand_query.py` |
| 白色武器 | `bow_query.py`、`polearm_query.py`、`selected_weapon_query.py`、`wand_query.py`、`scepter_query.py`、`small_scepter_query.py`、`dagger_query.py`、`claw_query.py` |
| 符文之语 | `shield_runeword_query.py`、`helmet_runeword_query.py`、`body_armor_runeword_query.py`、`weapon_runeword_query.py` |
| 套装 | `set_query.py` |
| 通货 | `currency_query.py` |
| 护身符 | `grand_charm_query.py`、`small_charm_query.py` |
| 珠宝 | `blue_jewel_query.py`、`rare_jewel_query.py` |
| 蓝装 | `blue_accessory_query.py`、`blue_armor_query.py`、`blue_helmet_query.py`、`blue_weapon_query.py` |
| 黄装/手工 | `yellow_accessory_query.py`、`crafted_query.py` |

共享工具：

```text
base_search_terms.py       白色底材标准名/译名/别名去重扩展
dd373_white_filters.py     向 373 传递类别、形态、单孔筛选
white_weapon_bases.py      白色武器底材装载
item_identity.py           图标文本/底材/装备身份
item_affixes.py            词条定义与匹配
item_variables.py          可变词条
item_states.py             有形无形、打孔等状态
```

### 3.5 OCR 模块

| 文件 | 作用 |
|---|---|
| `ocr_text.py` | RapidOCR 调用、行坐标、颜色分类、文本归一化 |
| `ocr_alias_resolver.py` | 底材/装备多译名与市场别名解析 |
| `ocr_workspace.py` | 集成截图工作区与可编辑识别结果 |
| `ocr_query_apply.py` | 把确认后的 OCR 结果映射为查价页面和参数 |
| `ocr_tester.py` | 历史独立测试器；生产主流程以集成工作区为准 |
| `verification_helper.py` | 启动 Edge 完成 DD373 验证并读取会话 |
| `edge_cookies.py` | 读取 Edge cookie |

OCR 不是“把所有文本抄到右侧”。正确输出应是：

- 确定物品身份；
- 固定词条；
- 可修改的变量默认值；
- 装备状态；
- 可回填的查价路由；
- 识别错误时退回手动查找。

### 3.6 内嵌依赖

`vendor\d2rprice` 是内嵌查价内核，包含：

```text
models.py
fetch.py
channels/dd373/channel.py
channels/dd373/urls.py
channels/dd373/parser.py
affix_parse.py
equipment_query.py
catalog.py
```

`core.py` 在其上做了大量本程序特化。修改解析逻辑前先判断应改：

- `core.py`：D2R 桌面业务特化；
- `vendor/d2rprice`：多业务共享的底层能力。

优先局部修 `core.py`，除非问题确实是通用内核缺陷，避免影响其他调用方。

---

## 4. 数据与证据

### 4.1 运行数据

```text
data\*.json
vendor\d2rprice_data\final_items_v3.json
vendor\d2rprice_data\dd373_catalog.json
```

`data` 中还有底材、词缀、职业副手、符文之语等分域数据；
`vendor/d2rprice_data/samples` 只用于源码测试/历史研究，生产打包会删除。

### 4.2 研究记录

`docs\*.md` 保存各模块从 D2Core 与 DD373 挂单整理出的证据：

```text
docs\base-material-research.md
docs\yellow-equipment-research.md
docs\crafted-equipment-research.md
docs\rare-jewel-research.md
及按部位/武器类型划分的 market/research 文档
```

这些文档是需求证据和设计依据，不是运行时数据源。改白名单、词条范围或默认值时，
应先查对应研究文档，再看用户在本项目中的明确决定。

### 4.3 缓存诊断

冻结版最近查询的原始页面在：

```text
%LOCALAPPDATA%\D2RPriceDesktop\cache\*.html
%LOCALAPPDATA%\D2RPriceDesktop\cache\*.json
```

每个 `.json` 保存请求 URL 和 `fetched_at`，同名 `.html` 是响应正文。
遇到“手工能搜到、程序搜不到”时，按以下顺序排查：

1. 看请求 URL 的区服、类型、关键词和服务端筛选是否正确；
2. 看实际抓回页数和去重挂单数，确认不是零抓取；
3. 用 `parser.parse_listings()` 离线重建候选池；
4. 对目标挂单跑 `core._standardize_listing()`；
5. 看它进入 `matched/outside/unknown/unrecognised/bundle` 中的哪组；
6. 最后才改关键词或解析，不要一开始就退化成“抓整个分类”。

---

## 5. 查价链路

### 5.1 白色底材

白底查询已经统一处理：

- 标准名、旧译名、台服译名、玩家市场别名；
- 英文写法通常不用于中文站关键词；
- 武器类别、形态、单一孔数下推到 DD373；
- 多孔数保留本地二次筛选，避免站点多选行为变化造成漏单。

相关实现：

```text
base_search_terms.py
dd373_white_filters.py
各 *_query.py 的 fetch_pool()
```

服务端组合格式是：

```text
groupId$optionId_groupId$optionId
```

不要用逗号、加号或自行猜 ID；动态读取筛选组选项。

### 5.2 暗金/套装/符文之语

这些模块主要由标题关键词定位，再用 `core.py` 解析：

- 身份匹配；
- 固定词条；
- 互斥词条和对应数值；
- 可变词条；
- 冲突、缺失、最终值；
- 镶嵌反推；
- 套餐/搭售/赠品过滤。

解析时不能只取数字大小。必须结合：

- 正负号；
- 单位；
- 词条范围；
- 所在位置；
- 同组互斥关系；
- 卖家常见错别字和市场简称。

### 5.3 区服

所有相关查询应遵循界面顶部选择的：

```text
season
mode
version
```

不要重新写死“蓝黄手工固定非赛”或“爪子固定非赛”。用户曾明确报告并修复过这个问题。
区服默认值可以在页面初始化时设置，但请求必须使用用户当前选择。

### 5.4 DD373 验证

验证流程：

1. 程序启动或查询收到 WAF 时打开验证；
2. `verification_helper.py` 启动 Edge；
3. 用户手工完成验证；
4. 程序从 Edge profile 读取会话；
5. 会话写入用户数据目录，后续请求附带 cookie。

不要把 cookie 写进源码、日志、交接文件或测试 fixture。

---

## 6. 修改规范

### 6.1 修 bug 的顺序

1. 用原始挂单/截图复现；
2. 判断问题属于抓取、身份、标准化、分组还是 UI；
3. 找现有字段和别名，不要另写一套只覆盖个例的词典；
4. 添加覆盖真实写法的回归测试；
5. 同时检查其他同结构模块；
6. 跑全量测试；
7. 更新版本和 `README-USER.txt`；
8. 构建、冻结自检、生成 ZIP 和 hash。

### 6.2 新页面/新模块清单

- 数据来源和白名单；
- Settings dataclass；
- fetch/evaluate/run；
- UI 输入控件和 `show_*`；
- `start_*_query` 工作线程；
- 结果渲染的分组和列；
- OCR 是否能识别并 `ocr_query_apply` 回填；
- 赛季/模式/版本是否透传；
- 查询缓存 URL；
- 单元测试和 UI 测试；
- 研究文档与 `gameplay-and-pricing-algorithm-reference.md` 中的游戏规则与查价算法参考。

### 6.3 用户可见信息

- 不要显示“有本地样本”；生产和用户心智都不依赖本地样本。
- 灰色数字表示默认区间或识别值，用户输入才覆盖。
- 删除按钮应是清晰、一致的叉号，不依赖极小图标。
- 左侧分类名称必须可读，子项点击应自然展开。
- 所有底部区间默认值来自真实词条范围；只填一端时另一端取默认边界。

---

## 7. 已知技术债与风险

1. `ui.py` 过大，跨模块耦合高；修改要尽量小步并靠 UI 测试。
2. `core.py` 与 `vendor/d2rprice` 的解析职责有重叠，规则分散。
3. DD373 页面/WAF/排序会变化，实时结果天然不稳定；必须保留缓存诊断法。
4. 标题解析是启发式的，无法解释所有卖家口语；宁可进入不确定组，也不要编造数值。
5. 冻结版和源码版使用不同用户目录，验证/缓存问题要确认运行的是哪一个。
6. `release.ps1` 只产出便携 ZIP，不自动生成安装程序。
7. 当前交付来自未提交工作区；交接第一优先级是提交基线。
8. 生产包不应包含样本目录或凭据；`build.ps1` 和 `.gitignore` 已做保护。

---

## 8. 新 provider 第一天建议

1. 阅读本文件与 `gameplay-and-pricing-algorithm-reference.md`；
2. 检查 `git status`，确认未提交状态完整，不重置；
3. 跑一次全量测试；
4. 用 0.1.37 便携包做一次冻结启动；
5. 阅读 `README.md`、最近版本说明和对应研究文档；
6. 先提交当前状态作为交接基线，再处理新问题；
7. 每个新 bug 都要求提供：入口、区服、输入条件、期望挂单、实际结果、截图/日志；
8. 修改后同时验证：核心解析、UI 页面、OCR 回填、打包产物。

