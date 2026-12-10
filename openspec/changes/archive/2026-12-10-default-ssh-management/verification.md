# AN-411 实施验证

基线为父任务审查附件中的 `603cf58610a973d69f2c6f07bb481246d95888d7`，附件 SHA-256 为 `a799427156ed572229e079b77300f4b3da86c2aa75573453ea30dbc90c546d08`。在任务专用 checkout 验证附件后导入。候选是本文件所属的 AN-411 提交，完整 SHA、bundle 哈希和导入步骤见任务交付附件。

## 实际差异

- SSH 目标 PUT 只收主机、端口、账号和可信主机公钥。表单不再显示或发送验证勾选，服务端仍用固定主机钉扎和平台钥检查只读入口，成功后才保存绑定。首次显式预览可直接复用已登记的托管目标和可信主机公钥。普通保存、只读查询和预览均不发人员钥匙。
- 移除旧配置特判、v17 改名和清理桥、旧独立 helper 入口和 AN-380 探针前缀白名单。当前结构直接创建，保留 v18 台账读写、通用的 v16 及以前迁移、人员钥匙停用、挂起/冲突、人工核对和可能已发送态恢复。旧 v17 不受支持，拒绝打开而不清空其用户数据。
- 调整 README、运维说明及本 change 的规范 delta。归档记录未改，等待 AN-410 独立审查后再同步和归档。

## 命令与结果

Python 3.11.17，Node 26.11.0，Chrome 158.0.8127.108，OpenSpec 1.14.2。以下检查均为退出码 0。

```sh
.venv/bin/python -m pip install -e '.[test,browser-test,feishu]'
.venv/bin/python -m pytest -q -rs -o faulthandler_timeout=25
# 242 passed, 1 warning (既有 Starlette/httpx 弃用警告)
node tools/test_i18n.cjs
# PASS: 713 message keys
for f in wattline/static/*.js; do node --check "$f" || exit; done
OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate default-ssh-management --strict
# Change 'default-ssh-management' is valid
OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate --specs --strict
# Totals: 22 passed, 0 failed
git diff --check
git diff --cached --check
```

浏览器通过以下四组 smoke。SSH 专项以真实浏览器 UI、进程内 API、临时 SQLite 和模拟 SSH 运行。检查默认可进入 SSH 管理、填写目标信息无需勾选、托管目标无需填写表单即可首次预览、取消不生成作业、确认后写入证据、双语、320/1440 视口、强制色和现有台账操作。截图另附。

```sh
browser_bin='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
for check in browser_smoke resource_browser_smoke planning_browser_smoke; do
  .venv/bin/python "tools/$check.py" --browser "$browser_bin" || exit
done
.venv/bin/python tools/ssh_grants_browser_smoke.py --browser "$browser_bin" --screenshots ../an411-evidence
```

真实 OpenSSH 在 Docker `--network none` 的仅回环网络运行。镜像 `wattline-an386-test-ssh:local`，ID `sha256:bd97c45d51ca201fff0d76a07d09aab0cd65b1af5687626aabfe8b88ad82cc99`。没有发布端口或访问外部 sshd，所有钥匙均为临时生成。

```sh
docker run --rm --network none --user 0:0 --entrypoint python \
  --env PYTHONPATH=/candidate --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$PWD,dst=/candidate,readonly" \
  wattline-an386-test-ssh:local /candidate/tests/fixtures/person_grant_openssh.py
```

实际通过的结果

- 全新单平台授权可识别主机、一次采集和复用会话采集。采集专用机器仍可采集但无下发路径。重复平台授权被拒绝，受限平台钥不能开 shell 或远程转发。
- 用实际采样获得 host-scope 后，默认可进入管理，无需 PUT 或声明核验即可生成首个预览。仅保存分配和生成预览不创建授权文件。未采集验证、错误钉扎及未授权的目标保存、预览和确认均不写入。
- 确认后真实 worker 写入并回读，机器和人员台账一致。Ed25519、ECDSA、RSA/SHA-2 人员使用自己的私钥独立登录。平台授权始终一条，人工条目逐字节保持，sshd 算法策略不变。
- 另用临时配置和 SQLite 验证旧字段作为未知项拒绝、v17 拒绝且人名和旧列仍在。用 `git show b15b184:wattline/host_probe.py` 的基线脚本确认旧 controller 前缀不再接受。不是旧版迁移回归。

本次是执行者自测。浏览器覆盖 Chrome，OpenSSH 覆盖隔离 Debian Linux，未接触真实机器、生产配置或凭据，未推送、合入或部署。
