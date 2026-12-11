# 人机时间线与 SSH 页面设计

AN-417 按 AN-406 已确认的效果稿实现。人员与机器的「用过」仍只表示 Wattline 有实际写钥证据，不等于当前分配或能登录。

## 入口与状态

| 位置 | 页面内容与数据 | 空、加载、失败及操作边界 |
| --- | --- | --- |
| 人员名单，每行「编辑 SSH 公钥」 | 打开原生弹窗；维护跟随人员的一把或多把公钥，显示指纹、备注、启停。详情复用同一个登记表单。 | 未登记显示空态；详情请求完成前不渲染表单，失败或公钥无效时显示错误。无管理权限只读。编辑本身不会给已有分配补发，不接受私钥。 |
| 人员详情，「用过的机器」 | 点姓名或历史机器数进入。每台机器一行，最近下发来自实际写入，最近释放来自这对人机最后一次分配结束，未知显示「—」。 | 没有写入证据时为空；读取失败与空清单不同。放在 SSH 公钥登记及台账之前。查看时间线只读，不在行内发钥或撤钥。 |
| 机器详情，「SSH 公钥与台账」→「用过的人员」 | 每个人一行，与人员详情显示同一对的最近下发、最近释放和时间线入口。与当前使用人、目标绑定、台账分开。 | 未完成、失败、仅外部授权或仅当前分配都不进入「用过」。不把目标配置或人工核对做成第二道发钥确认。 |
| 任一「查看时间线」 | 同一原生弹窗。顶部分配条和下发点共享刻度；下面按时间由新到旧列出精确日期与类型。 | 加载有状态文本；没有返回事件时有独立空态；失败可重试并保留已加载记录。有旧页时在图上方标明，列表底部继续加载，游标不会因失败推进。没有新导航或写操作。 |
| 机器详情保存使用人 / 画布提交草稿 | 复用各自的 `role="status"` 区域。机器在配置弹窗及详情反馈。画布在提交操作旁汇总反馈。分配保存和下发处理分开报告。 | 没有报告时不显示；排队/发送中、成功写入、已处理、外部已有、失败、不确定分别显示。只移除不撤钥；不另加预览、确认、开关或重发按钮。 |

## 读图

- 日期刻度与比例取自实际记录，使用浏览器时区并显示时区。刻度以浏览器本地日界对齐，列表保留含时分秒（有记录时含毫秒）的 `<time datetime>`。图用本次已加载的窗口，不把早于窗口的未载入事件解释成不存在。
- 实线区间的末端是记录中的释放。虚线区间尚无已记录释放，右边止于图的边界，不是释放时间。区间遇到显示边界用点线边提示。没有已知开始时只标记有记录的释放，不从最早刻度补画区间；无可定位日期的分配会单独注明。
- 菱形只表示实际写入，重分配不必然多一个点。完全同时的写入合并成一个带计数的标记，列表保留每次写入。不同区间重叠会拆成子轨，不按事件相邻或名称猜配对。
- 图本身不接受焦点，等价列表一直存在。容器不足 33rem 时只显示列表。打开聚焦到标题，Escape 或「关闭」回到原按钮；读下一页后焦点落到第一条新增记录。触控按钮至少 44×44 CSS px。

## 复用与规范

- 取法 `wattline/static/schedule.js` 中 `paintSchedule` 的比例定位、日期边界、并行区间轨和列表退路；视觉对照 `monitor.css` 的 `.schedule-axis`、`.schedule-lane`、`.schedule-block`。不改「使用安排」。
- 对照 Wattline [设计系统 §8](frontend-design-system.md)及 OpenSpec `frontend-design-system`。时间线样式留在 `components` 和 `utilities`，复用蓝灰令牌、通栏 `.panel-head`、`.panel-body`、原生 `.machine-dialog`、`.dialog-actions`、`.control` 及全局焦点环。人员名册表格的表头和公钥操作允许换行，避免大字号撑宽页面。保留根字号缩放入口，未增加表单、图标、框架或运行时依赖。
- 按固定 [Modern Web Guidance v1.0.4](https://github.com/GoogleChrome/modern-web-guidance/releases/tag/v1.0.4) 的 [Dialog](https://github.com/GoogleChrome/modern-web-guidance/blob/v1.0.4/skills/modern-web-guidance/guides/ui-components/dialog.md) 使用原生模态、命名及返回焦点，按 [Form Factor Adaptation](https://github.com/GoogleChrome/modern-web-guidance/blob/v1.0.4/skills/modern-web-guidance/guides/user-experience/form-factor-adaptation.md) 和 [Text Layout](https://github.com/GoogleChrome/modern-web-guidance/blob/v1.0.4/skills/modern-web-guidance/guides/visual-design/improve-text-layout-and-legibility.md) 用容器和相对字号重排。状态不用颜色单独表达，强制色用系统边框而非背景填色保留形状，高对比复用令牌，遵循 [Motion](https://github.com/GoogleChrome/modern-web-guidance/blob/v1.0.4/skills/modern-web-guidance/guides/ui-behaviors/motion.md) 的静态行为。页面新增文本均有双语资源。

## 截图及复现

验收图是 Chromium 运行实际应用所截（临时 SQLite、合成数据、无真实远端），不是效果稿。附件 `AN-417-timeline-wide.png`（1440px，机器侧打开）、`AN-417-timeline-narrow.png`（390px，人员侧打开）、`AN-417-machine-entry.png`、`AN-417-person-entry.png`。证据包另含人员列表编辑、机器保存和画布提交后的页面截图。

用 `.venv/bin/python tools/ssh_grants_browser_smoke.py --screenshots artifacts/an-417` 生成。测试与实测范围见 [变更验证](../openspec/changes/show-pair-usage-axis/verification.md)。
