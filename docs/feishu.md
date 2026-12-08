# Feishu notification channels

Both channels are off when their configuration blocks are absent. Configure them separately in an owner-only startup JSON. Publishing changes take effect only after restart. Create owner-only (0600), non-symlink secret files readable by the Wattline service user. Never put secret values in JSON, commits, group messages or screenshots. Relative paths resolve from the startup config.

The following is a configuration fragment, not a live app or chat. Replace internal machine IDs and choose simple publication labels that are approved for recipients. Do not use host names, addresses, account names or sensitive labels.

~~~json
{
  "feishu": {
    "webhook": {
      "url_file": "secrets/feishu-webhook",
      "signing_secret_file": "secrets/feishu-signing-secret",
      "sustained_seconds": 60,
      "max_attempts": 4,
      "published": {"compute-01": "Compute A"}
    },
    "bot": {
      "app_id": "cli_example",
      "app_secret_file": "secrets/feishu-app-secret",
      "tenant_key": "exampleTenant",
      "bot_open_id": "ou_exampleBot",
      "groups": {"oc_exampleGroup": {"compute-01": "Compute A"}}
    }
  }
}
~~~

## Outbound alert webhook

Use a Feishu custom bot and the official HTTPS v2 hook. Prefer signing plus Feishu-side group restrictions where applicable. The worker will not follow redirects. The plain-text alert includes only an approved resource label, UTC observation time, phase and an incident reference. It omits private diagnoses, runtime names, login, assignee and configuration data.

Wattline requires repeated persisted abnormal observations at least `sustained_seconds` apart. A single observation or a timestamp-identical refresh never qualifies. The first enable or webhook URL change starts a new incident window without replaying older onsets. Keep the same URL to preserve pending entries and deduplication across restart. Turning the webhook off stops sending. Re-enabling the same unchanged URL resumes its stored window and retries. Removing a resource from the publication map suppresses its pending messages. After a successfully delivered onset, a verified recovery may send a separate notice. An intentional disable or removal is not recovery.

Attempts are reserved in SQLite before sending. Retries use 15 seconds, 30 seconds, then increasing delays (up to the configured attempt limit). The attempt count and next eligible time survive restart. The same incident/phase reference stays stable on each retry. A crash or response loss on the other side of a successful request can cause a duplicate, or omit a final recovery if onset success was never recorded. The custom webhook has no exactly-once contract. See the [official custom bot and signing guide](https://open.feishu.cn/document/client-docs/bot-v3/add-custom-bot?lang=zh-CN).

## Query with the application bot

Install the optional client using `python -m pip install '.[feishu]'`. Configure a tenant-internal application with bot capability, the permission to receive group messages that explicitly mention the bot and the ability to reply as the bot. Select the `im.message.receive_v1` event with the official outbound long connection delivery option. No inbound callback port, public webhook verification or additional workbench HTTP route is used. Wattline supervises the child SDK process, gives it only the bot configuration, and performs its own database work. The process separation is for lifecycle management, not an OS credential sandbox. See the [Feishu long connection guide](https://open.feishu.cn/document/ukTMukTMukTM/uYDNxYjL2QTM24iN0EjN/event-subscription-configure-) and [message FAQ](https://open.feishu.cn/document/uAjLw4CM/ukTMukTMukTM/reference/im-v1/guide/faq).

Allowlist internal testing groups first. Match the bot's actual app-scoped Open ID, the tenant and the group IDs. In a permitted group select the real bot mention, then send `状态` or `status`. Optionally follow it with one exact approved publication label. Plain text that resembles a mention and mentions of other bots do not qualify. Private chats, cross-tenant senders and events older than five minutes are ignored. An accepted message is identified by a short-lived digest, deduplicated across process restarts and gets at most one logical reply attempt. If delivery fails, send a new query. Only the published label, declared registration (已登记, 共享, 未登记), and the UTC query time are returned. Unknown and unpublished labels get the same reply. All members of that Feishu group can see the reply, so group publication is independent of Tailnet access.

Before using either lane in production, verify app permissions/publication, group policy and private credentials in the deployment session. Send a single approved synthetic fault and recovery and query from the designated test group. Confirm nonmembers, unlisted groups and misleading mentions are rejected. Source development tests use fake transports only, so these operator checks remain unverified here.
