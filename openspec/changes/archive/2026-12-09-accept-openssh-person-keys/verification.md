# AN-386 实施自测

变更 `accept-openssh-person-keys`。使用已审查并归档的 AN-380 基线
`6da58573c882cd9e03cdf1892d0498e06ed49f42`，其可导入基线前置提交为
`c2b7c7f3268a038300bd1b89789bc7c07d3d07ca`。导入前核对 AN-380 bundle 的
SHA-256 为 `78bb1848b033571ad7a3bcaf9f23c1888f12579a8ef11fe2a71a1f40537f3d50`，
Git bundle 校验通过且引用指向该已审查提交。

## 执行结果

- `.venv/bin/python -m pytest -q`，退出 0，`214 passed, 1 warning in 12.74s`。
  唯一警告为现有 Starlette TestClient 使用 httpx 的弃用提示。覆盖 RSA（含本机
  OpenSSH 允许的 1024 位旧钥匙）、Ed25519、ECDSA、重复／跨人归属、混合人工来源
  与平台台账、合法证书只在既有人工来源读取、私钥／多行／证书／选项／损坏内容
  不回显、OpenSSH 跳过损坏记录时拒绝写入、旧 Ed25519 队列重开及原有 SQLite
  迁移、分配／台账／受限写入回归。
- `for f in wattline/static/*.js; do node --check "$f" || exit; done`，退出 0。
  `node tools/test_i18n.cjs`，退出 0，`PASS: 691 message keys, placeholder parity, references, interpolation, Intl, persistence, fallback, blocked storage`。
- `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate accept-openssh-person-keys --strict`，退出 0，`Change 'accept-openssh-person-keys' is valid`。
  同版 CLI 的 `validate --specs --strict` 退出 0，`20 passed, 0 failed`。只提交新 delta，未同步主规范或重开旧归档。
- `git diff --check` 与 `git diff --cached --check`，退出 0，无输出。

### 浏览器

各项从仓库根目录执行，均使用本机 Chromium。

```sh
CHROMIUM='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
for tool in browser_smoke resource_browser_smoke planning_browser_smoke ssh_grants_browser_smoke; do
  .venv/bin/python "tools/$tool.py" --browser "$CHROMIUM" || exit
done
```

四项均退出 0。

- `browser_smoke` 返回 `result: PASS`、`page_errors: []`。覆盖注册、人员、
  分配、布局，以及合成坏档案触发 `EOFError` 后恢复并重试的分支。
- `resource_browser_smoke` 返回资源视图与 SSH 采集配置两项 `PASS`。
- `planning_browser_smoke` 返回分配画布和排程两项 `PASS`。
- `ssh_grants_browser_smoke` 返回 `PASS: RSA paste (no upload) and bilingual invalid-key feedback`，
  同时覆盖 320px 窄屏、强制色彩、精确预览取消与确认、双向台账和手动核对。
  浏览器测试模拟远端回执。首次跑英文反馈时夹具未从机器详情返回总览，补上页面导航后通过。

### 隔离 Linux OpenSSH

从仓库根目录执行，夹具仅监听容器回环，无公开端口，挂载候选为只读。

```sh
docker run --rm --network none --user 0:0 --entrypoint python \
  --env PYTHONPATH=/candidate --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$PWD,dst=/candidate,readonly" \
  wattline-an386-test-ssh:local /candidate/tests/fixtures/person_grant_openssh.py
```

退出 0，夹具输出：

```text
PASS: nondefault port, verified host and separate identity, restricted command, real grant login, external options and coexistence, malformed source, read-only absence, path checks, and lost receipt after real write
PASS: API registration, exact preview, real worker and bilateral ledger, mixed-key read-back, signed login (rsa-sha2-512, ECDSA, Ed25519), and unchanged sshd policy (no ssh-rsa)
```

第二项经过真实 HTTP 路由、SQLite 确认事务、worker、受限 SSH 写入、读取回执及两侧
台账。新 RSA 和 ECDSA 钥匙在写入前均不能登录，写入后实际登录成功。RSA 客户端
调试日志确认签名用 `rsa-sha2-512`，夹具 `sshd -T` 的生效策略包含两个 RSA/SHA-2
签名且不含 `ssh-rsa`。未设置服务端算法例外。原 Ed25519 授权文件前缀保留，人工
授权文件逐字节未变。首次夹具试跑定位了两处断言条件（错误主机固定校验需使用同类
主机钥匙，Debian OpenSSH 9.2 的签名算法日志需要 `-vvv`），修正夹具后整条链路重跑通过。

## 环境与范围

- 本机 Python 3.11.17、OpenSSH 10.3p1、Chrome 158.0.8127.108、
  Playwright 1.65.3、Node v26.11.0、OpenSpec 1.14.2。
- 夹具为 arm64 Debian Linux，OpenSSH 9.2p1 Debian-2+deb12u10，
  httpx 0.29.0。实际镜像 ID 为
  `sha256:bd97c45d51ca201fff0d76a07d09aab0cd65b1af5687626aabfe8b88ad82cc99`。
  可按 `docs/person-ssh-grants.md` 从 Wattline 运行时镜像重建，安装
  `openssh-server` 及 `httpx>=0.28.1,<1`。
- 只使用合成人员、公私钥、临时数据库和回环 SSH。未使用真实凭据、节点、网络策略
  或部署环境。未测试硬件安全密钥、非 Chromium 浏览器或 OpenSSH 发行版本矩阵。
  版本可识别的公钥类型不同，目标 helper 与 sshd 仍须支持相应格式和登录策略。
- 本记录为执行者自测。独立复审未执行，变更保留活动状态。
