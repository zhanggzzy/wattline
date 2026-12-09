# Wattline 前端设计系统与组件约束

本文是 Wattline 前端的常驻设计规范与实现约束，对应 OpenSpec `frontend-design-system` 规范。所有新增或修改的前端视图、卡片、面板、表格、图表、弹窗与交互控件都必须遵守本文约定，避免跨模块样式漂移。

- **技术边界**：保持原生 HTML + CSS + Vanilla JS，零前端框架迁移、零新增运行时依赖；页面直接消费现有后端 API。
- **官方工程依据**：Google Chrome [Modern Web Guidance v1.0.4](https://github.com/GoogleChrome/modern-web-guidance/releases/tag/v1.0.4)（发布时间 `2026-12-07T15:00:37Z`，tag 提交 `583b65a74d801452949eee62242c1e432b804b1e`）。视觉色彩与高信息密度工作台布局为 Wattline 自身设计选择。
- **历史演进与实测记录**：AN-27 与 AN-369 的逐轮重构映射见 [docs/frontend-redesign.md](frontend-redesign.md)。

## 1. CSS 分层架构（Cascade Layers）

`wattline/static/monitor.css` 顶行声明唯一且固定的层叠顺序：

```css
@layer tokens, base, layout, components, views, utilities;
```

| 层级 | 职责 | 允许放什么 / 禁止放什么 |
| --- | --- | --- |
| `tokens` | 设计令牌单一事实源 | 仅放 `:root` 自定义属性；不写具体元素或组件选择器 |
| `base` | 全局基线与原生控件默认样式 | `box-sizing`、`body` 字体/行高/全局 `accent-color`、原生表单控件统一外观、表格基线、`:focus-visible`、`dialog:modal` 与 `::backdrop` 滚动链约束 |
| `layout` | 应用外壳与顶层页面骨架 | `.shell`、`.rail`、`.topbar`、`.content`、`.page-title`、壳层响应式断点（`975px` / `730px` / `515px`） |
| `components` | 跨视图复用原子与容器 | `.control`、`.seg`、`.panel` / `.panel-head` / `.panel-body`、`.tools`、`.status` / `.status-dot`、`.metric`、`.machine-dialog` / `.dialog-actions`、`.assignee-chip`、`.scroll`、`.empty` |
| `views` | 单视图专属布局与交互细节 | 总览、机器/存储/分组详情、分组趋势、告警中心、使用安排、分配画布、资源管理、`@container` 响应规则、`@media (pointer: coarse)` |
| `utilities` | 辅助类与系统无障碍偏好覆盖 | `.mono` / `.value`、`.sr-only`、`.skip-link`、`[hidden]`、`prefers-reduced-motion: reduce`、`prefers-contrast: more`、`forced-colors: active` |

**强制约束**：

- 禁止在 `monitor.css` 末尾追加无 `@layer` 包裹的补丁样式或重复定义同名选择器。
- 当某上下文需要覆写基础组件（例如 `.rail .status-dot.*` 覆写 `.status-dot`，或 `.rail-sort-row .sort-handle` 覆写 `.sort-handle`）时，规则必须写在**同层且位于基线规则之后**，或写在**更高层**。切勿将组件覆写放进 `layout` 层，否则低层高权重规则仍会被高层基线规则盖掉。

## 2. 设计令牌与蓝灰语义色彩

所有颜色、表面、边框、圆角、阴影、字号和尺寸优先引用 `monitor.css` 中 `@layer tokens` 的 `:root` 令牌，禁止随意写入新的硬编码色值。

### 核心令牌分组

| 类别 | 关键令牌 | 用途说明 |
| --- | --- | --- |
| 表面与文本 | `--bg-page` (`#f5f7fb`), `--bg-surface` (`#ffffff`), `--bg-subtle` (`#f4f7fc`), `--bg-hover` (`#edf2fc`), `--bg-row-hover` (`#f6f8ff`), `--ink` (`#172b41`), `--muted` (`#52657a`) | 工作台浅色蓝灰表面、主/次文本；代码块与终端回显使用 `--bg-code` (`#101f35`) 与 `--text-code` (`#e8eef9`) |
| 边框 | `--line` (`#dce3ed`), `--border-subtle` (`#e6ecf5`), `--border-control` (`#c5d2e3`), `--border-strong` (`#8fa3bc`) | 面板边框、表格内分割线、表单控件与悬停强边框 |
| 主强调色 | `--accent` (`#245de0`), `--accent-deep` (`#1d4dc1`), `--accent-bg` (`#eaf0ff`), `--accent-border` (`#b3c9f5`), `--focus` (`#245de0`) | 主按钮、激活态、焦点环、原生表单 `accent-color` |
| 深色侧栏 | `--rail-bg` (`#101f35`), `--rail-surface` (`#1b304d`), `--rail-active-bg` (`#203b60`), `--rail-active-border` (`#355c8c`), `--rail-ink` (`#e8eef9`), `--rail-text` (`#c3cee0`), `--rail-muted` (`#9eb0c9`), `--rail-dot-normal` (`#6bd4ad`), `--rail-dot-warning` (`#ffc66f`), `--rail-dot-offline` (`#fa9b8b`) | 侧栏深蓝背景、单色图标与状态指示点 |
| 语义状态 | `--tone-neutral-*`, `--tone-ok-*`, `--tone-warn-*`, `--tone-danger-*`, `--tone-info-*`, `--tone-note-*` | `.status` 状态胶囊、告警徽章、提示块、任务备注标签 |
| 几何与尺寸 | `--radius-xs` (`4px`) 至 `--radius-xl` (`16px`)、`--radius-pill` (`999px`)、`--shadow-sm/md/lg`、`--control-height` (`40px`)、`--touch-target` (`44px`) | 控件圆角、面板圆角、阴影层级、常规/触控最小命中高度 |
| 滚动条 | `--scrollbar-thumb`, `--scrollbar-track`, `--rail-scrollbar-thumb`, `--rail-scrollbar-track` | 浅色滚动容器与深色侧栏的对比度感知细滚动条 |

**色彩与语义禁令**：

- 禁止重新引入旧版绿色主题残留（如浅绿边框/绿底代码块/绿色语言选择器/绿色图表提示）。绿色（`--tone-ok-*`、`--rail-dot-normal`）仅用于健康/正常遥测态。
- 空闲/停用/过期/等待态（`.status.free`、`.stale`、`.disabled`、`.waiting`、`.pending`）必须使用中性蓝灰 `--tone-neutral-*`，不得标绿（遵循 `machine-usage` 规范）。
- 状态不可仅靠颜色表达：必须同时包含可读文字（配合圆点、图标或边框）。

## 3. 排版与系统字号缩放（OS Text Scale）

- `wattline/static/index.html` 必须保留 `<meta name="text-scale" content="scale">`，让页面响应操作系统的字号偏好。
- **禁止**在 `html` 或 `:root` 上用固定 `px` 锁死字号。正文与标题一律使用 `:root` 中的根相对 `rem` 令牌：
  - `--text-2xs: 0.6875rem`（11px 等价）、`--text-xs: 0.75rem`（12px）、`--text-sm: 0.8125rem`（13px）、`--text-body: 0.875rem`（14px）、`--text-md: 0.9375rem`（15px）、`--text-lg: 1.125rem`（18px）、`--text-metric: 2.125rem`（34px）。
  - 流式标题使用 `--text-display: clamp(1.5rem, 1.15rem + 1.1vw, 2.25rem)`；新增流式字号必须满足 WCAG 1.4.4（最大值 ≤ 2.5 × 最小值，且中间斜率结合 `rem + vw`）。
- `h1`–`h4`、`th` 已在 `base` 层启用 `text-wrap: balance`，`p` 启用 `text-wrap: pretty`。
- 所有数字指标、IP/主机地址、SSH 指纹、时间码必须添加 `.mono` 或 `.value` 以启用等宽数字（`font-variant-numeric: tabular-nums`）。
- 含文字的按钮、输入框、标签和卡片优先使用 `min-block-size`，禁止用固定 `height` 裁切放大或换行后的文字。
- 使用 `rem` 列下限的多列布局（如使用安排 `.schedule-row`）必须使用基于 `rem`/`em` 的可缩放断点（如 `@container schedule (max-width: 35rem)`），禁止仅靠固定 `px` 视口断点切换，也不得在外层面板用 `overflow: hidden` 静默裁切放大后的内容；所有新视图均须验证 200% 根字号（`32px`）下内容完整可见。

## 4. 原生控件、表单与交互状态

- **统一原生表单外观**：`base` 层已令 `button, input, select, textarea` 继承字体，并为 `.content` / `.topbar` / `.machine-dialog` 内的 `select`、文本类 `input` 和 `textarea` 统一提供 `--control-height`（`40px`；弹窗内 `44px`）、`--radius-md`（`8px`）、`--border-control` 和悬停强边框。新增表单控件直接落在这些容器内即可，不得引入浏览器默认未样式化下拉框，也无需重复手写整套边框规则。
- **全局品牌 `accent-color`**：`body` 已声明 `accent-color: var(--accent-deep)`，复选框、单选框与原生进度条直接保持原生 HTML 控件，不用 `<div>` 模拟。
- **悬停与禁用护栏**：所有可悬停交互样式必须带 `:not(:disabled, [aria-disabled="true"])`。禁用态统一降低不透明度且 `cursor: default`，悬停时不得变色或抬起。
- **按钮与切换态选型**：
  - 常规操作：`.control`；主操作：`.control.primary-control`；危险操作：`.control.danger-control` / `.control.danger-confirm`。
  - 独立开关按钮（如“仅调布局”、“显示连线”、“列表模式”）：使用原生 `aria-pressed="true"|"false"`，统一复用 `.control[aria-pressed="true"]` 激活样式（蓝底 `--accent-bg`、深蓝字 `--accent-deep`、主色边框 `--accent-border`），禁止在各视图重复定义私有的激活态类名。
  - 互斥模式/范围切换（2–4 项）：使用 `.seg` 分段控件组（子按钮带 `aria-pressed`）。
  - 视图内标签页：使用 `role="tablist"` 与 `aria-selected="true"`。
  - 可选中列表/表格行（如告警中心）：使用 `aria-current="true"` 配合语义高亮类（如 `.alert-row-selected`）。
- **紧凑标签内次级按钮**：放在高密度卡片内的可剥离标签（如 `.alloc-tag`）应保持紧凑（整体高度 `< 36px`），其内部关闭/移除按钮（如 `.alloc-detach`）须显式覆盖全局按钮 `min-height`，保持至少 `24×24 CSS px`（WCAG 2.5.8）并在窄屏/粗指针下放大至 `44×44 CSS px`（WCAG 2.5.5）。
- **折叠摘要（`<details><summary>`）**：禁止给 `<summary>` 设置 `display: flex` 或 `display: inline-flex`，否则会覆盖默认的 `display: list-item` 导致原生折叠三角 `::marker` 消失。

## 5. 外壳导航、图标、页头与面板结构

- **统一单色 SVG 图标**：侧栏 `#rail-links` 与设备条目一律使用内联 `<svg aria-hidden="true" viewBox="0 0 24 24">` 单色线性图标（`fill="none"`、`stroke="currentColor"`、`stroke-width="1.8"`），包裹在 `.nav-icon` 或 `.machine-icon` 中。禁止使用 CSS 方块、ASCII 符号（如 `!`）、Emoji 或杂项 Unicode 字符充当导航图标。
- **顶层页头（`.page-title`）**：所有一级视图与详情页顶部统一使用 `.page-title`：
  - 左侧包裹块内含 `.eyebrow`（简洁模块眉标，必须使用 `locales.js` 的双语键如 `WATTLINE / ${t(...)}`，禁止在中文界面硬编码英文）+ `<h1>`（页面标题）+ 可选 `<p>`（辅助说明）；
  - 右侧放页面级主操作或视图切换控件。
- **统一面板与通栏表头（`.panel` + `.panel-head`）**：
  - 数据卡片和分区容器统一使用 `.panel`（白底、`1px solid var(--line)`、`--radius-xl`）。
  - 标题栏使用通栏 `.panel-head`（`padding: 15px 20px` + 底部 `1px solid var(--line)` 分隔线，`h2` 为 `--text-md`、`font-weight: 700`）。
  - **禁止双重内边距**：带 `.panel-head` 的容器本身不加全局 `padding`，正文放进 `.panel-body` 或 `.scroll`。
  - 面板内筛选/工具条使用 `.tools`；需要左对齐流式排列时叠加 `.tools.tools-flow`。
- **响应式表格与语义标题**：
  - 宽表容器用 `.scroll` 包裹，并在窄容器下通过 `@container` 降级为带字段标签的卡片或合理列宽。
  - 若表格 `<caption>` 仅用于辅助技术命名而不需要在窄屏占据视觉列宽，必须加 `class="sr-only"`，防止窄屏下被压成竖排单字。
  - `<select>` 所在的内联标签容器（如 `.trend-source`）必须允许 `flex-wrap: wrap`，同时给 `<select>` 设 `min-inline-size: 0`，避免 320px 英文界面触发横向溢出。

## 6. 响应式布局、原生弹窗与触控目标

- **断点与零横向溢出**：
  - 壳层视口断点遵循 `<= 975px`（总览 3 卡改为 2+1 且 `.gpu-power-card` 跨满行）、`<= 730px`（侧栏折叠为顶部导航栏）、`<= 515px`（窄屏紧凑工具栏与大点击区）。
  - 组件级重排优先使用 `@container` 查询（现有 `860px` / `840px` / `820px` / `560px` / `480px`）。
  - 全站任意视图在 `320px..1440px` 宽度、中英文两种语言下都必须保持 **0 文档级横向溢出**（`scrollWidth <= clientWidth`）。
  - 窄屏（`<= 730px` / `<= 959px`）禁止使用会遮挡正文内容或操作按钮的粘性吸底栏（如分配画布草稿栏在窄屏应回归普通文档流）。
  - 全高/视口受限容器优先使用 `100dvh`（保留 `100vh` 回退）。
- **原生 `<dialog>` 规范**：
  - 所有模态框必须使用原生 `<dialog class="machine-dialog">` + `showModal()`，不引入自制遮罩层。
  - 每个弹窗（含 JS 动态创建的弹窗）都必须设置 `aria-labelledby` 指向其 `<h2>` 标题 ID。
  - 弹窗宽度常规为 `440px`（多组复合输入如 `#machine-dialog` 使用 `540px`），内嵌表单控件统一 `min-block-size: 44px`，相关字段用 `<fieldset>` 或浅色分组区块归类，底部操作栏使用 `.dialog-actions`（带顶部分隔线）。
  - 弹窗打开期间保持原生 Escape 关闭、安全取消默认与调用按钮焦点返回；弹窗自身在 320px 视口下不得横向溢出。
- **点击目标尺寸**：
  - 常规桌面控件 `40px` 高，紧凑次级按钮（如标签移除）在细指针桌面下至少 `24×24 CSS px`（WCAG 2.5.8）。
  - `@media (pointer: coarse)` 与窄屏移动端（含分配画布 `<= 959px`）的所有可见按钮、分段项与标签移除按钮均须至少 `44×44 CSS px`（WCAG 2.5.5）；桌面紧凑变体（如 `.allocation-dock .allocation-actions .control`、`.alloc-pool-items .control`、`.alloc-tag .alloc-detach`）的选择器权重不得高于窄屏和粗指针规则。分配画布缩放（`#allocation-stage` `transform: scale()`）通过 `--stage-touch-scale` 在交互缩放范围（`>= 0.4`，覆盖 `60%–140%` 缩放按钮）内补偿粗指针触控尺寸，同时“100%”重置与右侧/编辑弹窗始终提供未缩放的 `>= 44px` 等效操作。

## 7. 无障碍偏好与已验证契约（不可破坏）

新增样式或组件时，必须同步检查以下三类系统偏好（集中在 `@layer utilities`）：

1. **`@media (forced-colors: active)`**：为新卡片、状态徽章、激活态控件（`.control[aria-pressed="true"]`、`.seg button[aria-pressed="true"]`）、当前选中列表行（`.alert-row-selected` 与 `[aria-current="true"]`）、分区框线和图形连线显式补充 `CanvasText` / `Highlight` 边框或轮廓，确保**焦点移出后**选中态依然清晰可辨，且**键盘 Tab 聚焦进入选中项时** `:focus-visible` 外侧焦点环（`3px solid CanvasText`、`outline-offset: 3px`）不被选中样式覆盖，始终与失焦选中态视觉可分。
2. **`@media (prefers-contrast: more)`**：依赖高对比 `:root` 边框、次要文字和滚动条令牌，并去除装饰性阴影。
3. **`@media (prefers-reduced-motion: reduce)`**：不要通过 JS 绕过全局禁用过渡/动画的规则。

以下视觉与测试契约已由 `tools/browser_smoke.py`、`tools/resource_browser_smoke.py` 和 `tools/planning_browser_smoke.py` 锁定，后续改动**不得破坏**：

- **深色侧栏单色契约**：侧栏背景为 `#101f35`（`rgb(16, 31, 53)`）；侧栏图标与设备剪影始终为单色 `#c3cee0`（`rgb(195, 206, 224)`），连 `.rail-nav:hover` 也只改变背景 `--rail-surface`，不得改变图标颜色；侧栏状态点保持 `#6bd4ad` / `#ffc66f` / `#fa9b8b`。
- **浅色内容与主机图标**：主内容面板白底 `#ffffff`；浅色行内主机图标 `.row-open .machine-icon` 为 `#456596`。
- **Canvas 描边契约**：`monitor.js` `drawChart` 网格线 `#e9f0ec`、`group-trends.js` 缺口斜线 `#aebcce` 与游标 `#496781`、`forced-colors` 下 `#000000` 描边，以及 `#trend-layout-split` 在强制色下 `outlineStyle === 'solid'`。
- **分配画布语义边框**：`.allocation-room` 为实线框，`.allocation-cluster` 为虚线框，`#allocation-viewport` 保持 `min-block-size: 420px`。
- **焦点保留**：快照轮询重建 DOM 后，焦点按原容器、控件类名与完整 dataset 恢复，不可落回错误按钮。

## 8. 新增组件 / 视图提交前检查清单

提交任何前端改动前，逐项核对：

1. **CSS 层级**：新样式已归入 `@layer tokens / base / layout / components / views / utilities` 对应层，无无层补丁块，无跨层覆写陷阱。
2. **令牌与色彩**：无硬编码杂色、无旧版绿色残留；中性/空闲状态保持蓝灰，状态均有文字说明。
3. **字号与缩放**：无固定 `px` 锁死根字号；新字号用 `rem` 令牌，文字容器用 `min-block-size`；`rem` 多列布局用 `rem`/`em` 容器断点并在 200% 根字号下验证无内容裁切；`index.html` 保留 `<meta name="text-scale" content="scale">`。
4. **表单与交互态**：所有 `input` / `select` / `textarea` 风格统一；悬停规则均带 `:not(:disabled, [aria-disabled="true"])`；开关态用 `aria-pressed` 或 `.seg`，选中行用 `aria-current="true"`；窄屏与粗指针下按钮及剥离控件均满足 `44×44px`。
5. **结构与图标**：导航图标用 `24×24` 单色内联 `<svg aria-hidden="true">`；页头用 `.page-title` + 双语化 `.eyebrow`；面板用 `.panel` + 通栏 `.panel-head`，无双重内边距。
6. **表格与窄屏**：窄屏无未隐藏 `<caption>` 竖排；内联筛选容器可换行；`320px..1440px` 中英文均为 0 横向溢出，无遮挡正文的移动端吸底栏。
7. **原生弹窗**：使用 `<dialog class="machine-dialog">` + `showModal()`，带 `aria-labelledby`、`44px` 表单控件与 `.dialog-actions` 底栏。
8. **无障碍偏好**：在 `forced-colors: active`、`prefers-contrast: more`、`prefers-reduced-motion: reduce` 与 `pointer: coarse` 下边界和命中区均可读可用。
9. **双语与文案**：新增可见文案已同时补齐中英文（`wattline/static/locales.js`）并通过 `node tools/test_i18n.cjs`。
10. **自动化与截图验证**：在仓库 `.venv` 中完整运行并通过以下检查（仅使用合成夹具，不触碰真实节点）：

```sh
for f in wattline/static/*.js; do node --check "$f"; done
node tools/test_i18n.cjs
.venv/bin/python -m pytest -q
.venv/bin/python tools/browser_smoke.py
.venv/bin/python tools/resource_browser_smoke.py
.venv/bin/python tools/planning_browser_smoke.py
OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate <change-id> --strict
git diff --check
```
