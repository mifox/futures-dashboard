#!/usr/bin/env python3
"""独立整理 10 张同花顺产业链图 -> graph.html
产业链节点若对应已上市期货品种(99 连续线), 用绿色高亮标记.
"""
import json, os

BASE = os.path.dirname(os.path.abspath(__file__))
D = json.loads(open(os.path.join(BASE, 'data.js')).read().split('=', 1)[1].rstrip().rstrip(';'))
PRODS = D['prods']
G = json.load(open(os.path.join(BASE, '_ths_chain.json')))
# 兼容旧 schema (字符串 rem 值)
try:
    AO = json.load(open(os.path.join(BASE, '_ths_chain_ao.json'))).get('AO')
    if AO and not G.get('AO'):
        num = lambda s: float(str(s).replace('rem', ''))
        G['AO'] = {'boxes': [{**b, **{k: num(b[k]) for k in ('top','left','w','h')}} for b in AO['boxes']],
                   'nodes': [{**n, **{k: num(n[k]) for k in ('top','left','w','h')}} for n in AO['nodes']]}
except FileNotFoundError:
    pass

# 统一数值化 (部分条目存的是 '4.34rem' 字符串)
def _num(x):
    import re
    m = re.match(r'[-\d.]+', str(x))
    return float(m.group()) if m else 0.0
for _v in G.values():
    for _n in _v.get('nodes', []) + _v.get('boxes', []):
        for _k in ('top', 'left', 'w', 'h'):
            _n[_k] = _num(_n[_k])

GRAPH_SYMS = sorted(k for k, v in G.items() if v and v.get('nodes'))
# 去重: AL/AO 产业链图完全相同, 保留 AL, 标注上注明适用 AO
_dup_seen = {}
for _v in GRAPH_SYMS:
    _key = json.dumps([(n['name'], n['top'], n['left'], n['w'], n['h']) for n in G[_v]['nodes']], ensure_ascii=False)
    if _key in _dup_seen:
        print('跳过重复图:', _v, '(与', _dup_seen[_key], '相同)')
        GRAPH_SYMS.remove(_v)
    else:
        _dup_seen[_key] = _v

# ---- 节点文本 -> 已上市品种 匹配规则 (人工校对) ----
# key: 品种代码, value: 匹配函数名 -> 规则写在 MATCHERS 里
RULES = {
    'AL': [  # 铝
        ('纯碱', 'SA'), ('氧化铝', 'AO'), ('电解铝', 'AL'), ('铝合金锭', 'AD'),
    ],
    'AO': [
        ('纯碱', 'SA'), ('氧化铝', 'AO'), ('电解铝', 'AL'), ('铝合金锭', 'AD'),
    ],
    'BU': [  # 石油沥青
        ('液化气', 'PG'), ('汽油', None), ('柴油', None), ('石脑油', None),
        ('沥青', 'BU'),
    ],
    'FG': [  # 玻璃
        ('纯碱', 'SA'), ('平板玻璃', 'FG'),
    ],
    'LH': [  # 生猪
        ('玉米', 'C'), ('豆粕', 'M'), ('商品猪', 'LH'),
    ],
    'NR': [
        ('20号胶', 'NR'),
    ],
    'RB': [  # 螺纹钢
        ('炼焦煤', 'JM'), ('焦炭', 'J'), ('进口铁矿石', 'I'), ('钢坯', None),
        ('螺纹钢', 'RB'), ('热卷', 'HC'), ('线材', 'WR'),
    ],
    'RU': [
        ('轮胎', None),
    ],
    'SC': [  # 原油
        ('柴油', None), ('汽油', None), ('LPG', 'PG'), ('燃料油', 'FU'),
        ('石脑油', None), ('沥青', 'BU'), ('纯苯', 'BZ'), ('丙烯', 'PL'),
        ('PTA', 'TA'), ('PVC', 'V'), ('塑料', 'L'), ('乙二醇', 'EG'),
        ('苯乙烯', 'EB'), ('PP', 'PP'),
    ],
    'SI': [  # 工业硅
        ('工业硅', 'SI'), ('多晶硅', 'PS'), ('铝合金', 'AD'),
    ],
}

def match_node(graph_sym, name):
    """返回 (symbol 或 None). 精确前缀优先, 避免"纯碱"误吞."""
    clean = name.replace('\n', '')
    for prefix, sym in RULES.get(graph_sym, []):
        if sym and clean.startswith(prefix):
            return sym
    return None

# ---- 品种 -> 中文名 ----
def cn_of(sym):
    return PRODS.get(sym, {}).get('cn', sym)

# ---- 渲染 ----
BOX_COLORS = {
    'blue':   ('#1a2438', '#4765c4'), 'grey':  ('#20242c', '#6a6f7a'),
    'green':  ('#16281c', '#4a8a5a'), 'orange':('#2a2013', '#b0813c'),
    'red':    ('#2c1616', '#a85555'), 'yellow':('#2a2613', '#b0a04a'),
    'purple': ('#221a30', '#7a5cb0'), 'cyan':  ('#132428', '#4a90a0'),
}

