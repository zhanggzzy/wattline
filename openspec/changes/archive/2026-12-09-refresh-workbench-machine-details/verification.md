# AN-379 实施验证

- 日期 2026-12-09（Asia/Shanghai）。实施者自测，非独立审查。
- 变更 `refresh-workbench-machine-details`（`spec-driven`，OpenSpec 1.14.2）。阶段 2 审查为 AN-378。
- 基线 `c2b7c7f3268a038300bd1b89789bc7c07d3d07ca`，来自本次 `git fetch origin` 后的 `origin/main`。开工时本地为 `ea09b7e2443816e4a36140bc763af159ea54b6f4`，仅 `AGENTS.md` 有 Multica 注入差异。快进时校验并在工作树逐字节保留注入块。提交索引不包含注入块。
- 实际交付 SHA 记在 AN-379 内部评论。用 `git show --stat <交付SHA>` 或 `git diff c2b7c7f3268a038300bd1b89789bc7c07d3d07ca <交付SHA>` 核对。未推送，不创建 PR、tag 或 Release。
- 环境 Python 3.11.17、Node 26.11.0、npm 11.20.0，使用固定仓库内 `.venv`。

## 十项验收映射

| AN-377 | 实现与核验 |
| --- | --- |
| 1. 人员名单一级入口 | `groups.js`、`monitor.js` 提供 `#people` 和一级导航。资源管理保留机房、集群、机器三个页签。浏览器 `check_primary_people` 核对导航、直达和重载。 |
| 2. 关闭名单更新 | 名单加入页面渲染键，复用编辑器已维护的快照及关闭生命周期。浏览器用真实 in-process API 新增人员，关闭后不 reload 可见且焦点返回，未修改关闭、取消改名和 Escape 都不改变名单。 |
| 3. 三段式版本号 | 从 `pyproject.toml` 的 `0.1.0` 升至 `0.2.0`。测试核对项目、安装元数据、CLI、API 和浏览器页头。README 记录升位和与 SemVer 的差异。 |
| 4. 画布人员和任务标签 | `allocation.js` 显式包裹文本让 flex 对齐可靠。`check_canvas` 比较文字与剥离控件中线，1440px 和 1024px 的偏差不超过 1px，且验证 390px 和 320px 的窄屏替代操作不退化。 |
| 5. 机房卡片字号 | `groups.js` / `monitor.css` 只降低机房详情卡片标签和值的字号。浏览器比较字号，验证 1440px / 320px 布局及 `264.3 GiB / 1007.5 GiB` 合成读数无横向溢出。 |
| 6. 不展示 SSH 登录记录 | `hostPage` 不渲染登录证据。浏览器注入兼容的旧证据数据，确认详情没有该区块和事件账号。原 SSH 启用、访问、采集测试照常运行。 |
| 7. hostname、地址、机器信息 | Linux 原生端点使用 `uname` 和可读 DMI vendor/product，Windows 使用机器名和现有 CIM 记录的型号；不读取序列号、不提权。登记描述通过既有设置持久化，覆盖新建、旧客户端省略、重启、缺失值和非法多行输入。 |
| 8. 标签与 CPU/GPU 规格 | `hostPage` / `gpuSpecs` 使用人员、任务、架构、核心数等标签。浏览器覆盖 CPU-only、不同型号的两张 GPU、完整合计，以及部分设备信息或缺失显存时不显示总量。 |
| 9. 分类卡片 | 浏览器 `check_machine_detail_cards` 校验 CPU、GPU、内存、存储可分别读取，GPU 有驱动，CPU-only 无 GPU 卡。保留趋势、显卡表和进程钻取。 |
| 10. 网络吞吐 | `host_probe.py` 解析 Linux 非回环计数器，`network.py` 校验和差分，`service.py` 管理逐源基准。测试覆盖接收/发送、真实 0、首次、缺失、重置、接口/命名空间/启动身份变化、采样间隔异常、过期及容器。浏览器校验同时显示单位、采样秒数及未知样本。 |

