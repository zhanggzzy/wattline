# AN-415 实施验证

## 基线与范围

- 上游前置 `b15b1847f49366c35b6503c3698fed2a7b909cd0`。已审输入 `ede6a335ae18f0066fbef7a5fc7974071912bb27` 来自 AN-406 的 `AN-406-default-ssh-reviewed.bundle`，SHA-256 为 `f7692b773ff78e6ee601ec7210afc81c5e7c268556bb338256621c713577361d`。已验证 bundle 并以 fast-forward 导入专用 checkout。
- 实现提交 `9b6db8367c8c50702b81b1c5133eff9559e4a88a`。用 `git diff --stat ede6a335 9b6db83` 和 `git diff ede6a335 9b6db83 -- wattline tests tools` 定位运行时、用例和页面差异。追加的人机时间线变更可用 `git diff f0cb70e..HEAD -- wattline tests tools` 查看。
- 数据库从已审 v18 升到 v19，仅丢弃无效旧预览令牌并增加请求状态索引。保留绑定、已确认的队列任务、历史证据及失败状态，不对存量分配补发。独立复审前保持 change 活跃。

## 实际命令与结果

使用 Python 3.11.17、Google Chrome 158.0.8127.108，浏览器路由到合成 API/SQLite，其他验证只使用临时测试目录。

| 命令（仓库根目录） | 结果 |
| --- | --- |
| `.venv/bin/python -m pip install -e '.[test,browser-test,feishu]'` | 退出 0，安装测试、浏览器及飞书离线测试所需的可选依赖 |
| `.venv/bin/python -m pytest -q -rs` | 退出 0，241 通过，未跳过。1 条 Starlette TestClient 关于 httpx 的弃用提醒 |
| `.venv/bin/python -m pytest -q -rs tests/test_ssh_grants.py tests/test_allocations.py` | 退出 0，50 通过（专项） |
| `for f in wattline/static/*.js; do node --check "$f" || exit; done` | 退出 0 |
| `node tools/test_i18n.cjs` | 退出 0，729 条消息，键、占位符及引用一致 |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate auto-provision-assigned-ssh-keys --strict` | 退出 0 |
| `OPENSPEC_TELEMETRY=0 npx --offline @fission-ai/openspec@1.14.2 validate --all --strict` | 退出 0，1 个活动 change + 22 个主规范 |
| `git diff --check`、`git diff --cached --check` | 退出 0 |

四套浏览器脚本均退出 0。实际使用本机 Chrome 的可执行文件作为 `--browser` 参数，复现时将 `CHROME` 指向已安装的 Chrome/Chromium：

```sh
.venv/bin/python tools/browser_smoke.py --browser "$CHROME"
.venv/bin/python tools/resource_browser_smoke.py --browser "$CHROME"
.venv/bin/python tools/planning_browser_smoke.py --browser "$CHROME"
.venv/bin/python tools/ssh_grants_browser_smoke.py --browser "$CHROME" --screenshots ./an-415-pages
```

- 实际操作人员名单和人员详情分别登记公钥。机器配置中只点普通保存，三把公钥完成。画布编辑器保存草稿时无任务，提交后发一把。移除后记录仍在，人员和机器分别只显示一次关系。
- 未绑定机器保存成功并显示未下发原因。绑定表单无启用、已验证开关。托管机器的首次普通保存先核验受限入口、再发钥，无预览/确认。旧 API 返回 404。
- 本次未加样式层或外部运行时依赖。保留原生带名称弹窗和现有控件。双语检查、320px 弹窗、200% 根字号和强制色通过。检查了人员列表、人员详情、机器保存、机器历史、画布及共享时间线六张截图。

实际隔离 OpenSSH（镜像 `wattline-an386-test-ssh:local`，镜像 ID `sha256:bd97c45d51ca201fff0d76a07d09aab0cd65b1af5687626aabfe8b88ad82cc99`）：

```sh
docker run --rm --network none --user 0:0 --entrypoint python \
  --env PYTHONPATH=/candidate --env PYTHONDONTWRITEBYTECODE=1 \
  --mount "type=bind,src=$PWD,dst=/candidate,readonly" \
  wattline-an386-test-ssh:local /candidate/tests/fixtures/person_grant_openssh.py
```

退出 0，六组 PASS。用同一条受限平台公钥采集和下发，人员 RSA/SHA-2、ECDSA 与 Ed25519 各自登录，sshd 不启用 RSA/SHA-1。重复保存、移除及重新加入没有重复尝试或改写文件。画布触发的远端拒绝保留已保存分配并排除在「用过」外。错误主机指纹、不适格目标和不可信入口未写入。回复丢失后核对保留不确定状态，不报告成功或自动重发。

## 追加的人机时间线

- 使用同一人员从机器详情分配、下发、释放再分配。两侧「最近下发」仍为首次写入，「最近释放」仍为上一次分配结束。从任一侧打开的时间线均为两次分配、一次下发和一次释放。二次分配没有再发 SSH 请求。
- 浏览器核查两侧为同一组日期和时间线内容，以 API 每页两条验证游标下一页没有遗漏或重复。专项用例另外覆盖同名机器、人员重命名、旧分配开始日期不可知，以及历史重复回执不会虚构第二次写入。
- 仍使用同一个 SQLite 中的分配区间和 SSH 下发任务。只增加只读事件查询，未修改授权及远端写入流程。无法通过稳定身份关联的旧区间不补填日期。

## 交接边界

这是执行者自测，不是独立审查。测试没有连接真实节点、访问实例数据或生产凭据，也没有推送、合入、部署。浏览器证据为合成数据，不代表 Firefox 或 Safari 验证通过。AN-414 从 bundle 导入后独立复查，主规范同步和归档待审查后办理。
