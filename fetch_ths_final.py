#!/usr/bin/env python3
"""最终轮抓取: 全部品种用 h5 真实合约, 保存 raw, -u 无缓冲输出."""
import json, subprocess, sys, time
import urllib.request
from websocket import create_connection

H5 = '/home/orientlab/ruijian/factorlab/bundle/futures.h5'
PORT = 9348
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      'Chrome/120 Safari/537.36')
OUT = '/home/orientlab/futurebasic/_ths_intro.json'

import h5py
f = h5py.File(H5, 'r')
keys = set(f.keys())
syms = sorted(k[:-2] for k in keys if k.endswith('99') and len(k) > 2)

CFFEX_SYMS = {'IF','IH','IC','IM','T','TF','TS','TL'}
def best_contract(v):
    pre = v.upper()
    cands = [k for k in keys if k.startswith(pre) and len(k) == len(pre)+4
             and k[len(pre):].isdigit()]
    cands.sort(reverse=True)
    if not cands: return None
    # 中金所品种页面需要大写合约代码
    return cands[0] if v in CFFEX_SYMS else cands[0].lower()

try:
    done = json.load(open(OUT))
except Exception:
    done = {}
# 只保留已有"交易所"且 intro/raw 结构正常的
done = {k: v for k, v in done.items() if v.get('contract', {}).get('交易所')}

todo = [v for v in syms if v not in done]
print('已完成:', len(done), '待抓:', len(todo), flush=True)

proc = subprocess.Popen(['chromium', '--headless=new', '--no-sandbox', '--disable-gpu',
                         f'--remote-debugging-port={PORT}', f'--user-agent={UA}', 'about:blank'],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
for _ in range(30):
    try:
        json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=2)); break
    except Exception:
        time.sleep(0.5)

tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json'))
page = [t for t in tabs if t['type'] == 'page'][0]
ws = create_connection(page['webSocketDebuggerUrl'], timeout=60)
_id = [0]

def cmd(m, **p):
    _id[0] += 1
    ws.send(json.dumps({'id': _id[0], 'method': m, 'params': p}))
    t0 = time.time()
    while time.time() - t0 < 45:
        try:
            r = json.loads(ws.recv())
        except Exception:
            return None
        if r.get('id') == _id[0]:
            return r
    return None

def ev(js):
    r = cmd('Runtime.evaluate', expression=js, returnByValue=True)
    if not r:
        return None
    return r.get('result', {}).get('result', {}).get('value')

cmd('Page.enable'); cmd('Runtime.enable')
sys.path.insert(0, '/home/orientlab/futurebasic')
from fetch_ths_intro import parse_intro

for n, v in enumerate(todo):
    ct = best_contract(v)
    if not ct:
        print(f'[{n+1}/{len(todo)}] {v} 无合约, 跳过', flush=True); continue
    ok = False
    for attempt in range(2):
        try:
            ws.settimeout(50)
            cmd('Page.navigate', url=f'https://fupage.10jqka.com.cn/industry-chain/index.html?pc=ths&code={ct}')
            time.sleep(8)
            r = ev("""(function(){const el=[...document.querySelectorAll('div.tab')].find(e=>e.textContent.trim()==='品种简介');
              if(!el) return 'notab'; el.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true})); return 'ok';})()""")
            if r != 'ok':
                continue
            txt = None
            for w in (4, 5, 6, 8):
                time.sleep(w)
                i = ev("document.body.innerText.indexOf('合约简介')")
                if i is not None and i >= 0:
                    txt = ev("document.body.innerText"); break
            if txt:
                parsed = parse_intro(txt)
                if parsed and parsed['contract'].get('交易所'):
                    done[v] = parsed
                    print(f'[{n+1}/{len(todo)}] {v} {parsed["contract"]["交易品种"]} OK', flush=True)
                    ok = True
                    break
                else:
                    print(f'[{n+1}/{len(todo)}] {v} 解析缺字段, 重试', flush=True)
            else:
                print(f'[{n+1}/{len(todo)}] {v} 暂无数据({ct}), 重试', flush=True)
        except Exception as e:
            print(f'[{n+1}/{len(todo)}] {v} 异常 {e}', flush=True)
            try:
                ws = create_connection(page['webSocketDebuggerUrl'], timeout=60)
                cmd('Runtime.enable')
            except Exception:
                pass
    if not ok:
        done[v] = {'contract': {}, 'intro': {}, 'raw': '', 'failed': True}
    with open(OUT, 'w') as fp:
        json.dump(done, fp, ensure_ascii=False, indent=1)

print('完成, 累计', len(done), flush=True)
proc.terminate()