## 实际执行记录

以下命令均在固定工作目录执行，退出码均为 0。浏览器为 Chromium `159.0.8154.6`。

| 命令 | 结果 |
| --- | --- |
| `.venv/bin/python -m pip install -e '.[test,browser-test]' --no-build-isolation` | `Successfully installed wattline-0.2.0`。 |
| `.venv/bin/python -m pytest -q` | `194 passed, 1 warning in 11.92s`。一条既有 Starlette/TestClient 弃用提醒。 |
| `for f in wattline/static/*.js; do node --check "$f" \|\| exit; done` | 全部前端 JS 语法检查通过，无输出。 |
| `node tools/test_i18n.cjs` | `PASS: 634 message keys, placeholder parity, references, interpolation, Intl, persistence, fallback, blocked storage`。 |
| `.venv/bin/python tools/browser_smoke.py` | `result: PASS`，无页面错误，详情折叠侧栏的 320/390/640/731/975/1440px 均无溢出。归档测试有预期的合成 EOFError 并验证重试成功。 |
| `.venv/bin/python tools/resource_browser_smoke.py` | `PASS`，既有资源、配置和 SSH 巡检覆盖，以及本次名单、机房、机器卡片、版本和网络读数。 |
| `.venv/bin/python tools/planning_browser_smoke.py` | `PASS`，桌面与 1024px 画布标签、窄屏交互、时间表与冲突回归。 |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate refresh-workbench-machine-details --strict` | `Change 'refresh-workbench-machine-details' is valid`。 |
| `git diff --check` 与 `git diff --cached --check` | 无输出，均通过。 |
| `.venv/bin/wattline --version` | `Wattline 0.2.0`。本地 `pip wheel --no-deps --no-build-isolation` 构建成功，检查 wheel METADATA 为 `0.2.0` 且包含静态页面和两类系统探针。 |

合成验证截图由上述命令产生在忽略的 `artifacts/` 目录，文件名以 `an379-` 开头。原始用户附图只用于理解要求，不纳入提交或证据附件。

## 边界

- 采集验证使用合成 Linux proc/DMI 文件、合成 SSH 探针数据、内存中的 API 和临时 SQLite。浏览器通过 Playwright 真正操作 Chromium，但未连接任何真实节点，也没有运行 Linux/Windows 实机探针、Docker 升级或生产数据迁移。
- Linux 仅报告当前采集源原生网络视角，不对容器或未经核实的挂载推断宿主网络。Windows 无网络速率。流量按接口分开，叠加接口不可相加为主机总量。未新增网络历史、链路饱和率或数据库迁移。
- 旧配置和历史可读取。新增字段写入后的降级边界见 README。未读取真实节点配置、凭据或历史。
- 浏览器验证为 Chromium，覆盖中英文、窄宽、展开与折叠侧栏以及局部强制色和字号放大。未在 Firefox、Safari 或真实触屏设备复跑。
- 独立审查、规格同步、归档与远端 main 整合留给后续阶段。不能把 strict 校验或内部阶段完成视为用户验收。

## AN-382 首轮整改验证

- 2026-12-09（Asia/Shanghai），实施者自测。AN-378 初审结论为需修改，AN-381 负责独立复审，任务 5.2 保持未完成。本节补充原首轮执行记录，旧的中线检查仅覆盖垂直对齐。
- 返工从 `f54ca0fd3549802360aa5bdfdc801251bc90ea11` 开始。原始基线与本次开工时通过 `git ls-remote --exit-code origin refs/heads/main` 查询到的远端 main 均为 `c2b7c7f3268a038300bd1b89789bc7c07d3d07ca`。用 `git diff f54ca0fd3549802360aa5bdfdc801251bc90ea11 <AN-382 交付 SHA>` 核对本轮的 CSS、探针、合成测试和变更记录。实际交付 SHA 记录在 AN-382 评论。版本仍为 0.2.0，未推送，未创建 PR、tag 或 Release。

### 画布文字测量

`tools/planning_browser_smoke.py` 逐个读取文字节点的 DOM Range，并合并同一行的实际渲染边界。水平偏移为文字中心减标签外框中心，垂直偏移为文字中心减剥离按钮中心。下表来自同一合成夹具和 Chromium 159.0.8154.6。先用新断言和旧 CSS 复现（退出码 1），再使用修复后的 CSS 验证。

| 视口 | 人员水平偏移（前 → 后） | 任务水平偏移（前 → 后） | 两类垂直偏移（前 → 后） |
| --- | --- | --- | --- |
| 1440px | −11.00 → 0.00 CSS px | −10.00 → 0.00 CSS px | −0.375 → −0.375 CSS px |
| 1024px | −11.00 → 0.00 CSS px | −10.00 → 0.00 CSS px | −0.375 → −0.375 CSS px |

设计系统第 8 节核对结果：

1. 样式保持在 views 和 utilities 层。
2. 未引入颜色或改动中性状态。
3. 保留根相对字号和 text-scale 元标签。放大至 200% 时，长中英混合标签实际换行并逐行居中，文字不覆盖剥离按钮。
4. 沿用现有原生控件和选中态，补齐剥离按钮的 hover 禁用护栏。键盘和鼠标可分别剥离人员、任务标签，撤销可恢复。桌面目标为 24×24 CSS px，粗指针在 100%、90%、60% 画布缩放时两类剥离按钮均不小于 44×44 CSS px。
5. 导航图标、页头和面板未改。
6. 320/390px 保留替代编辑和草稿正常文档流。在 320/390/730/960/1024/1440px 检查中英文画布无文档级横向溢出。未改表格或筛选控件。
7. 原生编辑弹窗及焦点恢复、Escape 与窄屏编辑继续通过原有用例。
8. 强制色、高对比和减弱动态效果组合下测量仍通过，边框保持可见。粗指针另测目标几何。
9. 无新增可见文案，i18n 检查通过。
10. 运行下列自动化检查并目检合成截图 `artifacts/an382-canvas-tags.png`。

### 探针兼容性

旧探针在测试移除 `Path.readlink` 后整次采样返回错误（pytest 退出码 1）。改用 `os.readlink` 后，合成 Linux SSH 样本返回了有效命名空间与接口计数。移除命名空间链接后，网络计数为未知，其他聚合结果逐项与前次相同，包括主机身份、内存、运行时长与磁盘。原计数差分、命名空间/启动身份边界、复位和缺样本测试继续通过，未改差分实现。使用本地 Python 3.11.17 模拟缺失 API，并以 Python 3.8 语法解析探针，**没有实跑 Python 3.8 运行时**。

### 整改复跑

合成数据、临时数据库和仓库 `.venv`。没有连接真实节点、读取凭据或实例资料，也没有部署。未在 Firefox、Safari 或实机触屏复跑，粗指针为 Chromium 模拟。

| 命令 | 输出（均为退出码 0） |
| --- | --- |
| `.venv/bin/python -m pytest -q tests/test_workbench_details.py` | `13 passed, 1 warning in 0.43s`。 |
| `.venv/bin/python -m pytest -q` | `195 passed, 1 warning in 11.15s`，既有 Starlette TestClient 弃用提醒。 |
| `for f in wattline/static/*.js; do node --check "$f" \|\| exit; done` | Node 26.11.0，全部 JS 语法检查通过，无输出。 |
| `node tools/test_i18n.cjs` | `PASS: 634 message keys`，含键名、占位符、插值与回退检查。 |
| `.venv/bin/python tools/browser_smoke.py` | `result: PASS`，28 张截图、无页面错误，归档合成 EOFError 后重试通过。 |
| `.venv/bin/python tools/resource_browser_smoke.py` | 全部 PASS，含机房字号、人员名单、版本、详情和吞吐。 |
| `.venv/bin/python tools/planning_browser_smoke.py` | 全部 PASS，输出上表的修复后偏移，覆盖可剥离长标签、缩放、窄屏、冲突和时间表。 |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate refresh-workbench-machine-details --strict` | `Change 'refresh-workbench-machine-details' is valid`。 |
| `git diff --check` 和 `git diff --cached --check` | 均无输出。提交前后核对索引 `git show :AGENTS.md` 仅含仓库通用约定，保留工作树注入块。 |
| `.venv/bin/wattline --version` | `Wattline 0.2.0`。 |
| `.venv/bin/python -c 'import ast; from pathlib import Path; p=Path("wattline/host_probe.py"); ast.parse(p.read_text(), filename=str(p), feature_version=(3,8)); print("Probe parses with Python 3.8 grammar under Python 3.11")'` | `Probe parses with Python 3.8 grammar under Python 3.11`。 |

## AN-377 独立复审与整合

- 2026-12-09（Asia/Shanghai）。AN-378 初审结论为需修改。AN-381 的 Reviewer-DeepSeek（DeepSeek 4.1 Flash，`deepseek/deepseek-flash`）独立复审结论为**通过**，报告 `review-AN-381.md` 附于 Multica AN-381。审查为只读，未修改实现。
- 原始基线 `c2b7c7f3268a038300bd1b89789bc7c07d3d07ca`，复审核验 `91422e6a6a88e5f29238aa1cb2e2a3d1bd8540fe`，返工基线 `f54ca0fd3549802360aa5bdfdc801251bc90ea11`。`git diff c2b7c7f..91422e6` 为最终产品改动。后续整合仅变更 OpenSpec 规范及归档记录。
- 复审独立测量 DOM Range 文字边界，两种标签在 1440/1024px 偏差均为 0.00 CSS px。200% 字号的长标签逐行偏差最大 0.008 CSS px，粗指针多档缩放的剥离目标至少 44 CSS px。兼容性验证确认，读取不到网络命名空间只让网络结果变为未知，其他采集不受影响。
- 复审复跑 pytest（195 passed）、三套合成 Chromium、JS 检查、i18n（634 keys）、OpenSpec strict 及 Git diff 检查均通过。Python 3.8 为语法及缺失 API 的合成验证，未实际运行 3.8。未覆盖真实主机/SSH、Docker 升级、Firefox、Safari 或真实触屏。
- 同步六份主规范（新建 2 份），共新增 7 条、更新 3 条需求。同步时修正了资源管理旧场景仍要求人员页签的矛盾，保留其场景标识以满足 1.14.2 场景保留检查，仅调整条件和预期，未改变已审查的产品行为。主规范全部 21 项 validate 通过，六份受影响主规范逐个 strict 通过，修订后的 change strict 通过。核对 CLI 任务计数为 9/9。
- 归档使用 `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 archive refresh-workbench-machine-details --yes --skip-specs`（退出码 0）。`--skip-specs` 只避免重复同步。确认 change 不再活动、`.openspec.yaml` 随归档保留，归档中的六份 delta 与主规范匹配。
- Mika 整合复跑（不是独立审查）：`.venv/bin/python -m pytest -q` 为 195 passed、1 条既有弃用提示；全部 static JS 的 `node --check`、`node tools/test_i18n.cjs`（634 keys）、`.venv/bin/wattline --version`（0.2.0）通过。依次运行 `.venv/bin/python tools/browser_smoke.py`、`.venv/bin/python tools/resource_browser_smoke.py`、`.venv/bin/python tools/planning_browser_smoke.py`，三套均为 PASS，链式执行退出码 0；画布复测的水平偏移仍全为 0px。工作区与暂存 diff 检查通过，AGENTS.md 的工作树注入及索引均未改动。
- 整合提交只包含主规范和归档，不更改复审通过的代码。整合前以 `git ls-remote --exit-code origin refs/heads/main` 核对远端仍为上述原始基线。最终远端 SHA 留在 AN-377 用户交付评论，无实例部署或 Release。
