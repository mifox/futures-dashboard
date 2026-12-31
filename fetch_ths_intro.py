#!/usr/bin/env python3
"""批量抓取同花顺期货通产业链页的品种简介 (headless chromium + CDP).

用法:
    python3 fetch_ths_intro.py [输出目录]

对每个品种拼一个合约代码(取该品种在 h5 中的活跃合约前缀+2701),
打开 https://fupage.10jqka.com.cn/industry-chain/index.html?pc=ths&code=xx2701,
点击"品种简介"tab, 抽取:
  - 合约简介表(交易品种/交易单位/报价单位/交易所/上市日期等)
  - 品种介绍文字(又称/生产工艺/主产区/主要用途/生产企业)
输出 JSON: {code: {name, exchange, listed, info_text, contract{...}}}
"""
import json, subprocess, sys, time, os, re
import urllib.request
from websocket import create_connection

H5 = '/home/orientlab/ruijian/factorlab/bundle/futures.h5'
PORT = 9341
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      'Chrome/120 Safari/537.36')

# ---- 品种 -> 交易所代码前缀 & 一个存在的合约 ----
def variety_contract_map():
    import h5py
    f = h5py.File(H5, 'r')
    m = {}
    for k in f.keys():
        if k.endswith('99') and len(k) > 2:
            m[k[:-2]] = k[:-2].lower() + '2701'
    return m

def launch_browser():
    p = subprocess.Popen(['chromium', '--headless=new', '--no-sandbox', '--disable-gpu',
                          f'--remote-debugging-port={PORT}', f'--user-agent={UA}',
                          'about:blank'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    for _ in range(30):
        try:
            json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=2))
            return p
        except Exception:
            time.sleep(0.5)
    raise RuntimeError('chromium 启动失败')

class CDP:
    def __init__(self):
        tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json'))
        page = [t for t in tabs if t['type'] == 'page'][0]
        self.ws = create_connection(page['webSocketDebuggerUrl'], timeout=60)
        self._id = 0
        self.cmd('Page.enable'); self.cmd('Runtime.enable')

    def cmd(self, method, **params):
        self._id += 1
        self.ws.send(json.dumps({'id': self._id, 'method': method, 'params': params}))
        t0 = time.time()
        while time.time() - t0 < 50:
            try:
                r = json.loads(self.ws.recv())
            except Exception:
                break
            if r.get('id') == self._id:
                return r

    def ev(self, js):
        r = self.cmd('Runtime.evaluate', expression=js, returnByValue=True)
        return r['result']['result'].get('value')

LABELS = ['交易品种','交易代码','交易单位','报价单位','最小变动价位','涨跌停幅度',
          '合约月份','交易时间','最后交易日','交割日期','交割方式','交割地点',
          '交割品级','上市日期','交易所','最低交易保证金']
INTRO_KEYS = ['又称','生产工艺','主产区','主要用途','产业链','生产加工企业']

def extract_page(cdp):
    """在当前页面点击品种简介tab并抽取文本."""
    r = cdp.ev("""(function(){
      const el=[...document.querySelectorAll('div.tab')].find(e=>e.textContent.trim()==='品种简介');
      if(!el) return 'notfound';
      el.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true}));
      return 'ok';
    })()""")
    if r != 'ok':
        return None
    time.sleep(3.5)
    return cdp.ev("document.body.innerText")

def parse_intro(txt):
    """从整页文本中截取品种简介区并结构化. 保留 raw."""
    i = txt.find('合约简介')
    if i < 0:
        return None
    seg = txt[i:]
    seg = seg.split('免责声明')[0]
    # 品种介绍区: 第一个 "XX产业链" 标题之后
    m = re.search(r'\n([^\n]{1,14}产业链)\n', seg)
    intro_zone = ''
    if m:
        intro_zone = seg[m.end():].split('产业链图')[0]
        seg = seg[:m.start()]
    lines = [l.strip() for l in seg.split('\n') if l.strip()]
    LABELS = ['交易品种','交易代码','交易单位','报价单位','最小变动价位','一手合约最小波动',
              '最低交易保证金','涨跌停幅度','合约月份','交易时间','最后交易日','交割日期',
              '交割方式','交割地点','交割品级','上市日期','交易所']
    contract = {}
    n = 0
    while n < len(lines)-1:
        if lines[n] in LABELS:
            vals=[]; j=n+1
            while j<len(lines) and lines[j] not in LABELS:
                vals.append(lines[j]); j+=1
            contract[lines[n]]=' '.join(vals)
            n=j
        else:
            n+=1
    INTRO_KEYS={'又称','生产工艺','主产区','主要用途'}
    intro={}; cur=None
    for l in [x.strip() for x in intro_zone.split('\n') if x.strip()]:
        if l in INTRO_KEYS or l.endswith('生产加工企业'):
            cur=l; intro[cur]=[]
        elif cur:
            intro[cur].append(l)
    for k in list(intro): intro[k]='；'.join(intro[k])
    return {'contract': contract, 'intro': intro, 'raw': seg + '\n[INTRO]\n' + intro_zone}

def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else '/home/orientlab/futurebasic'
    cmap = variety_contract_map()
    # 过滤掉退市无行情品种(2701 合约不存在会 404): 用 h5 中实际有 2701 或任何 26/27 合约的
    import h5py
    f = h5py.File(H5, 'r')
    keys = set(f.keys())
    def pick_contract(v):
        c = v.upper()
        for yy in ('27', '26'):
            for mm in ('01','02','05'):
                if c + yy + mm in keys:
                    return (c + yy + mm).lower()
        return None
    todo = {}
    for v in sorted(cmap):
        ct = pick_contract(v)
        if ct:
            todo[v] = ct
    print('待抓品种:', len(todo))
    proc = launch_browser()
    result = {}
    try:
        cdp = CDP()
        for n, (v, ct) in enumerate(sorted(todo.items())):
            url = (f'https://fupage.10jqka.com.cn/industry-chain/index.html'
                   f'?pc=ths&code={ct}')
            cdp.cmd('Page.navigate', url=url)
            time.sleep(7)
            txt = extract_page(cdp)
            if not txt:
                print(f'[{n+1}] {v} 点击tab失败, 重试一次')
                time.sleep(3)
                txt = extract_page(cdp)
            if txt:
                parsed = parse_intro(txt)
                if parsed:
                    result[v] = parsed
                    nm = parsed['contract'].get('交易品种', '?')
                    print(f'[{n+1}/{len(todo)}] {v} {nm} OK')
                else:
                    print(f'[{n+1}/{len(todo)}] {v} 解析失败')
            else:
                print(f'[{n+1}/{len(todo)}] {v} 无文本')
            # 落盘防中断
            with open(os.path.join(outdir, '_ths_intro.json'), 'w') as fp:
                json.dump(result, fp, ensure_ascii=False, indent=1)
    finally:
        proc.terminate()
    print('完成, 成功', len(result), '/', len(todo))

if __name__ == '__main__':
    main()