"""Isolate the official SDK's blocking loop from the ASGI application."""
from contextlib import redirect_stdout
import hashlib
import json
import os
import queue
import sys
import threading
import time

from .feishu import event_query
from .feishu_config import BotSettings, secret


def reply_request(lark, message, text):
    body = (lark.im.v1.ReplyMessageRequestBody.builder().msg_type('text')
            .content(json.dumps({'text':text}, ensure_ascii=False))
            .uuid(hashlib.sha256(message.encode()).hexdigest()[:32]).build())
    return lark.im.v1.ReplyMessageRequest.builder().message_id(message).request_body(body).build()


def run(config, stdin, wire):
    import lark_oapi as lark

    owner = os.getppid()
    if owner == 1:
        return
    app_secret = secret(config.app_secret_file)
    client = (lark.Client.builder().app_id(config.app_id).app_secret(app_secret)
              .domain(lark.FEISHU_DOMAIN).timeout(5).log_level(lark.LogLevel.ERROR).build())
    pending = queue.Queue(maxsize=16)

    def handler(data):
        if query := event_query(data, config, time.time_ns()//1_000_000):
            try:
                pending.put_nowait(query)
            except queue.Full:
                pass

    def exchange():
        while True:
            item = pending.get()
            try:
                wire.write(json.dumps(item).encode()+b'\n')
                wire.flush()
                raw = stdin.readline(8192)
                if not raw:
                    os._exit(1)
                text = json.loads(raw)
            except (OSError, ValueError):
                os._exit(1)
            if isinstance(text, str):
                try:
                    # At most one logical attempt per message. A new query can
                    # be sent if sending fails or the worker is interrupted.
                    client.im.v1.message.reply(reply_request(lark, item['message'], text))
                except Exception:
                    pass

    def watch_parent():
        while os.getppid() == owner:
            time.sleep(1)
        os._exit(1)

    events = (lark.EventDispatcherHandler.builder('', '', lark.LogLevel.ERROR)
              .register_p2_im_message_receive_v1(handler).build())
    connection = lark.ws.Client(config.app_id, app_secret, domain=lark.FEISHU_DOMAIN,
                                event_handler=events, log_level=lark.LogLevel.ERROR)
    threading.Thread(target=exchange, daemon=True).start()
    threading.Thread(target=watch_parent, daemon=True).start()
    connection.start()


if __name__ == '__main__':
    pipe = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        run(BotSettings.model_validate_json(sys.stdin.buffer.readline(262144)), sys.stdin.buffer, pipe)
