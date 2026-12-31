#!/usr/bin/env python3
"""生成 treemap.html / treemap_oi.html: 期货品种 成交额/持仓名义额 treemap (squarified).
面积 = 指标值; 颜色 = 产业链大类. 纯静态内联 JS, 无依赖.
用法: python3 build_treemap.py [to|oi]
"""
import json, os, sys

MODE = sys.argv[1] if len(sys.argv) > 1 else 'to'   # to=成交额, oi=持仓名义额
FIELD = {'to': 'turnover', 'oi': 'oi_amount'}[MODE]
OUT = 'treemap.html' if MODE == 'to' else 'treemap_oi.html'
TITLE = '期货品种成交额 Treemap' if MODE == 'to' else '期货品种持仓名义额 Treemap'
SIBLING = '/futurebasic/treemap.html' if MODE == 'oi' else '/futurebasic/treemap_oi.html'
SIBLING_TXT = '按持仓名义额 →' if MODE == 'to' else '按成交额 →'

BASE = os.path.dirname(os.path.abspath(__file__))
D = json.loads(open(os.path.join(BASE, 'data.js')).read().split('=', 1)[1].rstrip().rstrip(';'))
PRODS = D['prods']

rows = []
for s, p in PRODS.items():
    t = p.get(FIELD)
    if not t or t <= 0:
        continue
    rows.append({'s': s, 'cn': p['cn'], 'chain': p.get('chain') or '其他',
                 'exch': p.get('exch') or '', 'to': round(t, 0)})
rows.sort(key=lambda r: -r['to'])
total = sum(r['to'] for r in rows)
data_json = json.dumps(rows, ensure_ascii=False, separators=(',', ':'))

