#!/usr/bin/env python3
"""批量抓取同花顺产业链图布局 (schema 同 _ths_chain_ao.json)."""
import json, subprocess, sys, time
import urllib.request
from websocket import create_connection

H5 = '/home/orientlab/ruijian/factorlab/bundle/futures.h5'
PORT = 9364
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      'Chrome/120 Safari/537.36')
OUT = '/home/orientlab/futurebasic/_ths_chain.json'

import h5py
f = h5py.File(H5, 'r')
keys = set(f.keys())
syms = sorted(k[:-2] for k in keys if k.endswith('99') and len(k) > 2)

JS_EXTRACT = """(function(){
  const c=document.querySelector('.info-chart');
  if(!c) return null;
  const out={boxes:[], nodes:[]};
  c.querySelectorAll('.info-box,.info-button').forEach(e=>{
    const o={name:e.textContent.trim(),
      kind:e.classList.contains('info-box')?'box':'node',
      cur:e.classList.contains('current'),
      color:(e.className.match(/info-box (\\w+)/)||[])[1]||'',
      top:parseFloat(e.style.top)||0, left:parseFloat(e.style.left)||0,
      w:parseFloat(e.style.width)||0, h:parseFloat(e.style.height)||0};
    (o.kind==='box'?out.boxes:out.nodes).push(o);
  });
  return out;
})()"""

try:
    done = json.load(open(OUT))
except Exception:
    done = {}
# 只重试没有图的
todo = [v for v in syms if not (done.get(v) or {}).get('nodes')]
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

CFFEX = {'IF','IH','IC','IM','T','TF','TS','TL'}
def candidates(v):
    """只用一个最优合约: 同花顺品种页数据与具体合约无关, 无需多候选."""
    pre = v.upper()
    cands = [k for k in keys if k.startswith(pre) and len(k) == len(pre)+4
             and k[len(pre):].isdigit()]
    cands.sort(reverse=True)
    if not cands:
        return []
    return cands[:1] if v in CFFEX else [cands[0].lower()]

for n, v in enumerate(todo):
    got = None
    for ct in candidates(v):
        try:
            cmd('Page.navigate', url=f'https://fupage.10jqka.com.cn/industry-chain/index.html?pc=ths&code={ct}')
            time.sleep(8)
            r = ev("""(function(){const el=[...document.querySelectorAll('div.tab')].find(e=>e.textContent.trim()==='品种简介');
              if(!el) return 'notab'; el.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true})); return 'ok';})()""")
            if r != 'ok':
                continue
            # 同一浏览器复用, chunk 已缓存: 轮询 3 次 x 4s, 没有就是真没图
            chart = None
            for w in (4, 4, 4):
                time.sleep(w)
                chart = ev(JS_EXTRACT)
                if chart and chart.get('nodes'):
                    break
            if chart and chart.get('nodes'):
                done[v] = chart
                print(f'[{n+1}/{len(todo)}] {v} 图OK nodes={len(chart["nodes"])}', flush=True)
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
        done[v] = {'boxes': [], 'nodes': []}
        print(f'[{n+1}/{len(todo)}] {v} 无图', flush=True)
    with open(OUT, 'w') as fp:
        json.dump(done, fp, ensure_ascii=False, indent=1)

okc = sum(1 for x in done.values() if x.get('nodes'))
print('完成, 有图品种:', okc, '/', len(done), flush=True)
proc.terminate()