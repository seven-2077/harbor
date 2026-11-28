# -*- coding: utf-8 -*-
"""stream_client.py —— 流式调用（绕开供应商 524/超时：非流式长回答会被网关掐断，流式不会）。

首字可能等 3-4 分钟（推理阶段），随后逐步输出；总时长 3-6 分钟/场景。
"""
import os
import time

from openai import OpenAI

_client = None
_hard_deadline = 900          # 单次调用硬上限（秒）


def client():
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.environ["OPENAI_API_KEY"],
                         base_url=os.environ.get("OPENAI_BASE_URL"), timeout=600)
    return _client


def chat_stream(messages, temperature=0.3, max_tokens=32000, deadline=None):
    """返回 (文本, usage_like)。流式中断时返回已收到的部分。"""
    deadline = deadline or _hard_deadline
    t0 = time.time()
    buf, usage = [], {}
    stream = client().chat.completions.create(
        model=os.environ["AGENT_MODEL"], messages=messages,
        temperature=temperature, max_tokens=max_tokens, stream=True,
        stream_options={"include_usage": True})
    for chunk in stream:
        try:
            if chunk.choices and chunk.choices[0].delta.content:
                buf.append(chunk.choices[0].delta.content)
        except Exception:  # noqa: BLE001
            pass
        u = getattr(chunk, "usage", None)
        if u:
            usage = {"prompt_tokens": getattr(u, "prompt_tokens", None),
                     "completion_tokens": getattr(u, "completion_tokens", None),
                     "total_tokens": getattr(u, "total_tokens", None)}
        if time.time() - t0 > deadline:
            break
    usage["seconds"] = round(time.time() - t0, 1)
    usage["chars"] = len("".join(buf))
    usage["truncated"] = time.time() - t0 > deadline
    return "".join(buf), usage
