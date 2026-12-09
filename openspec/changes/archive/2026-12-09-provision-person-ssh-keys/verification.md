# AN-384 实施自测

- 设计来源 AN-380 v1.3，SHA-256 `d0cd5c6bf8e99692147795e9861821cbe036cecf9842fc117b6d3558570a9e08`
- 基线 `c2b7c7f3268a038300bd1b89789bc7c07d3d07ca`
- 交接的确切候选、树哈希和 Git bundle 校验记录随 AN-384 附件提供。本记录不是 AN-383 的独立审查。

| 命令 | 结果 |
| --- | --- |
| `.venv/bin/python -m pytest -q -rs` | exit 0，210 passed，1 warning，0 skipped |
| `for f in wattline/static/*.js; do node --check "$f" \|\| exit; done` | exit 0 |
| `node tools/test_i18n.cjs` | exit 0，691 文案键、占位符与回退检查通过 |
| `python tools/browser_smoke.py --browser <Chromium>` | exit 0，原有注册、布局、人员和分配回归通过 |
| `python tools/resource_browser_smoke.py --browser <Chromium>` | exit 0，资源视图和设置回归通过 |
| `python tools/planning_browser_smoke.py --browser <Chromium>` | exit 0，分配画布与排程回归通过 |
| `python tools/ssh_grants_browser_smoke.py --browser <Chromium>` | exit 0，登记、目标绑定、精确预览取消/确认、核对和中英文窄屏交互通过 |
| 隔离 Linux OpenSSH，运行 `tests/fixtures/person_grant_openssh.py` | exit 0，真实公钥认证、受限命令、错误主机固定校验、外部条目与平台条目共存、原子落盘后回执丢失及只读核对通过 |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate provision-person-ssh-keys --strict` | exit 0，change valid |
| 同一 CLI `validate --specs --strict` | exit 0，19 passed，0 failed |
| `git diff --check` / `git diff --cached --check` | exit 0，无输出 |

验证方法与隔离夹具命令见 [Person SSH grants](../../../docs/person-ssh-grants.md)。Python 3.11.17，浏览器 Chrome 158.0.8127.108，Playwright 1.65.3，容器 OpenSSH 9.2。Python 测试含 28 项 SSH 专项。一次与多个浏览器检查并行的回归运行在既有 ManualTime 调度用例超时。关闭浏览器检查后串行完整复跑 210 项通过，未改该用例或验收条件。环境加入项目已有的 Feishu 测试可选依赖后无跳过。

仅用了临时 SQLite、合成密钥、浏览器进程内 API 及无外部网络的 OpenSSH 容器。UI 测试用模拟远端回执，真实 SSH 由单独夹具测试。未使用真实节点、凭据或 SSH 账号。可信网络访问范围、真实宿主运维配置、部署升级和非 Chromium 浏览器不在本次自测范围。保留独立审查任务，未归档。