html = """<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
body{background:#0d1017;color:#c8ced9;font-family:"PingFang SC","Microsoft YaHei",sans-serif;margin:0;padding:20px 24px}
h1{font-size:20px;color:#e8ecf2;margin:0 0 4px}
.sub{color:#6b7280;font-size:13px;margin-bottom:14px}
.sub a{color:#5aa0ff;text-decoration:none}
#legend{margin-bottom:12px;font-size:12px}
.chip{display:inline-block;margin:2px 8px 2px 0;padding:3px 12px;border-radius:16px;cursor:pointer;
  border:1px solid #333b4a;background:#1a1f2b;color:#c8ced9;user-select:none}
.chip.off{opacity:.35}
.chip i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
#wrap{position:relative}
svg{display:block;width:100%;height:auto;background:#12151d;border:1px solid #232833;border-radius:8px}
#tip{position:fixed;display:none;background:#1e2430;border:1px solid #3a4356;border-radius:8px;
  padding:10px 14px;font-size:13px;pointer-events:none;z-index:10;line-height:1.7;box-shadow:0 4px 16px rgba(0,0,0,.5)}
#tip b{color:#fff} #tip .big{font-size:17px;color:#5aa0ff;font-weight:600}
</style></head><body>
<h1>__TITLE__</h1>
<div class="sub">交易日 <b id="td"></b> · 全市场合计 <b id="tt"></b> 元 · 面积 ∝ 指标值,颜色 = 产业链大类,点击色块查看品种 · <a href="__SIBLING__">__SIBLING_TXT__</a> · <a href="/futurebasic/">返回品种图鉴</a></div>
<div id="legend"></div>
<div id="wrap"><svg id="tm"></svg></div>
<div id="tip"></div>
<script>
const DATA = __DATA__;
const CHAIN_COLOR = {
  '黑色':'#5a78c4','有色':'#c4883c','能源':'#b05252','化工':'#4a8a9c',
  '农产':'#4a8a5a','建材':'#8a8a94','金融':'#7a5cb0','航运':'#3c8a8a','其他':'#666'
};
const W = 1600, H = 1100, PAD = 2;
let hidden = new Set();

function squarify(items, x, y, w, h, out){
  // 标准 squarified 算法: 贪心沿短边铺行, 每加入一个元素仅当最差长宽比改善才继续
  const worst = row => {
    let s = 0, mx = 0, mn = Infinity;
    for(const it of row){ s += it._area; if(it._area > mx) mx = it._area; if(it._area < mn) mn = it._area; }
    const s2 = s * s, r = s * s;
    return Math.max((mx * r) / (s2 ? s * s : 1) / s, 0) ; // placeholder
  };
  const rowWorst = (row, side) => {
    let s = 0, mx = 0, mn = Infinity;
    for(const it of row){ s += it._area; if(it._area > mx) mx = it._area; if(it._area < mn) mn = it._area; }
    if(s <= 0) return Infinity;
    return Math.max(side * side * mx / (s * s), s * s / (side * side * mn));
  };
  if(!items.length) return;
  const horiz = w >= h;
  const side = horiz ? h : w;   // 条带垂直于短边的长度 = 另一边
  const row = [items[0]];
  let cur = rowWorst(row, side);
  for(let i = 1; i < items.length; i++){
    const trial = row.concat([items[i]]);
    const t = rowWorst(trial, side);
    if(t > cur) break;
    row.push(items[i]); cur = t;
  }
  const sArea = row.reduce((a, b) => a + b._area, 0);
  const band = sArea / side;   // 条带厚度
  if(horiz){
    let cy = y;
    for(const it of row){
      const bh = it._area / band;
      out.push({r: it, x, y: cy, w: band, h: bh}); cy += bh;
    }
    squarify(items.slice(row.length), x + band, y, w - band, h, out);
  } else {
    let cx = x;
    for(const it of row){
      const bw = it._area / band;
      out.push({r: it, x: cx, y, w: bw, h: band}); cx += bw;
    }
    squarify(items.slice(row.length), x, y + band, w, h - band, out);
  }
}

function fmtTo(x){
  if(x >= 1e8) return (x/1e8).toFixed(1) + ' 亿';
  if(x >= 1e4) return (x/1e4).toFixed(1) + ' 万';
  return x.toFixed(0) + ' 元';
}
function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;')}

function render(){
  const act = DATA.filter(d => !hidden.has(d.chain));
  const totalA = act.reduce((a,b)=>a+b.to, 0);
  // 面积分配: 按屏幕占比 × 画布
  for(const d of act) d._area = d.to / totalA * W * H;
  const rects = [];
  squarify(act, 0, 0, W, H, rects);
  const svg = document.getElementById('tm');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.style.aspectRatio = `${W} / ${H}`;
  let parts = [];
  for(const {r, x, y, w, h} of rects){
    const col = CHAIN_COLOR[r.chain] || CHAIN_COLOR['其他'];
    if(w < 2 || h < 2) continue;
    parts.push(`<rect x="${x+PAD/2}" y="${y+PAD/2}" width="${w-PAD}" height="${h-PAD}" rx="4" fill="${col}" fill-opacity=".78" stroke="#0d1017" stroke-width="2" data-s="${r.s}" style="cursor:pointer"><title>${r.s} ${r.cn} ${fmtTo(r.to)}</title></rect>`);
    // 标签: 面积足够时显示
    if(w > 62 && h > 26){
      const fs = Math.min(17, Math.max(11, Math.sqrt(w*h)/9));
      parts.push(`<text x="${x+8}" y="${y+8+fs}" font-size="${fs}" fill="#0d1017" font-weight="700" pointer-events="none">${r.s}</text>`);
      if(w > 100 && h > 46)
        parts.push(`<text x="${x+8}" y="${y+8+fs*2.2}" font-size="${fs*0.78}" fill="#0d1017" pointer-events="none">${esc(r.cn)}</text>`);
      if(w > 120 && h > 68)
        parts.push(`<text x="${x+8}" y="${y+8+fs*3.4}" font-size="${fs*0.68}" fill="#0d1017" fill-opacity=".75" pointer-events="none">${fmtTo(r.to)}</text>`);
    }
  }
  svg.innerHTML = parts.join('');
  // 交互
  const tip = document.getElementById('tip');
  svg.querySelectorAll('rect[data-s]').forEach(rc => {
    const d = DATA.find(v => v.s === rc.getAttribute('data-s'));
    rc.addEventListener('mousemove', e => {
      tip.style.display = 'block';
      tip.style.left = Math.min(e.clientX + 14, innerWidth - 240) + 'px';
      tip.style.top = (e.clientY + 14) + 'px';
      tip.innerHTML = `<b>${d.s}</b> ${d.cn} <span style="color:#8a93a6">· ${d.exch}</span><br>` +
        `<span class="big">${fmtTo(d.to)}</span><br>` +
        `大类: ${d.chain} · 占比: ${(d.to/totalA*100).toFixed(1)}%`;
    });
    rc.addEventListener('mouseleave', () => tip.style.display = 'none');
    rc.addEventListener('click', () => location.href = '/futurebasic/?focus=' + d.s);
  });
}

// 图例
(function(){
  const chains = [...new Set(DATA.map(d => d.chain))];
  const lg = document.getElementById('legend');
  let sumByChain = {};
  for(const d of DATA) sumByChain[d.chain] = (sumByChain[d.chain]||0) + d.to;
  chains.sort((a,b) => sumByChain[b] - sumByChain[a]);
  lg.innerHTML = chains.map(c => {
    const col = CHAIN_COLOR[c] || CHAIN_COLOR['其他'];
    return `<span class="chip" data-c="${c}"><i style="background:${col}"></i>${c} <span style="color:#6b7280">${fmtTo(sumByChain[c])}</span></span>`;
  }).join('');
  lg.querySelectorAll('.chip').forEach(ch => ch.onclick = () => {
    const c = ch.getAttribute('data-c');
    hidden.has(c) ? hidden.delete(c) : hidden.add(c);
    ch.classList.toggle('off');
    render();
  });
})();
document.getElementById('tt').textContent = DATA.reduce((a,b)=>a+b.to,0).toLocaleString('zh-CN', {maximumFractionDigits:0});
document.getElementById('td').textContent = document.querySelector('#sub-date')?.textContent || new Date().toISOString().slice(0,10);
render();
</script>
</body></html>"""

# 交易日: 用 h5 最新 bar 日期
import h5py
f = h5py.File('/home/orientlab/ruijian/factorlab/bundle/futures.h5', 'r')
last_dt = int(f['IM99'][-1]['datetime']) // 1000000
last_str = f"{str(last_dt)[:4]}-{str(last_dt)[4:6]}-{str(last_dt)[6:]}"
html = html.replace('__DATA__', data_json)
html = html.replace('__TITLE__', TITLE)
html = html.replace('__SIBLING__', SIBLING)
html = html.replace('__SIBLING_TXT__', SIBLING_TXT)
html = html.replace("document.getElementById('td').textContent = document.querySelector('#sub-date')?.textContent || new Date().toISOString().slice(0,10);",
                    f"document.getElementById('td').textContent = '{last_str}';")
open(os.path.join(BASE, OUT), 'w').write(html)
print(OUT, 'size:', len(html) // 1024, 'KB,', len(rows), 'varieties, date', last_str, ', total', f"{total/1e8:.0f}亿")