def render(graph_sym, alias=''):
    g = G[graph_sym]
    U = 50
    PAD = 8
    maxR = maxB = 0
    for n in g['nodes']:
        maxR = max(maxR, n['left'] + n['w']); maxB = max(maxB, n['top'] + n['h'])
    for b in g['boxes']:
        maxR = max(maxR, b['left'] + b['w']); maxB = max(maxB, b['top'] + b['h'])
    W = maxR * U + PAD * 2; H = maxB * U + PAD * 2
    parts = []
    listed_syms = set()
    for b in g['boxes']:
        bg, bd = BOX_COLORS.get(b.get('color', ''), BOX_COLORS['grey'])
        x, y = PAD + b['left'] * U, PAD + b['top'] * U
        parts.append(f'<rect x="{x}" y="{y}" width="{b["w"]*U}" height="{b["h"]*U}" rx="10" fill="{bg}" stroke="{bd}" stroke-opacity=".55"/>')
        parts.append(f'<text x="{x+14}" y="{y+22}" font-size="14" font-weight="600" fill="#8a93a6">{b["name"]}</text>')
    for n in g['nodes']:
        x, y, w, h = PAD + n['left'] * U, PAD + n['top'] * U, n['w'] * U, n['h'] * U
        cur = n.get('cur', False)
        sym = match_node(graph_sym, n['name'])
        name = n['name'].replace('\n', '')
        fs = 14
        if sym:
            listed_syms.add(sym)
            fill, stroke, tc = '#12321f', '#3ddc84', '#3ddc84'
            txt = name
            # 长文本截断
            avail = w - 14; total = 0; cut = txt
            for i, ch in enumerate(txt):
                cw = fs if ord(ch) > 255 else fs * 0.55
                if total + cw > avail:
                    cut = txt[:i] + '…'; break
                total += cw
            txt = cut
        elif cur:
            fill, stroke, tc = '#3a1d1d', '#e05c5c', '#ff9d9d'
            avail = w - 14; total = 0; cut = name
            for i, ch in enumerate(name):
                cw = fs if ord(ch) > 255 else fs * 0.55
                if total + cw > avail:
                    cut = name[:i] + '…'; break
                total += cw
            txt = cut
        else:
            fill, stroke, tc = '#232833', '#4a5568', '#c8ced9'
            avail = w - 14; total = 0; cut = name
            for i, ch in enumerate(name):
                cw = fs if ord(ch) > 255 else fs * 0.55
                if total + cw > avail:
                    cut = name[:i] + '…'; break
                total += cw
            txt = cut
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h/2}" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        anchor_x = x + w / 2
        extra = f' <tspan fill="#3ddc84" font-size="11">▲{sym}</tspan>' if sym else ''
        parts.append(f'<text x="{anchor_x}" y="{y+h/2+5}" font-size="{fs}" fill="{tc}" text-anchor="middle">{txt}{extra}</text>')
    legend = ''
    if listed_syms:
        tags = ' '.join(f'<span class="tag">{cn_of(s)} <b>{s}</b></span>' for s in sorted(listed_syms))
        legend = f'<div class="listed"><span class="lab">图中已上市品种:</span>{tags}</div>'
    title = PRODS[graph_sym]['cn']
    alias_html = f'<span class="alias">同图适用: {alias}</span>' if alias else ''
    return (f'<section class="card"><h2><span class="code">{graph_sym}</span>{title} 产业链图'
            f'{alias_html}'
            f'<span class="src">数据来源: 同花顺期货通</span></h2>{legend}'
            f'<svg viewBox="0 0 {W} {H}" style="width:100%;height:auto;display:block;max-width:{W}px">{"".join(parts)}</svg></section>')

ALIAS = {'AO': '与 AL 铝图为同一张图'}  # 同图品种标注 (在保留图上显示)
# AO 被去重后, 把标注挂到被保留的 AL 图上
_ALIAS_ON_KEPT = {}
for _a, _note in ALIAS.items():
    _kept = _a if _a in GRAPH_SYMS else 'AL'
    _ALIAS_ON_KEPT[_kept] = _note
_cards = [render(_v, _ALIAS_ON_KEPT.get(_v, '')) for _v in GRAPH_SYMS]
cards = '\n'.join(_cards)
html = f"""<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>期货产业链图谱 · 已上市品种标注</title>
<style>
body{{background:#0d1017;color:#c8ced9;font-family:"PingFang SC","Microsoft YaHei",sans-serif;margin:0;padding:24px}}
h1{{font-size:22px;color:#e8ecf2}} .sub{{color:#6b7280;font-size:13px;margin-bottom:20px}}
.card{{background:#141821;border:1px solid #232833;border-radius:12px;padding:18px 22px;margin-bottom:26px}}
h2{{font-size:17px;color:#e8ecf2;margin:0 0 10px}} .code{{color:#5aa0ff;margin-right:8px;font-family:monospace}}
.src{{float:right;font-size:11px;color:#4a5568;font-weight:400}}
.listed{{margin:0 0 12px;font-size:12px}} .listed .lab{{color:#3ddc84;margin-right:6px}}
.tag{{display:inline-block;background:#12321f;border:1px solid #2a5c3d;color:#3ddc84;border-radius:20px;padding:2px 10px;margin:2px 4px 2px 0}}
.tag b{{font-family:monospace}}
.alias{{font-size:12px;color:#8a93a6;background:#1e2430;border:1px solid #333b4a;border-radius:6px;padding:2px 8px;margin-left:10px;font-weight:400}}
a{{color:#5aa0ff}}
</style></head><body>
<h1>期货产业链图谱 · 已上市品种标注</h1>
<div class="sub">同花顺期货通产业链图共 {len(GRAPH_SYMS)} 张 · 节点标注 <span style="color:#3ddc84">▲ 绿色</span> 表示该节点对应已上市的期货品种 · <span style="color:#ff9d9d">红色</span> 为本品种所在节点 · <a href="/futurebasic/">返回品种图鉴</a></div>
{cards}
</body></html>"""
open(os.path.join(BASE, 'graph.html'), 'w').write(html)
print('graph.html size:', len(html) // 1024, 'KB,', len(GRAPH_SYMS), 'graphs')