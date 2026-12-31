#!/usr/bin/env python3
"""第三轮: 失败品种用大写合约代码重试."""
import json, subprocess, sys, time
import urllib.request
from websocket import create_connection

H5 = '/home/orientlab/ruijian/factorlab/bundle/futures.h5'
PORT = 9352
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      'Chrome/120 Safari/537.36')
OUT = '/home/orientlab/futurebasic/_ths_intro.json'

import h5py
f = h5py.File(H5, 'r')
keys = set(f.keys())

d = json.load(open(OUT))
fail = [k for k, v in d.items() if not v.get('contract', {}).get('交易所')]
print('重试:', len(fail), fail, flush=True)

def pick(v):
    """挑该品种存在的合约, 大写字母+数字部分, 从新到旧返回前几个候选."""
    pre = v.upper()
    cands = [k for k in keys if k.startswith(pre) and len(k) == len(pre)+4
             and k[len(pre):].isdigit()]
    cands.sort(reverse=True)
    return cands[:4]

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

# 中金所品种字段不同(合约标的/合约乘数), parse_intro 的 LABELS 需扩展
CFFEX = {'IF','IH','IC','IM','T','TF','TS','TL'}

for n, v in enumerate(fail):
    cands = pick(v)
    got = False
    for ct in cands:
        try:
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
                c = parsed['contract'] if parsed else {}
                if c.get('交易所') or c.get('合约标的'):
                    d[v] = parsed
                    nm = c.get('交易品种') or c.get('合约标的', '?')
                    print(f'[{n+1}/{len(fail)}] {v} {nm} OK ({ct})', flush=True)
                    got = True
                    break
        except Exception as e:
            print(f'[{n+1}] {v} 异常 {e}', flush=True)
            try:
                ws = create_connection(page['webSocketDebuggerUrl'], timeout=60)
                cmd('Runtime.enable')
            except Exception:
                pass
    if not got:
        print(f'[{n+1}/{len(fail)}] {v} 仍无数据', flush=True)
    with open(OUT, 'w') as fp:
        json.dump(d, fp, ensure_ascii=False, indent=1)

ok = sum(1 for v in d.values() if v.get('contract', {}).get('交易所') or v.get('contract', {}).get('合约标的'))
print('完成, 有效:', ok, flush=True)
proc.terminate()