# -*- coding: utf-8 -*-
"""
futurebasic 数据构建:
1. 从 futures.h5 获取所有 xx99 连续品种
2. 从 instruments.pk 获取品种基本信息(交易所/上市日/乘数/行业)
3. 从 future_info.json 获取合约参数(保证金/费率/最小变动)
4. 手工整理产业链图谱 (品种->所属产业链, 上游/下游)
5. 输出 data.js 供 index.html 使用
"""
import h5py, json, pickle, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import contract_change as cc          # 合约变更/断层截断配置 (唯一权威来源)

H5 = '/home/orientlab/ruijian/factorlab/bundle/futures.h5'
INFO_JSON = '/home/orientlab/ruijian/factorlab/bundle/future_info.json'
INSTANCES = '/home/orientlab/ruijian/factorlab/bundle/instruments.pk'
OUT = '/home/orientlab/futurebasic/data.js'

# ---------- 1. instruments 品种基本信息 ----------
inst = pickle.load(open(INSTANCES, 'rb'))
prod = {}
for x in inst:
    if x.get('type') != 'Future':
        continue
    u = x['underlying_symbol']
    p = prod.setdefault(u, {'exchange': x['exchange'], 'mult': None, 'industry': None,
                            'listed_date': None, 'delisted_date': None, 'n_contracts': 0})
    p['n_contracts'] += 1
    p['mult'] = x.get('contract_multiplier')
    p['industry'] = x.get('industry_name')
    ld, dl = x.get('listed_date'), x.get('de_listed_date')
    if ld and ld != '0000-00-00':
        if p['listed_date'] is None or ld < p['listed_date']:
            p['listed_date'] = ld
    if dl and dl != '0000-00-00':
        if p['delisted_date'] is None or dl > p['delisted_date']:
            p['delisted_date'] = dl

# ---------- 2. future_info.json 合约参数 ----------
info = json.load(open(INFO_JSON, 'rb'))
pinfo = {}
for x in info:
    u = x.get('underlying_symbol')
    if not u:
        continue
    d = pinfo.setdefault(u, {'margin_rate': x.get('margin_rate'),
                             'open_commission_ratio': x.get('open_commission_ratio'),
                             'tick_size': x.get('tick_size'), 'commission_type': x.get('commission_type')})
    # 取最近一档记录的参数
    pinfo[u] = {'margin_rate': x.get('margin_rate'),
                'open_commission_ratio': x.get('open_commission_ratio'),
                'close_commission_ratio': x.get('close_commission_ratio'),
                'tick_size': x.get('tick_size'), 'commission_type': x.get('commission_type')}

# ---------- 3. h5 99 日线 ----------
f = h5py.File(H5, 'r')
symbols = sorted(k[:-2] for k in f.keys() if k.endswith('99'))

