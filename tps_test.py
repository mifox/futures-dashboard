# -*- coding: utf-8 -*-
"""
客户端 TPS (tokens per second) 实测脚本 — 走 OpenAI 兼容 streaming 接口
用法:
  python3 tps_test.py                       # 默认测 api.brain.orientsec.com.cn 上的 Orientsec/Qwen4-35B-A3B
  python3 tps_test.py --base URL --model M --key K
  python3 tps_test.py --prompt-file big.txt --max-tokens 512
指标:
  TTFT  首 token 延迟 (prefill 速度 = prompt_tokens / TTFT)
  解码 TPS = (completion_tokens - 1) / (末token到达 - 首token到达)   ← 生成速度
  端到端 TPS = completion_tokens / 总耗时                            ← 含 prefill
"""
import argparse, json, time, sys, urllib.request, urllib.error

def stream_chat(base, key, model, messages, max_tokens, temperature=0.7):
    url = base.rstrip('/') + '/chat/completions'
    body = json.dumps({"model": model, "messages": messages,
                       "max_tokens": max_tokens, "temperature": temperature,
                       "stream": True, "stream_options": {"include_usage": True}}).encode()
    # 若网关不支持 stream_options 会 400, 降级重试不带该字段
    req = urllib.request.Request(url, data=body, headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    t0 = time.perf_counter()
    ttft = None; n_chunks = 0; n_chars = 0; last = None  # 全部用客户端单调钟(部分网关 created 字段不可信)
    with urllib.request.urlopen(req, timeout=300) as r:
        for raw in r:
            line = raw.decode('utf-8').strip()
            if not line.startswith('data:'):
                continue
            data = line[5:].strip()
            if data == '[DONE]':
                break
            try:
                d = json.loads(data)
            except json.JSONDecodeError:
                continue
            if d.get('usage'):
                last = d['usage']
            for ch in d.get('choices', []):
                delta = ch.get('delta') or {}
                # content 和 reasoning(思维链) 都算生成 token
                piece = delta.get('content') or delta.get('reasoning')
                if piece:
                    if ttft is None:
                        ttft = time.perf_counter()
                    n_chunks += 1; n_chars += len(piece)
    t_end = time.perf_counter()
    return dict(ttft=ttft, t0=t0, t_end=t_end, total=t_end - t0,
                chunks=n_chunks, chars=n_chars, usage=last)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='http://api.brain.orientsec.com.cn/v1')
    ap.add_argument('--key', default=None)
    ap.add_argument('--model', default='Orientsec/Qwen4-35B-A3B')
    ap.add_argument('--prompt', default='请详细介绍一下中国期货市场的黑色金属产业链,包括上下游关系和主要品种。')
    ap.add_argument('--prompt-file', default=None)
    ap.add_argument('--max-tokens', type=int, default=512)
    ap.add_argument('--repeat', type=int, default=3)
    a = ap.parse_args()
    import os
    key = a.key or os.environ.get('ARK_API_KEY') or os.environ.get('OPENAI_API_KEY')
    prompt = open(a.prompt_file).read() if a.prompt_file else a.prompt
    msgs = [{"role": "user", "content": prompt}]
    print(f"base={a.base}  model={a.model}  max_tokens={a.max_tokens}  repeat={a.repeat}")
    print(f"{'#':>2} {'prompt_tok':>10} {'compl_tok':>9} {'TTFT(s)':>8} "
          f"{'解码TPS':>8} {'端到端TPS':>9} {'chunks':>7}")
    for i in range(a.repeat):
        try:
            r = stream_chat(a.base, key, a.model, msgs, a.max_tokens)
        except urllib.error.HTTPError as e:
            print(f"{i+1:>2} HTTP {e.code}: {e.read().decode()[:200]}")
            continue
        u = r['usage'] or {}
        pt, ct = u.get('prompt_tokens'), u.get('completion_tokens')
        if ct is None and r['chunks']:      # 网关不给 usage 时用 chunk 数粗估
            ct = r['chunks']
        decode_tps = (ct - 1) / (r['t_end'] - r['ttft']) if ct and r['ttft'] else None
        e2e = ct / r['total'] if ct else None
        ttft = r['ttft'] - r['t0'] if r['ttft'] else 0.0
        print(f"{i+1:>2} {pt or '?':>10} {ct or '?':>9} {ttft:>8.3f} "
              f"{decode_tps or 0:>8.1f} {e2e or 0:>9.1f} {r['chunks']:>7}")
        if not u:
            print('  (响应无 usage 字段, 按 chunk 粗估:', r['chars'], 'chars)')

if __name__ == '__main__':
    main()