# -*- coding: utf-8 -*-
"""OpenAI 兼容客户端。API Key / Base URL / 模型名全部从环境变量读取，绝不硬编码。

关键工程细节（真实踩坑记录，2026-11-28）：
  deepseek-v4.1-flash-eco 是“先推理后回答”的模型，reasoning_tokens 计入 max_tokens。
  若 max_tokens 给得太小（如 2000），推理就会把额度耗尽，服务端返回 choices=[] 且
  finish_reason 缺失 —— 客户端表现为 IndexError: list index out of range。
  因此这里：
    1) 默认 max_tokens 放大到 32000；
    2) 检测到 choices 为空时自动翻倍 max_tokens 并追加“直接输出，勿冗长推理”提示后重试；
    3) 每轮 token 用量与失败原因全部记录，便于审计。
"""
import os
import time

from openai import OpenAI

client = OpenAI(
    api_key=os.environ["OPENAI_API_KEY"],
    base_url=os.environ.get("OPENAI_BASE_URL"),
)
MODEL = os.environ["AGENT_MODEL"]  # deepseek-v4.1-flash-eco
MAX_TOKEN_CAP = 64000

TIGHT_HINT = ("\n\n【输出纪律】上文要求的内容请直接输出成品，禁止逐条自我辩论式推理；"
              "如内容较长，请直入主题。")


def _once(messages, temperature, max_tokens):
    resp = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    rd = getattr(resp.usage, "completion_tokens_details", None)
    usage = {
        "prompt_tokens": getattr(resp.usage, "prompt_tokens", None),
        "completion_tokens": getattr(resp.usage, "completion_tokens", None),
        "reasoning_tokens": getattr(rd, "reasoning_tokens", None) if rd else None,
        "total_tokens": getattr(resp.usage, "total_tokens", None),
        "max_tokens_used": max_tokens,
        "empty_choices": len(resp.choices) == 0,
    }
    if not resp.choices:
        return None, usage
    return (resp.choices[0].message.content or ""), usage


def chat(messages, temperature=0.7, max_tokens=32000, retries=4):
    """带指数退避 + 空回复自动扩容的对话，返回 (文本, usage_dict)。"""
    last_err = None
    cur_msgs = list(messages)
    mt = max_tokens
    used_total = 0
    for attempt in range(retries):
        try:
            txt, usage = _once(cur_msgs, temperature, mt)
            used_total += (usage.get("total_tokens") or 0)
            usage["tokens_this_call_sum"] = used_total
            if txt is None or not txt.strip():
                # reasoning 吃光了额度：扩容 + 收紧推理
                last_err = RuntimeError(f"empty_choices(max_tokens={mt}, "
                                        f"reasoning={usage.get('reasoning_tokens')})")
                print(f"  [warn] 第{attempt+1}次返回空 choices（max_tokens={mt}, "
                      f"reasoning={usage.get('reasoning_tokens')}）；扩容后重试")
                mt = min(mt * 2, MAX_TOKEN_CAP)
                if TIGHT_HINT not in "".join(m.get("content", "") for m in cur_msgs):
                    cur_msgs = cur_msgs[:-1] + [
                        {"role": cur_msgs[-1]["role"], "content": cur_msgs[-1]["content"] + TIGHT_HINT}
                    ]
                time.sleep(3)
                continue
            usage["total_tokens"] = used_total
            return txt, usage
        except Exception as e:  # noqa: BLE001
            last_err = e
            wait = 5 * (2 ** attempt)
            print(f"  [warn] 第{attempt+1}次调用失败: {type(e).__name__}: {str(e)[:200]}；{wait}s 后重试")
            time.sleep(wait)
    raise RuntimeError(f"调用失败（已重试{retries}次）: {last_err}")
