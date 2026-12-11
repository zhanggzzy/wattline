# AN-417 实施验证

## 基线与审阅入口

- AN-406 上轮已审候选 `ef63f1f6da9f97fc8cff3d2a0afbea55b1a6505c`。父任务附件 `AN-406-auto-ssh-reviewed.bundle` 已经 CLI 下载、SHA-256 核对和 `git bundle verify`。输入哈希 `efe857574f728d81ff92a9003c2f30906e5c6ea29d62306f3af7e2b3bd8045e4`，上游前置 `b15b1847f49366c35b6503c3698fed2a7b909cd0`。
- 比较 `git diff ef63f1f6..HEAD -- wattline tests tools docs`。只有 `GrantStore.usage_timeline` 的读结果增加原区间元数据。写入证据筛选、游标排序与身份关联均保持不变。未改发钥、分配保存、撤销、授权、Canvas 或「使用安排」模块。
- [页面设计与截图索引](../../../docs/pair-usage-timeline-design.md)。附件为本地候选 bundle、导入说明、设计说明、四张实际截图及附加截图包。候选提交及输出哈希见附带的 `AN-417-delivery.md`。

## 实际命令和结果

正式复跑使用任务 `.venv` 的 Python 3.11.17、Node 26.11.0、OpenSpec 1.14.2、Playwright 1.66.0 和 Chromium Headless Shell 160.0.8195.19。浏览器使用合成数据、进程内 API/SQLite，未启动或连接真实服务。

| 命令（从仓库根目录） | 实测结果 |
| --- | --- |
| `uv venv --python 3.11 .venv`，`uv pip install --python .venv/bin/python -e '.[test,browser-test,feishu]'` | 退出 0，安装 33 个包（含本地可编辑包） |
| `.venv/bin/python -m pytest -q -rs` | 退出 0，241 passed，未跳过。17.62 秒，有 TestClient 的 httpx 弃用提醒 |
| `.venv/bin/python -m pytest -q -rs tests/test_ssh_grants.py tests/test_allocations.py` | 退出 0，50 passed |
| `for f in wattline/static/*.js; do node --check "$f" \|\| exit; done` | 退出 0，全部静态 JS |
| `node tools/test_i18n.cjs` | 退出 0，746 条消息，键、占位符及引用一致 |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate show-pair-usage-axis --strict` | 退出 0 |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate --all --strict` | 退出 0，23 项（1 个活动 change、22 个主规范） |
| `git diff --check`、`git diff --cached --check` | 退出 0 |

补充限制：初次用 Python 3.12.16 运行时，未安装可选飞书依赖，结果为 238 通过、2 跳过，采样调度用例 `test_settings_replace_sampler_without_overlap_and_disabled_hosts_stay_idle` 超时。用 `git archive ef63f1f6` 解出的原始基线和同一 3.12.16 环境单跑该用例也在测试的第三次采样等待处超时。未改变用例、采集逻辑或验收要求。按 AN-406 已审环境的 Python 3.11.17 安装可选依赖，全量无跳过通过。

### 四组浏览器回归

默认浏览器文件放在任务交付临时目录，实际命令如下：

```sh
export PLAYWRIGHT_BROWSERS_PATH="$PWD/../handoff/pw-browsers"
.venv/bin/python -m playwright install --only-shell chromium
.venv/bin/python tools/browser_smoke.py
.venv/bin/python tools/resource_browser_smoke.py
.venv/bin/python tools/planning_browser_smoke.py
.venv/bin/python tools/ssh_grants_browser_smoke.py --screenshots ../handoff/screens
```

- 四个脚本退出 0。主检查 `result=PASS`，Chromium 160.0.8195.19，`page_errors=[]`。资源、画布、使用安排的原有检查通过。
- SSH 页面实际保存分配、写入一个公钥、释放并再次分配。读回两个方向的摘要、时间列表和图完全相同。下发位置距第一次分配一分钟，距释放的刻度比例按九小时区间核算。重新分配未多出写入，释放未撤钥。
- 专项浏览器夹具验证重叠子轨、未知开始、不定日期、裁剪、同毫秒三次写入、52 个事件跨页、初次失败和旧页重试、空态。旧页失败后的游标及已加载记录不变。其极端时间数据是 HTTP 层合成载荷，真实 SQLite 另验证同一 span 的两页元数据一致。
- 中英文测试 320、390、515、730、850、975、1440 CSS px 无文档或弹窗横向滚动。在 850 CSS px 设 200% 根字号，中英文都使用同一个语义事件列表。粗指针下入口和关闭按钮最小 44×44 CSS px。键盘打开聚焦标题，加载旧页定位新增记录，Escape 和关闭返回原入口。
- 强制色下实线、虚线和菱形仍可分辨，Tab 焦点是独立外圈。测试同时模拟高对比与减少动画。未手动运行读屏软件，也未在 Safari、Firefox 或 Edge 单独跑这四套 Chromium 检查。

### 隔离 OpenSSH

复用已存在的镜像 `wattline-an386-test-ssh:local`，镜像 ID `sha256:bd97c45d51ca201fff0d76a07d09aab0cd65b1af5687626aabfe8b88ad82cc99`：

```sh
docker run --rm --network none --user 0:0 --entrypoint python \
  --env PYTHONPATH=/candidate --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$PWD,dst=/candidate,readonly" \
  wattline-an386-test-ssh:local /candidate/tests/fixtures/person_grant_openssh.py
```

退出 0，六组 PASS。覆盖固定主机身份、一个平台公钥用于采集及受限下发、真实人员密钥登录、失败保持已保存分配、不重复写、释放保留远端文件及双向「用过」。

## 交接

以上是执行者自测。独立复审、OpenSpec 同步和归档留给后续阶段。没有推送、合入、部署或访问真实节点。