records = {}
for s in symbols:
    d = f[s + '99']
    arr = d[:]
    dates = (arr['datetime'] // 1000000).astype(np.int32)          # yyyymmdd
    raw_first, raw_n = int(dates[0]), len(dates)
    # ---- 合约变更 / 停更 截断: 变化点之前全部丢弃, 停更后零成交段丢弃 ----
    i0, i1 = cc.keep_index(dates, s), cc.keep_n(dates, s)
    if i0 or i1 != len(dates):
        arr, dates = arr[i0:i1], dates[i0:i1]
    closes = arr['close'].astype(np.float32)
    # 压缩: [ [date, close], ... ]
    closes = np.round(closes, 3).tolist()
    dates = dates.tolist()
    # 最新交易日成交额(元) — 用于"按成交额"排序
    try:
        turnover = round(float(arr['total_turnover'][-1]), 0)
    except Exception:
        turnover = None
    # 最新持仓量(手) — 持仓名义额 = oi × settlement × mult, 乘数在下方 meta 阶段合并
    try:
        oi = float(arr['open_interest'][-1])
    except Exception:
        oi = 0.0
    records[s] = {'d': dates, 'c': closes, 'to': turnover, 'oi': oi,
                  'settle': float(arr['settlement'][-1]),
                  'raw_first': raw_first, 'raw_n': raw_n,
                  'cut': cc.info(s)}

meta = {}

for s in symbols:
    r = records[s]
    pi = prod.get(s, {})
    meta[s] = {
        'exchange': pi.get('exchange'),
        'industry': pi.get('industry'),
        'mult': pi.get('mult'),
        'listed': pi.get('listed_date'),
        'delisted': pi.get('delisted_date'),
        'n_contracts': pi.get('n_contracts'),
        'margin': pinfo.get(s, {}).get('margin_rate'),
        'open_comm': pinfo.get(s, {}).get('open_commission_ratio'),
        'close_comm': pinfo.get(s, {}).get('close_commission_ratio'),
        'tick': pinfo.get(s, {}).get('tick_size'),
        'first_date': r['d'][0], 'last_date': r['d'][-1], 'n_days': len(r['d']),
        'last_close': r['c'][-1],
        # 持仓名义额 = 最新持仓量 × 最新结算价 × 合约乘数
        'oi_amount': round(r['oi'] * r['settle'] * float(pi.get('mult') or 0), 0)
                     if r['oi'] and pi.get('mult') else None,
        'oi': r['oi'],
    }

# ---------- 4.5 合并同花顺产业链页品种简介 (_ths_intro.json) ----------
import os
THS_INTRO = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_ths_intro.json')
ths = {}
if os.path.exists(THS_INTRO):
    with open(THS_INTRO) as fp:
        ths = json.load(fp)

def clean_ths(s, t):
    """把同花顺品种简介压缩成网页用的紧凑结构."""
    if not t:
        return None
    c = t.get('contract', {}) or {}
    if not c:
        return None
    keep = ['交易品种', '交易单位', '报价单位', '最小变动价位', '最低交易保证金',
            '合约保证金标准', '涨跌停幅度', '每日价格最大波动限制', '合约月份',
            '交易时间', '最后交易日', '交割日期', '最后交割日', '交割方式',
            '交割地点', '交割品级', '上市日期', '交易所', '上市交易所',
            '合约标的', '可交割国债', '交易代码']
    contract = {k: str(c[k])[:300] for k in keep if c.get(k)}
    intro = {k: str(v)[:300] for k, v in (t.get('intro') or {}).items() if v}
    return {'contract': contract, 'intro': intro} or None

# ---------- 4.6 合并同花顺产业链图布局 (_ths_chain.json / _ths_chain_ao.json) ----------
chain_graph = {}
for fn in ('_ths_chain.json', '_ths_chain_ao.json'):
    pth = os.path.join(os.path.dirname(os.path.abspath(__file__)), fn)
    if os.path.exists(pth):
        with open(pth) as fp:
            g = json.load(fp)
        for k, v in g.items():
            if v and isinstance(v, dict) and v.get('nodes'):
                chain_graph[k] = {'boxes': v['boxes'], 'nodes': v['nodes']}

# ---------- 5. 合并产业链图谱 ----------
import industry_map as im

EXCH_CN = {'SHFE':'上期所','INE':'上期能源','DCE':'大商所','CZCE':'郑商所',
           'CFFEX':'中金所','GFEX':'广期所'}

prod_info = {}
for s in symbols:
    m = meta[s]
    p = im.PRODUCTS.get(s)
    if p:
        cn, chain = p['cn'], p['chain']
        up, down, desc = p['up'], p['down'], p['desc']
    else:
        # 退市品种等
        cn = im.DELISTED_CN.get(s, s)
        chain = '农产' if m['industry'] in ('谷物','油脂','农产品') else '其他'
        up, down, desc = [], [], '已退市品种(历史数据)。'
    prod_info[s] = {
        'cn': cn, 'chain': chain,
        'up': [u for u in up if u in im.PRODUCTS],
        'down': down,
        'desc': desc,
        'exch': EXCH_CN.get(m['exchange'], m['exchange'] or ''),
        'industry': m['industry'] or '',
        'mult': m['mult'],
        'listed': m['listed'],
        'delisted': m['delisted'],
        'margin': m['margin'],
        'open_comm': m['open_comm'],
        'tick': m['tick'],
        'first': m['first_date'], 'last': m['last_date'],
        'ndays': m['n_days'], 'last_close': m['last_close'],
        'turnover': records[s]['to'],
        'oi_amount': m['oi_amount'],
        'oi': m['oi'],
        'listed_flag': bool(m['delisted'] and m['delisted'] > str(max(records[s]['d'][-1], 0)) and m['n_days'] > 60),
        'ths': clean_ths(s, ths.get(s)),
        'graph': chain_graph.get(s),
        # 合约变更 / 停更截断记录 (见 contract_change.py); 无截断为 None
        'cut': (None if not records[s]['cut'] else {
            'keep_from': records[s]['cut'].get('keep_from'),
            'last_active': records[s]['cut'].get('last_active'),
            'kind': records[s]['cut'].get('kind', 'tail_trim'),
            'reason': records[s]['cut'].get('reason', ''),
            'note': records[s]['cut'].get('note', ''),
            'raw_first': records[s]['raw_first'],
            'raw_n': records[s]['raw_n'],
        }),
    }

chains = {k: {'name': v['name'], 'desc': v['desc'], 'color': v['color']} for k, v in im.CHAINS.items()}

bars = {s: {'d': records[s]['d'], 'c': records[s]['c']} for s in symbols}
out = {'chains': chains, 'prods': prod_info, 'bars': bars}
with open(OUT, 'w') as fp:
    fp.write('window.DATA=')
    json.dump(out, fp, ensure_ascii=False, separators=(',', ':'))
    fp.write(';')

import os
_print = print
_print('symbols:', len(symbols), 'data.js size:', os.path.getsize(OUT)//1024, 'KB')
_cut = [s for s in symbols if records[s]['cut']]
_print('cut symbols (%d):' % len(_cut), ' '.join(_cut) or '-')
for s in _cut:
    c = records[s]['cut']
    _print('  %-3s %s -> %d -> %d  (raw %d -> now %d)' % (
        s, c.get('keep_from') or c.get('last_active'), records[s]['raw_first'],
        records[s]['d'][-1], records[s]['raw_n'], len(records[s]['d'])))