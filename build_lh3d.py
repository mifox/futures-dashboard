#!/usr/bin/env python3
"""生成 3d.html: 期货品种 3D 行情曲面 (下拉框切换品种, 时间范围可回溯 2010).
x = 时间, y = 合约(按挂牌先后), z = 收盘价. 纯 JS canvas, 无依赖.
数据来自 h5 单合约 xxxx 序列 (窗口 2010-01 ~ 2026-12, 窗口内合约全部保留不截断).
每品种数据单独写到 3d_data/<PROD>.json, 页面按品种按需加载 (HTML 不再内联数据).
用法: python3 build_lh3d.py
"""
import h5py, numpy as np, pickle, json, os, re

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import contract_change as cc          # 合约变更/停更截断配置 (见 contract_change.py)

BASE = os.path.dirname(os.path.abspath(__file__))
H5 = '/home/orientlab/ruijian/factorlab/bundle/futures.h5'
W0, W1 = 20100101, 20261231
MAX_ROWS = 60000            # 安全上限: 插值后总点数 (2010+ 实测最大 49,500 = L/P/TA/V, 不触发)
MIN_BARS = 2                # 窗口内最少 K 线数 (>=2 才能连成线); 不可用 40 —— 会误删最新挂牌的
                            # 当月/下月合约 (IF2701 26根, IF2702 6根, T2709 11根, LH2711 23根)
DATA_DIR = os.path.join(BASE, '3d_data')

f = h5py.File(H5, 'r')
insts = pickle.load(open('/home/orientlab/ruijian/factorlab/bundle/instruments.pk', 'rb'))
meta = {x['order_book_id']: x for x in insts if x.get('type') == 'Future'}

# 中文名: 从 data.js 取 (含交易所/乘数/产业链大类)
_cn, _exch, _mult, _chain = {}, {}, {}, {}
try:
    _d = json.loads(open(os.path.join(BASE, 'data.js')).read().split('=', 1)[1].rstrip().rstrip(';'))
    for s, v in _d['prods'].items():
        _cn[s] = v.get('cn', s); _exch[s] = v.get('exch', '')
        _mult[s] = v.get('mult'); _chain[s] = v.get('chain', '')
except Exception:
    pass

# 品种前缀 (合约代码 = 前缀 + YYMM)
def ds_list(arr, idx):
    return (arr['datetime'] // 1000000).astype(int)[idx].tolist()

pat = re.compile(r'^([A-Z_]{1,3})\d{4}$')
prod_syms = sorted({pat.match(k).group(1) for k in f.keys() if pat.match(k)})

# 预加载: 每品种保留最多 MAX_CONTRACTS 个合约 (窗口内 K 线最多者优先)
series = {}     # prod -> {sym: {...}}
for prod in prod_syms:
    keys = [k for k in f.keys() if pat.match(k) and pat.match(k).group(1) == prod and k in meta]
    cand = []
    for k in keys:
        try:
            arr = f[k][:]
        except Exception:
            continue
        ds = (arr['datetime'] // 1000000).astype(int)
        idx = np.where((ds >= W0) & (ds <= W1))[0]
        # ---- 合约变更/停更截断: 变化点之前的单合约数据一并丢弃 ----
        if cc.info(prod) is not None and len(idx):
            kd = ds[idx]
            i0, i1 = cc.keep_index(kd, prod), cc.keep_n(kd, prod)
            idx = idx[i0:i1]
        if len(idx) < MIN_BARS:
            continue
        cand.append((len(idx), k, arr, idx))
    cand.sort(key=lambda x: -x[0])
    cand.sort(key=lambda x: meta[x[1]]['listed_date'])   # 按挂牌日排序; 时间轴回溯到 2010 故不再截断合约
    pd = {}
    for _, k, arr, idx in cand:
        m = meta[k]
        pd[k] = {'sym': k, 'mat': m['maturity_date'], 'listed': m['listed_date'],
                 'd': ds_list(arr, idx), 'c': np.round(arr['close'][idx], 1).tolist(),
                 'v': arr['volume'][idx].tolist(), 'oi': arr['open_interest'][idx].tolist()}
    series[prod] = pd


# 每品种: 统一时间轴 + 逐合约插值 → rows
PROD_DATA = {}
for prod in prod_syms:
    pd_ = series[prod]
    if not pd_:
        continue
    alld = sorted({d for v in pd_.values() for d in v['d']})
    didx = {d: i for i, d in enumerate(alld)}
    rows = []
    for k in sorted(pd_, key=lambda x: pd_[x]['listed']):   # 按挂牌日排序
        v = pd_[k]
        pts, vpts, opts = {}, {}, {}
        for d, c in zip(v['d'], v['c']):
            pts[didx[d]] = c
        for d, vv, oo in zip(v['d'], v['v'], v['oi']):
            vpts[didx[d]] = vv
            opts[didx[d]] = oo
        ks = sorted(pts)
        full, fullv, fullo = {}, {}, {}
        for i in range(ks[0], ks[-1] + 1):
            if i in pts:
                full[i] = pts[i]; fullv[i] = vpts[i]; fullo[i] = opts[i]
            else:
                prev = max((x for x in ks if x < i), default=None)
                nxt = min((x for x in ks if x > i), default=None)
                if prev is not None and nxt is not None:
                    full[i] = pts[prev] + (pts[nxt] - pts[prev]) * (i - prev) / (nxt - prev)
                    fullv[i] = vpts[prev] + (vpts[nxt] - vpts[prev]) * (i - prev) / (nxt - prev)
                    fullo[i] = opts[prev] + (opts[nxt] - opts[prev]) * (i - prev) / (nxt - prev)
                elif prev is not None:
                    full[i] = pts[prev]; fullv[i] = vpts[prev]; fullo[i] = opts[prev]
                else:
                    full[i] = pts[nxt]; fullv[i] = vpts[nxt]; fullo[i] = opts[nxt]
        rows.append({'sym': k, 'mat': v['mat'][2:4] + '-' + v['mat'][5:7],
                     't0': ks[0], 't1': ks[-1],
                     'p': [round(full[i], 0) for i in range(ks[0], ks[-1] + 1)],
                     'v': [round(fullv[i]) for i in range(ks[0], ks[-1] + 1)],
                     'oi': [round(fullo[i]) for i in range(ks[0], ks[-1] + 1)]})
    PROD_DATA[prod] = {'axis': [str(d) for d in alld], 'rows': rows,
                       'mult': _mult.get(prod), 'cn': _cn.get(prod, prod),
                       'exch': _exch.get(prod, ''), 'chain': _chain.get(prod, '')}
    # 动态数值缩放: 保证缩放后最大值落在 100~10000, 减少 JSON 数字符占用
    allp = [p for r in PROD_DATA[prod]['rows'] for p in r['p']]
    mx = max(allp) if allp else 1
    if mx >= 100000:   sc = 0.001
    elif mx >= 10000:  sc = 0.01
    elif mx >= 1000:   sc = 0.1
    else:              sc = 1
    if sc != 1:
        for r in PROD_DATA[prod]['rows']:
            r['p'] = [round(p * sc, 2) for p in r['p']]
        PROD_DATA[prod]['scale'] = sc

# 总量控制: 超过 MAX_ROWS 时按比例降采样每品种合约数 (保留最新挂牌的)
for prod in list(PROD_DATA):
    n = sum(len(r['p']) for r in PROD_DATA[prod]['rows'])
    if n > MAX_ROWS:
        ratio = MAX_ROWS / n
        keep = max(8, int(len(PROD_DATA[prod]['rows']) * ratio))
        PROD_DATA[prod]['rows'] = PROD_DATA[prod]['rows'][-keep:]

# 写出每品种 JSON (页面按需 fetch 加载, HTML 只留壳)
os.makedirs(DATA_DIR, exist_ok=True)
for fn in os.listdir(DATA_DIR):
    if fn.endswith('.json'):
        os.remove(os.path.join(DATA_DIR, fn))
_tot = 0
for prod, d in PROD_DATA.items():
    fp = os.path.join(DATA_DIR, prod + '.json')
    with open(fp, 'w') as f2:
        json.dump(d, f2, ensure_ascii=False, separators=(',', ':'))
    _tot += os.path.getsize(fp)
PRODS_JSON = json.dumps(sorted(PROD_DATA), ensure_ascii=False)
print('3d_data:', len(PROD_DATA), 'files,', round(_tot / 1048576, 1), 'MB')

# 下拉选项: 按产业链分组, 组内按代码
by_chain = {}
for prod in PROD_DATA:
    by_chain.setdefault(PROD_DATA[prod]['chain'] or '其他', []).append(prod)
chain_cn = {'黑色': '黑色金属', '有色': '有色金属', '能源': '能源', '化工': '化工',
            '农产': '农产品', '建材': '建材', '金融': '金融期货', '航运': '航运指数', '其他': '其他'}
opts_html = []
for ch in ['黑色', '有色', '能源', '化工', '农产', '建材', '金融', '航运', '其他']:
    if ch not in by_chain:
        continue
    grp = sorted(by_chain[ch])
    o = '<optgroup label="%s">' % chain_cn.get(ch, ch)
    for prod in grp:
        info = PROD_DATA[prod]
        label = f"{prod} {info['cn']} ({len(info['rows'])}合约)"
        o += f'<option value="{prod}">{label}</option>'
    o += '</optgroup>'
    opts_html.append(o)
OPTS = '\n'.join(opts_html)

html = r"""<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>期货品种 3D 行情曲面</title>
<style>
body{background:#0d1017;color:#c8ced9;font-family:"PingFang SC","Microsoft YaHei",sans-serif;margin:0;padding:20px 24px}
h1{font-size:20px;color:#e8ecf2;margin:0 0 4px}
.sub{color:#6b7280;font-size:13px;margin-bottom:10px}
.sub a{color:#5aa0ff;text-decoration:none}
#wrap{position:relative;background:#12151d;border:1px solid #232833;border-radius:8px;overflow:hidden}
canvas{display:block;cursor:grab}
canvas:active{cursor:grabbing}
#tip{position:fixed;display:none;background:#1e2430;border:1px solid #3a4356;border-radius:8px;
  padding:9px 13px;font-size:13px;pointer-events:none;z-index:10;line-height:1.6}
#tip .big{font-size:16px;color:#5aa0ff;font-weight:600}
#slicePanel{position:absolute;top:10px;right:10px;width:280px;background:#161b26ee;border:1px solid #2a3242;
  border-radius:8px;padding:10px 12px;font-size:12px;display:none;z-index:5;max-height:86%;overflow:auto}
#slicePanel .hd{color:#e8ecf2;font-weight:600;font-size:13px;margin-bottom:2px}
#slicePanel .dt{color:#5aa0ff;font-weight:600;margin-bottom:6px}
#slicePanel table{width:100%;border-collapse:collapse}
#slicePanel td{padding:3px 4px;border-bottom:1px solid #232833;white-space:nowrap}
#slicePanel .up{color:#e05c5c}
#slicePanel .dn{color:#3ddc84}
#ctl{margin:8px 0;font-size:13px;color:#8a93a6}
#ctl label{margin-right:18px;cursor:pointer;user-select:none}
.vbtn{background:#1a2030;color:#9fb0c8;border:1px solid #2a3242;border-radius:6px;
  padding:4px 12px;margin-right:8px;font-size:13px;cursor:pointer}
.vbtn:hover{background:#243050;color:#cdd8ea;border-color:#3a4a66}
#prodSel{background:#1a2030;color:#cdd8ea;border:1px solid #2a3242;border-radius:6px;
  padding:4px 8px;font-size:13px;cursor:pointer;margin-right:10px;max-width:220px}
#prodSel:hover{border-color:#3a4a66}
#gizmo{position:absolute;left:12px;bottom:12px;width:124px;height:124px;z-index:6;
  cursor:grab;border-radius:50%}
#gizmo:active{cursor:grabbing}
#tl{margin:0 0 26px;font-size:13px;color:#8a93a6;display:flex;align-items:center;flex-wrap:wrap;gap:8px}
#tl input[type=range]{width:170px;accent-color:#5aa0ff;cursor:pointer}
#tl .dtag{color:#cdd8ea;font-variant-numeric:tabular-nums;min-width:56px;text-align:center}#tl .tbtn{background:#1a2030;color:#9fb0c8;border:1px solid #2a3242;border-radius:6px;
  padding:3px 10px;font-size:12px;cursor:pointer;user-select:none}
#tl .tbtn:hover{background:#243050;color:#cdd8ea;border-color:#3a4a66}
#tl .tbtn.on{background:#1d3a63;color:#dce8f8;border-color:#3f6ea8}
#tl .tbtn.dis{opacity:.35;pointer-events:none}
/* 双端点时间轴: 起止在同一根轨道上, 选中区间高亮 */
#tl .tlWrap{display:flex;align-items:center;gap:10px}
#tlTrack{position:relative;width:400px;height:26px;border-radius:13px;background:#171b25;border:1px solid #262c39;cursor:pointer}
#tlSel{position:absolute;top:2px;bottom:2px;background:linear-gradient(180deg,rgba(90,160,255,.32),rgba(90,160,255,.16));box-sizing:border-box;border-radius:8px;pointer-events:none}
#tlTicks{position:absolute;left:9px;right:9px;top:100%;height:14px;pointer-events:none}
#tlTicks i{position:absolute;top:2px;width:1px;height:4px;background:#3a4a66;font-style:normal}
#tlTicks i.mj{top:2px;height:6px;background:#4a5568}
#tlTicks i b{position:absolute;left:0;top:7px;font-size:9px;font-weight:400;color:#5b6578;white-space:nowrap;transform:translateX(-50%)}
#tl .tlKnob{position:absolute;top:50%;width:18px;height:18px;margin:-9px 0 0 -9px;border-radius:50%;background:#5aa0ff;border:2px solid #0d1017;box-shadow:0 0 0 1px #3d79c9;cursor:ew-resize;z-index:3}
#tl .tlKnob:after{content:'';position:absolute;left:50%;top:50%;width:4px;height:9px;margin:-4.5px 0 0 -2px;background:#0d1017;border-radius:1px;pointer-events:none}
#tl .tlKnob:hover{background:#7ab6ff}
#tl .tlKnob.act{background:#8fc4ff;box-shadow:0 0 0 3px rgba(90,160,255,.25),0 0 0 1px #3d79c9}
#tl.picking .tlKnob{background:#8fc4ff}
</style></head><body>
<h1>期货品种 3D 行情曲面 <span id="pName" style="color:#4a8a5a"></span></h1>
<div class="sub" id="subLine">X = 时间 · Y = 合约(按挂牌先后) · Z = 收盘价 · 拖动旋转 / 滚轮缩放 · 悬停查看 · <a href="/futurebasic/">返回品种图鉴</a></div>
<div id="ctl">
  <select id="prodSel" title="切换品种">__OPTS__</select>
  <button class="vbtn" id="vbTop">正视图</button>
  <button class="vbtn" id="vbFront">顶视图</button>
  <button class="vbtn" id="vbSide">侧视图</button>
  <button class="vbtn" id="vbIso">轴测图</button>
  <span style="color:#333a">|</span>
  <label><input type="checkbox" id="ckMesh" checked> 网格线</label>
  <label><input type="checkbox" id="ckFill" checked> 曲面填充</label>
  <label><input type="checkbox" id="ckBack"> 显示远侧合约</label>
  <label><input type="checkbox" id="ckHideExp" checked> 隐藏已到期合约</label>
  <label><input type="checkbox" id="ckSlice"> 时间切面</label>
  <span id="hint" style="color:#556">拖拽旋转, 左下角控制球同步, 双击复位</span>
</div>
<div id="tl">
  <span style="color:#6b7280">时间范围</span>
  <div class="tlWrap">
    <span class="dtag" id="tlFrom"></span>
    <div id="tlTrack" title="拖动两端圆点调整起止; 点选轨道整体平移; 拖动已选区间平移/缩放">
      <div id="tlSel"></div><div id="tlTicks"></div>
      <div class="tlKnob" id="tlA"></div><div class="tlKnob" id="tlB"></div>
    </div>
    <span class="dtag" id="tlTo"></span>
  </div>
  <span id="tlCnt" style="color:#6b7280"></span>
  <span class="tbtn" id="tbAll">全部</span>
  <span class="tbtn" id="tb8">近8年</span>
  <span class="tbtn" id="tb4">近4年</span>
  <span class="tbtn" id="tb2">近2年</span>
  <span class="tbtn" id="tb1">近1年</span>
</div>
<div id="wrap"><canvas id="cv"></canvas><canvas id="gizmo" title="3D 控制球: 拖动旋转, 双击复位"></canvas><div id="slicePanel"></div></div>
<div id="tip"></div>
<script>
const PRODS = __PRODS__;
let PROD = '', RAW = null, DATA = null;
let T0 = 0, T1 = 0;             // 当前时间窗口 (RAW.axis 索引, 闭区间)
let loadToken = 0;              // 异步加载防竞态
const CV = document.getElementById('cv'), ctx = CV.getContext('2d');
const W = 1500, H = 900;
CV.width = W * devicePixelRatio; CV.height = H * devicePixelRatio;
CV.style.width = '100%'; CV.style.height = 'auto';
ctx.scale(devicePixelRatio, devicePixelRatio);

// 品种切换: 重建全局变量并复位相机
let NT = 0, NR = 0, pmin = 0, pmax = 1, PSC = 1;
function fmtP(v){ return (v / PSC).toLocaleString(undefined, {maximumFractionDigits: 2}); }
// 价格步长: 按量程自适应 (500 的倍数适合 LH, 国债/贵金属等需要更细)
function pickStep(range){
  if(range > 40000) return 20000;
  if(range > 15000) return 5000;
  if(range > 6000) return 1000;
  if(range > 2000) return 500;
  if(range > 500) return 100;
  if(range > 100) return 20;
  if(range > 20) return 5;
  return 1;
}
// 品种切换: 按需加载 3d_data/<PROD>.json (时间轴到 2010, 每品种数据较大故不内联)
async function loadProd(prod){
  const tok = ++loadToken;
  PROD = prod;
  document.getElementById('pName').textContent = `${prod} 加载中…`;
  let raw;
  try{
    const resp = await fetch('/futurebasic/3d_data/' + prod + '.json');
    if(!resp.ok) throw new Error('HTTP ' + resp.status);
    raw = await resp.json();
  }catch(err){
    if(tok === loadToken) document.getElementById('pName').textContent = `${prod} 数据加载失败`;
    return;
  }
  if(tok !== loadToken) return;      // 加载期间已切换到其它品种
  RAW = raw;
  const n = RAW.axis.length;
  yaw = DEF.yaw; pitch = DEF.pitch; zoom = DEF.zoom; panX = DEF.panX; panY = DEF.panY;
  sliceT = -1;
  buildTlTicks();
  applyRange(0, n - 1);              // 默认显示全量 (2010 → 今天)
}

// 双端点时间轴: 在当前区间上画年份刻度
function buildTlTicks(){
  const box = document.getElementById('tlTicks');
  if(!RAW){ box.innerHTML = ''; return; }
  const n = RAW.axis.length, span = (n - 1) || 1;
  const y0 = parseInt(RAW.axis[0].slice(0, 4)), y1 = parseInt(RAW.axis[n-1].slice(0, 4));
  const step = (y1 - y0) > 16 ? 4 : ((y1 - y0) > 8 ? 2 : 1);
  let h = '';
  for(let yr = y0; yr <= y1; yr++){
    if(yr % step !== 0 && yr !== y0) continue;
    const i = RAW.axis.findIndex(a => a.startsWith(String(yr)));
    if(i < 0) continue;
    const x = (i / span * 100).toFixed(2);
    h += `<i class="mj" style="left:${x}%"><b>${yr}</b></i>`;
  }
  box.innerHTML = h;
}

// 时间窗口预设: 从最新交易日往回 years 年 (0 = 全部)
function presetRange(years){
  const n = RAW.axis.length;
  if(!years) return [0, n - 1];
  const last = RAW.axis[n - 1];
  const target = String(parseInt(last.slice(0, 4)) - years) + last.slice(4);
  let i = RAW.axis.findIndex(a => a >= target);
  if(i < 0) i = 0;
  return [i, n - 1];
}
const TL_PRESETS = [['tbAll', 0], ['tb8', 8], ['tb4', 4], ['tb2', 2], ['tb1', 1]];

// 应用时间窗口: 裁剪各合约序列, 重建可见数据 (价格范围/切面/升贴水面板一并更新)
function applyRange(a, b){
  if(!RAW) return;
  const n = RAW.axis.length;
  a = Math.max(0, Math.min(n - 1, a | 0));
  b = Math.max(0, Math.min(n - 1, b | 0));
  if(a > b) a = b;
  T0 = a; T1 = b;
  paintTlSlider();
  const rows = [];
  for(const r of RAW.rows){
    const lo = Math.max(r.t0, T0), hi = Math.min(r.t1, T1);
    if(hi < lo) continue;
    const i0 = lo - r.t0, i1 = hi - r.t0 + 1;
    rows.push({sym: r.sym, mat: r.mat, t0: lo - T0, t1: hi - T0,
               p: r.p.slice(i0, i1), v: r.v.slice(i0, i1), oi: r.oi.slice(i0, i1)});
  }
  DATA = {axis: RAW.axis.slice(T0, T1 + 1), rows,
          mult: RAW.mult, cn: RAW.cn, exch: RAW.exch, chain: RAW.chain, scale: RAW.scale};
  NT = DATA.axis.length;
  NR = DATA.rows.length;
  PSC = DATA.scale || 1;          // 显示缩放: 数据已 ÷PSC, 显示时乘回
  pmin = Infinity; pmax = -Infinity;
  for(const r of DATA.rows) for(const p of r.p){ if(p<pmin)pmin=p; if(p>pmax)pmax=p; }
  if(!isFinite(pmin)){ pmin = 0; pmax = 1; }
  // pmin/pmax 保持缩放域 (与数据一致); 标尺显示时由 fmtP 乘回 PSC
  const step = pickStep((pmax - pmin) * PSC) * PSC;
  pmin = Math.floor(pmin / step) * step;
  pmax = Math.ceil(pmax / step) * step;
  if(pmax <= pmin) pmax = pmin + step;
  if(sliceT >= NT) sliceT = -1;    // 切面超出新窗口 → 取消
  updateHead();
  updateTlUI();
  if(typeof updateSlicePanel === 'function') updateSlicePanel();
  render();
}

// 标题/副标题 + 控件状态
function updateHead(){
  const atToday = (T1 >= RAW.axis.length - 1);
  const mult = DATA.mult ? (' 乘数 ' + DATA.mult) : '';
  document.getElementById('pName').textContent = `${DATA.cn} ${PROD}`;
  document.title = `${DATA.cn} ${PROD} 3D 行情曲面`;
  document.getElementById('subLine').innerHTML =
    `X = 时间(${DATA.axis[0].slice(0,4)}-${DATA.axis[0].slice(4,6)} → ${DATA.axis[NT-1].slice(0,4)}-${DATA.axis[NT-1].slice(4,6)}, ${NT} 交易日) · `+
    `Y = 合约(按挂牌先后) · Z = 收盘价(${NR} 合约${mult}) · 拖动旋转 / 滚轮缩放 · 悬停查看 · `+
    `<a href="/futurebasic/">返回品种图鉴</a> · `+
    `<a href="/futurebasic/index.html?focus=${PROD}">图鉴详情</a>`;
  // 隐藏已到期合约只在全量窗口 (右端=最新交易日) 有意义: 历史窗口内所有合约都已到期
  const ck = document.getElementById('ckHideExp');
  ck.disabled = !atToday;
  ck.parentElement.style.opacity = atToday ? '' : '.45';
  ck.parentElement.title = atToday ? '' : '仅时间范围右端为最新交易日时生效';
}

// 时间轴控件文案: 起止日期 + 当前区间交易日数 + 预设按钮高亮
function updateTlUI(){
  const ym = k => RAW.axis[k].slice(0,4) + '-' + RAW.axis[k].slice(4,6);
  document.getElementById('tlFrom').textContent = ym(T0);
  document.getElementById('tlTo').textContent = ym(T1);
  document.getElementById('tlCnt').textContent = `${NT} 交易日`;
  // 只高亮最窄的那个匹配预设 (品种历史较短时「近8年」与「全部」区间可能重叠)
  const order = TL_PRESETS.map(([id, yrs]) => ({id, yrs})).sort((a, b) => a.yrs - b.yrs);
  let onId = null;
  for(const {id, yrs} of order){
    const [a, b] = presetRange(yrs);
    if(a === T0 && b === T1){ onId = id; break; }
  }
  for(const [id] of TL_PRESETS) document.getElementById(id).classList.toggle('on', id === onId);
  for(const [id, yrs] of TL_PRESETS){
    // 品种历史比预设跨度还短时 (如 LH 仅 2021 起) → 预设无效, 置灰
    const [a] = presetRange(yrs);
    document.getElementById(id).classList.toggle('dis', yrs > 0 && a === 0);
  }
}

// 滑杆拖动用 rAF 合帧, 避免每帧重建多份大数组
let tlRaf = 0;
function scheduleRange(a, b){
  if(tlRaf) cancelAnimationFrame(tlRaf);
  tlRaf = requestAnimationFrame(() => { tlRaf = 0; applyRange(a, b); });
}

// ---- 相机 ----
let yaw = 0, pitch = 1.40, zoom = 1.05, panX = 0, panY = -60;
const DEF = {yaw:0, pitch:1.40, zoom:1.05, panX:0, panY:-60};   // 默认正视图

// 视图预设: yaw=绕价格轴旋转, pitch=俯仰角 (正视图=俯视, 顶视图=平视)
const VIEWS = {
  front: {yaw: 0,          pitch: 0,          zoom: 1.00, panX: 0,   panY: 0,   name: '顶视图'},
  top:   {yaw: 0,          pitch: 1.40,       zoom: 1.05, panX: 0,   panY: -60, name: '正视图'},
  side:  {yaw: -1.5708,    pitch: 1.40,       zoom: 1.05, panX: 0,   panY: -60, name: '侧视图'},   // 从正视图右边往左看
  iso:   {yaw: -0.38,      pitch: 0.36,       zoom: 0.92, panX: 130, panY: 95,  name: '轴测图'},
};
function setView(v){
  const p = VIEWS[v];
  yaw = p.yaw; pitch = p.pitch; zoom = p.zoom; panX = p.panX; panY = p.panY;
  render();
}
let showMesh = true, showFill = true, showBack = false, hideExpired = true;
let showSlice = false;          // 时间切面开关
let sliceT = -1;                // 切面对应交易日索引 (-1 = 未激活)

// 合约色带: 早合约暖色 → 晚合约冷色 (模块级, render 与升贴水面板共用)
const col = j => {
  const t = j / Math.max(1, NR-1);
  const hue = 130 - t * 130;     // 130(绿) → 0(红)
  return `hsl(${hue}, 62%, 55%)`;
};
// 可见合约索引映射 (render 中更新, hover 处理器共用)
let visIdx = [], yOf = null, lastDate = null;

// 3D → 2D 投影 (绕 z 轴 yaw, 绕 x 轴 pitch, 正交投影)
function proj(x, y, z){
  // x∈[0,1] 时间, y∈[0,1] 合约, z∈[0,1] 价格 (已归一化, 居中)
  const cx = x-0.5, cy = y-0.5, cz = z-0.5;
  const SY = Math.sin(yaw), CY = Math.cos(yaw);
  const SP = Math.sin(pitch), CP = Math.cos(pitch);
  // yaw 旋转 (绕 z)
  let X = cx*CY - cy*SY, Y = cx*SY + cy*CY, Z = cz;
  // pitch 旋转 (绕 x)
  let Y2 = Y*CP - Z*SP, Z2 = Y*SP + Z*CP;
  const S = 620 * zoom;
  return [W/2 + panX + X*S, H/2 + panY - Y2*S, Z2];  // Z2 用于深度排序
}

function fmtDate(s){ return s.slice(0,4)+'-'+s.slice(4,6)+'-'+s.slice(6,8); }

// ---- 左下角 3D 控制球 (方位球): 实时反映相机朝向, 可拖动旋转 ----------------
const GZ = document.getElementById('gizmo'), gctx = GZ.getContext('2d');
const GW = 124, GH = 124, GR = 32;
GZ.width = GW * devicePixelRatio; GZ.height = GH * devicePixelRatio;
GZ.style.width = GW + 'px'; GZ.style.height = GH + 'px';
gctx.scale(devicePixelRatio, devicePixelRatio);

// 与 proj() 完全相同的旋转, 但无平移/无缩尺 (返回屏幕 x, 屏幕 y, 深度)
function gizRot(a, b, c){
  const SY = Math.sin(yaw), CY = Math.cos(yaw);
  const SP = Math.sin(pitch), CP = Math.cos(pitch);
  const X = a*CY - b*SY, Y = a*SY + b*CY;
  return [X, Y*CP - c*SP, Y*SP + c*CP];
}

function drawGizmo(){
  const cx0 = GW/2, cy0 = GH/2;
  gctx.clearRect(0, 0, GW, GH);
  // 球体底盘
  gctx.beginPath(); gctx.arc(cx0, cy0, GR, 0, 7);
  gctx.fillStyle = 'rgba(18,26,38,.78)'; gctx.fill();
  gctx.strokeStyle = 'rgba(120,140,170,.38)'; gctx.lineWidth = 1; gctx.stroke();
  // 三个参考环 (球体线框)
  const rings = [
    [[1,0,0],[0,1,0]],
    [[1,0,0],[0,0,1]],
    [[0,1,0],[0,0,1]],
  ];
  gctx.strokeStyle = 'rgba(96,116,146,.30)'; gctx.lineWidth = 1;
  for(const [u, v] of rings){
    gctx.beginPath();
    for(let k = 0; k <= 44; k++){
      const t = k/44*Math.PI*2, ct = Math.cos(t), st = Math.sin(t);
      const [px, py] = gizRot(u[0]*ct + v[0]*st, u[1]*ct + v[1]*st, u[2]*ct + v[2]*st);
      k ? gctx.lineTo(cx0 + px*GR, cy0 - py*GR) : gctx.moveTo(cx0 + px*GR, cy0 - py*GR);
    }
    gctx.stroke();
  }
  // 三根坐标轴: 时间(红) / 合约(绿) / 价格(蓝)
  const axes = [
    {v:[1,0,0], c:'#e0625f', n:'时间'},
    {v:[0,1,0], c:'#4fc07a', n:'合约'},
    {v:[0,0,1], c:'#5aa0ff', n:'价格'},
  ];
  gctx.textBaseline = 'middle';
  for(const ax of axes){
    const [px, py] = gizRot(ax.v[0], ax.v[1], ax.v[2]);
    const ex = cx0 + px*GR, ey = cy0 - py*GR;
    gctx.strokeStyle = ax.c; gctx.lineWidth = 1.8;
    gctx.beginPath(); gctx.moveTo(cx0, cy0); gctx.lineTo(ex, ey); gctx.stroke();
    gctx.fillStyle = ax.c;
    gctx.beginPath(); gctx.arc(ex, ey, 2.6, 0, 7); gctx.fill();
  }
  // 轴标签: 对齐到 8 个固定方位槽位 (防重叠) + 外圈固定半径 (不压圆盘)
  gctx.font = '9px sans-serif'; gctx.textAlign = 'center'; gctx.textBaseline = 'middle';
  const proj2 = axes.map(ax => {
    const [px, py] = gizRot(ax.v[0], ax.v[1], ax.v[2]);
    return {ax, px, py, L: Math.hypot(px, py)};
  });
  // 越长的轴优先占槽位; 共 8 个槽 (每 45°)
  const used = new Array(8).fill(false);
  proj2.slice().sort((a, b) => b.L - a.L).forEach(o => {
    const ang = Math.atan2(-o.py, o.px);                       // 屏幕坐标下的方位角
    const base = Math.round(ang / (Math.PI/4));                 // 最近的槽位
    let slot = -1;
    for(let d = 0; d <= 4 && slot < 0; d++){
      for(const s of (d === 0 ? [0] : [d, -d])){
        const k = ((base + s) % 8 + 8) % 8;
        if(!used[k]){ slot = k; break; }
      }
    }
    if(slot < 0) slot = ((base % 8) + 8) % 8;
    used[slot] = true;
    const sa = slot * Math.PI/4;
    gctx.fillStyle = o.ax.c;
    gctx.fillText(o.ax.n, cx0 + Math.cos(sa) * (GR + 14), cy0 + Math.sin(sa) * (GR + 14));
  });
  // 中心点
  gctx.fillStyle = 'rgba(160,180,200,.85)';
  gctx.beginPath(); gctx.arc(cx0, cy0, 1.8, 0, 7); gctx.fill();
}

// ---- 渲染 ----
function render(){
  ctx.clearRect(0,0,W,H);
  ctx.fillStyle = '#12151d'; ctx.fillRect(0,0,W,H);

  const lastDate2 = DATA.axis[NT-1];   // 最新交易日, 判断合约是否已到期
  lastDate = lastDate2;

  const rows = DATA.rows;
  // 可见合约索引映射: 隐藏已到期时 y 轴压缩到剩余合约范围
  visIdx = [];                        // visIdx[j] = 可见序号, -1 表示隐藏
  for(let j = 0; j < rows.length; j++){
    visIdx[j] = (hideExpired && DATA.axis[rows[j].t1] < lastDate) ? -1 : visIdx.length;
  }
  const NV = Math.max(1, visIdx.length);   // 可见合约数
  yOf = j => visIdx[j] < 0 ? 0 : (visIdx.length === 1 ? 0.5 : visIdx[j]/(NV-1));

  // 收集可画线段 (合约, 深度)
  const segs = [];
  for(let j = 0; j < rows.length; j++){
    const r = rows[j];
    if(visIdx[j] < 0) continue;   // 已到期合约不画
    const y = yOf(j);
    if(!showBack && y < -0.001) continue;   // 正视时不隐藏任何合约
    // 折线: 相邻时间点
    const pts2 = [];
    for(let i = 0; i < r.p.length; i++){
      const x = (r.t0 + i) / (NT - 1);
      const z = 1 - (r.p[i] - pmin) / (pmax - pmin);   // 高价在上
      const [px, py, pz] = proj(x, y, z);
      pts2.push([px, py, pz]);
    }
    for(let i = 0; i < pts2.length - 1; i++)
      segs.push({a: pts2[i], b: pts2[i+1], j, depth: (pts2[i][2]+pts2[i+1][2])/2});
  }
  // 远到近排序
  segs.sort((s1, s2) => s1.depth - s2.depth);

  // 曲面填充 (按合约条带, 画家底 → 前)
  if(showFill){
    for(let j = 0; j < rows.length; j++){
      const r = rows[j];
      if(visIdx[j] < 0) continue;
      const y0 = yOf(j);
      const y1 = visIdx[j]+1 < NV ? (visIdx[j]+1)/(NV-1) : y0;
      const strip = [];
      for(let i = 0; i < r.p.length; i++){
        const x = (r.t0 + i) / (NT - 1);
        const z = 1 - (r.p[i] - pmin) / (pmax - pmin);   // 高价在上
        strip.push(proj(x, y0, z));
        strip.push(proj(x, y1, Math.min(1, z * 1.001)));
      }
      ctx.beginPath();
      for(let i = 0; i < strip.length; i += 2){
        if(i === 0) ctx.moveTo(strip[i][0], strip[i][1]);
        else ctx.lineTo(strip[i][0], strip[i][1]);
      }
      for(let i = strip.length - 2; i >= 0; i -= 2)
        ctx.lineTo(strip[i][0], strip[i][1]);
      ctx.closePath();
      const t = j / Math.max(1, NR-1);
      ctx.fillStyle = `hsla(${130 - t*130}, 55%, 45%, .28)`;
      ctx.fill();
    }
  }

  // 折线
  ctx.lineWidth = 1.6;
  for(const s of segs){
    ctx.strokeStyle = col(s.j);
    ctx.globalAlpha = 0.55 + 0.45 * ((s.depth + 0.5));
    ctx.beginPath(); ctx.moveTo(s.a[0], s.a[1]); ctx.lineTo(s.b[0], s.b[1]); ctx.stroke();
  }
  ctx.globalAlpha = 1;

  // 底面网格 (时间 × 价格) — 正视时网格退化, 不画
  const flatView = pitch < 0.12 && Math.abs(yaw) < 0.15;
  if(showMesh && !flatView){
    ctx.strokeStyle = 'rgba(80,90,110,.35)'; ctx.lineWidth = 1;
    // 横线: 价格刻度
    for(let k = 0; k <= 5; k++){
      const z = k/5;
      ctx.beginPath();
      for(let i = 0; i <= 40; i++){
        const [px, py] = proj(i/40, 1.02, z);
        i ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
      }
      ctx.stroke();
      const [lx, ly] = flatView ? [232, proj(1.0, 1.02, z)[1]] : proj(1.03, 1.02, z);
      ctx.fillStyle = '#6b7280'; ctx.font = '12px sans-serif';
      ctx.textAlign = pitch < 0.12 && Math.abs(yaw) < 0.15 ? 'right' : 'left';
      ctx.fillText(fmtP(pmax - z*(pmax-pmin)), lx - (pitch < 0.12 ? 0 : -6), ly + 4);
      ctx.textAlign = 'left';
    }
    // 纵线: 年份 (按交易日索引定位; 轴上每年交易日数 242/243/239, 近似均匀)
    // 年份取自当前时间窗口实际区间; 跨度大时抽稀标签 (每 ~2 年一条, 防叠字)
    const y0 = parseInt(DATA.axis[0].slice(0, 4)), y1 = parseInt(DATA.axis[NT-1].slice(0, 4));
    const yrSpan = y1 - y0 + 1;
    const yrStep = yrSpan > 20 ? 4 : (yrSpan > 10 ? 2 : 1);
    for(let yr = y0; yr <= y1; yr++){
      if(yr % yrStep !== 0 && yr !== y0) continue;
      // 取该年首个交易日索引 (轴上 242/243/239 天, 近似均匀)
      const i = DATA.axis.findIndex(a => a.startsWith(String(yr)));
      if(i < 0) continue;
      const x = i/(NT-1);
      ctx.beginPath();
      for(let k = 0; k <= 20; k++){
        const [px, py] = proj(x, 1.02, k/20);
        k ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
      }
      ctx.stroke();
      const [lx, ly] = proj(x, 1.06, 0);
      // 年份标签夹到画布内 (2010 起点处会与合约标签叠在左上角之外)
      const ylx = Math.max(24, Math.min(W - 24, lx - 10)), yly = Math.max(16, Math.min(H - 6, ly + 14));
      ctx.fillStyle = '#8a93a6'; ctx.font = '13px sans-serif';
      ctx.fillText(String(yr), ylx, yly);
    }
    // (合约标签在网格分支外统一绘制)
  }

  // y 轴: 合约标签 (隔一个标一个; 隐藏已到期模式下显示全部)
  ctx.font = '11px sans-serif';
  if(flatView){
    // 平视: 固定标签列 + 去重散开 (投影 y 重合, 跟随无意义)
    const labCand = [];
    for(let j = 0; j < NR; j++){
      if(visIdx[j] < 0) continue;
      if(!hideExpired && j % 2) continue;
      const y = yOf(j);
      labCand.push({j, lx: 168, ly: Math.max(12, Math.min(H - 4, proj(0, y, 0)[1]))});
    }
    labCand.sort((a, b) => a.ly - b.ly);
    const MIN_GAP = 12;
    for(let i = 1; i < labCand.length; i++){
      if(labCand[i].ly - labCand[i-1].ly < MIN_GAP)
        labCand[i].ly = labCand[i-1].ly + MIN_GAP;
    }
    if(labCand.length && labCand[labCand.length-1].ly > H - 4){
      const shift = labCand[labCand.length-1].ly - (H - 4);
      for(const c of labCand) c.ly = Math.max(12, c.ly - shift);
    }
    for(const c of labCand){
      ctx.fillStyle = col(c.j);
      ctx.textAlign = 'right';
      ctx.fillText(DATA.rows[c.j].sym.slice(2), c.lx, c.ly + 4);
    }
    ctx.textAlign = 'left';
  } else {
    // 3D 视角: 标签跟随投影位置 (合约行近端起点), 越界则跳过不画
    ctx.textAlign = 'right';
    for(let j = 0; j < NR; j++){
      if(visIdx[j] < 0) continue;
      if(!hideExpired && j % 2) continue;
      const y = yOf(j);
      const [lx, ly] = proj(0, y, 0);
      if(lx < 30 || lx > W - 10 || ly < 14 || ly > H - 6) continue;
      ctx.fillStyle = col(j);
      ctx.fillText(DATA.rows[j].sym.slice(2), lx - 8, ly + 4);
    }
    ctx.textAlign = 'left';
  }

  // 轴标题
  ctx.fillStyle = '#8a93a6'; ctx.font = '14px sans-serif';
  const [tx, ty] = proj(0.5, 1.12, 0);
  ctx.textAlign = 'center';
  ctx.fillText('时间 →', Math.max(60, Math.min(W - 60, tx)), Math.max(20, Math.min(H - 10, ty + 22)));
  ctx.textAlign = 'left';
  if(!flatView){
    const [zx, zy] = proj(-0.06, 1.02, 0.5);
    ctx.fillText('价格 →', zx - 40, zy);
  } else {
    // 正视: 画布左侧独立价格标尺 (纯 2D, 不经投影)
    const PX0 = 245, PX1 = W - 40, PY0 = H/2 + 0.5*620*zoom*0.62, PY1 = H/2 - 0.5*620*zoom*0.62; // 画布 y: PY0=下(高价), PY1=上(低价)
    ctx.font = '12px sans-serif'; ctx.textAlign = 'right';
    for(let k = 0; k <= 5; k++){
      const z = k/5;                       // z=0 → 低价 → 画布上方
      const y = PY1 + (PY0 - PY1) * z;     // 线性: z=0 在 PY1(上), z=1 在 PY0(下)
      ctx.strokeStyle = 'rgba(80,90,110,.28)';
      ctx.beginPath(); ctx.moveTo(PX0, y); ctx.lineTo(PX1, y); ctx.stroke();
      ctx.fillStyle = '#6b7280';
      ctx.fillText(fmtP(pmax - z*(pmax-pmin)), PX0 - 14, y + 4);
    }
    ctx.textAlign = 'left';
    ctx.fillText('↑ 价格', 60, PY1 - 10);
  }

  // 时间切面: 垂直于时间轴的半透明平面 + 各合约交点
  if(showSlice && sliceT >= 0 && sliceT < NT){
    const x = sliceT / (NT - 1);
    const P = (yy, zz) => proj(x, yy, zz);
    const [ax, ay] = P(-0.02, 0), [bx, by] = P(1.02, 0);
    const [cx2, cy2] = P(1.02, 1), [dx2, dy2] = P(-0.02, 1);
    ctx.fillStyle = 'rgba(90,160,255,.10)';
    ctx.strokeStyle = 'rgba(90,160,255,.55)';
    ctx.lineWidth = 1.2;
    ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.lineTo(cx2, cy2); ctx.lineTo(dx2, dy2); ctx.closePath();
    ctx.fill(); ctx.stroke();
    // 各合约交点标记 + 合约短标 (不受隐藏已到期影响)
    ctx.font = '10px sans-serif';
    for(let j = 0; j < NR; j++){
      const r = DATA.rows[j];
      const ti = sliceT - r.t0;
      if(ti < 0 || ti >= r.p.length) continue;
      const y = j/(NR-1);
      const z = 1 - (r.p[ti] - pmin) / (pmax - pmin);
      const [mx2, my2] = P(y, z);
      const dim = visIdx[j] < 0;
      ctx.fillStyle = col(j);
      ctx.globalAlpha = dim ? 0.35 : 1;
      ctx.beginPath(); ctx.arc(mx2, my2, 3, 0, 7); ctx.fill();
      ctx.textAlign = 'left';
      ctx.fillText(DATA.rows[j].sym.slice(2), mx2 + 6, my2 + 3);
      ctx.globalAlpha = 1;
    }
    // 切面日期标注 (顶部)
    const [lx2, ly2] = P(1.02, 1.02);
    ctx.fillStyle = '#5aa0ff'; ctx.font = '12px sans-serif';
    ctx.textAlign = 'left';
    ctx.fillText(fmtDate(DATA.axis[sliceT]), lx2 + 6, ly2 - 4);
  }

  drawGizmo();          // 左下角 3D 控制球 (与相机同步)
}

// ---- 交互 ----
let drag = null;
CV.addEventListener('mousedown', e => { drag = {x:e.clientX, y:e.clientY, yaw, pitch, panX, panY, shift:e.shiftKey}; });
window.addEventListener('mousemove', e => {
  if(!drag) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if(drag.shift){ panX = drag.panX + dx; panY = drag.panY + dy; }
  else { yaw = drag.yaw + dx*0.008; pitch = Math.max(0, Math.min(1.5, drag.pitch + dy*0.006)); }
  render();
});
window.addEventListener('mouseup', () => drag = null);
CV.addEventListener('wheel', e => {
  e.preventDefault();
  zoom = Math.max(0.4, Math.min(3.5, zoom * (e.deltaY < 0 ? 1.1 : 0.9)));
  render();
}, {passive:false});
CV.addEventListener('dblclick', () => { yaw=DEF.yaw; pitch=DEF.pitch; zoom=DEF.zoom; panX=DEF.panX; panY=DEF.panY; render(); });

// 控制球交互: 拖动旋转 (与主画布一致), 双击复位
GZ.addEventListener('mousedown', e => {
  drag = {x:e.clientX, y:e.clientY, yaw, pitch, panX, panY, shift:false};
  e.preventDefault();
});
GZ.addEventListener('dblclick', () => { yaw=DEF.yaw; pitch=DEF.pitch; zoom=DEF.zoom; panX=DEF.panX; panY=DEF.panY; render(); });

// 悬停提示
const tip = document.getElementById('tip');
const slicePanel = document.getElementById('slicePanel');
const sliceChart = document.createElement('canvas');
sliceChart.style.cssText = 'display:block;margin-top:8px;width:226px;height:130px';
slicePanel.appendChild(sliceChart);

function fmtPct(v){ return (v >= 0 ? '+' : '') + v.toFixed(2) + '%'; }

function fmtVol(v){
  if(v >= 100000000) return (v/100000000).toFixed(2) + '亿';
  if(v >= 10000) return (v/10000).toFixed(1) + '万';
  return String(Math.round(v));
}

// 切面下方折线图: 价格 / 成交量 / 持仓量 (横轴 = 到期日从早到晚)
function drawSliceChart(items){
  const CW = 226, CH = 130;
  if(!items.length){ sliceChart.style.display = 'none'; return; }
  sliceChart.width = CW * devicePixelRatio;
  sliceChart.height = CH * devicePixelRatio;
  sliceChart.style.width = CW + 'px'; sliceChart.style.height = CH + 'px';
  const c2 = sliceChart.getContext('2d');
  c2.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
  c2.clearRect(0, 0, CW, CH);
  // 边距加大: 首尾数据点/柱子/标签不再被画布边缘裁剪
  const L = 12, R = 12, T = 12, B = 14;
  const iw = CW - L - R, ih = CH - T - B;
  const n = items.length;
  const xs = i => L + (n === 1 ? iw/2 : iw * i / (n - 1));
  const pmin2 = Math.min(...items.map(it => it.p));
  const pmax2 = Math.max(...items.map(it => it.p));
  const vmax = Math.max(...items.map(it => Math.max(it.v, it.oi))) || 1;
  const ysP = v => T + ih * (1 - (v - pmin2) / Math.max(1, pmax2 - pmin2)) * 0.92;
  const ysO = v => T + ih * (1 - v / vmax * 0.92);
  // 网格底线
  c2.strokeStyle = 'rgba(80,90,110,.25)'; c2.lineWidth = 1;
  c2.beginPath(); c2.moveTo(L, T + ih); c2.lineTo(L + iw, T + ih); c2.stroke();
  const line = (key, ys, color, dash) => {
    c2.strokeStyle = color; c2.lineWidth = 1.5;
    c2.setLineDash(dash || []);
    c2.beginPath();
    for(let i = 0; i < n; i++){
      const x = xs(i), y = ys(items[i][key]);
      i ? c2.lineTo(x, y) : c2.moveTo(x, y);
    }
    c2.stroke();
    c2.setLineDash([]);
    for(let i = 0; i < n; i++){
      c2.fillStyle = color;
      c2.beginPath(); c2.arc(xs(i), ys(items[i][key]), 2, 0, 7); c2.fill();
    }
  };
  // 成交量/持仓量: 柱状图 (底部对齐)
  const barW = Math.max(2, Math.min(10, iw / n * 0.32));
  const bar = (key, ys, color) => {
    c2.fillStyle = color;
    for(let i = 0; i < n; i++){
      const x = xs(i), y = ys(items[i][key]);
      const off = key === 'v' ? -barW/2 - 1 : barW/2 + 1;   // 成交量柱左偏, 持仓量柱右偏
      c2.fillRect(x + off - barW/2, y, barW, T + ih - y);
    }
  };
  bar('oi', ysO, 'rgba(138,147,166,.75)');   // 持仓量: 灰柱 (右)
  bar('v', ysO, 'rgba(224,165,92,.85)');     // 成交量: 橙柱 (左)
  line('p', ysP, '#5aa0ff');                 // 价格: 蓝实线
  // 横轴标签: 合约到期月 (首尾对齐到画布内侧, 防被裁剪)
  c2.fillStyle = '#6b7280'; c2.font = '9px sans-serif';
  for(let i = 0; i < n; i++){
    c2.textAlign = i === 0 ? 'left' : i === n - 1 ? 'right' : 'center';
    c2.fillText(items[i].mat.replace('-', ''), xs(i), CH - 3);
  }
  // 图例
  c2.textAlign = 'left'; c2.font = '9px sans-serif';
  c2.fillStyle = '#5aa0ff'; c2.fillText('— 价格', L + 2, 9);
  c2.fillStyle = '#e0a55c'; c2.fillText('▮ 成交量', L + 48, 9);
  c2.fillStyle = '#8a93a6'; c2.fillText('▮ 持仓量', L + 108, 9);
  sliceChart.style.display = 'block';
}

// 更新切面升贴水面板: 该日所有合约价格 (不受隐藏已到期影响), 按到期日从早到晚
function updateSlicePanel(){
  if(!showSlice || sliceT < 0 || sliceT >= NT){ slicePanel.style.display = 'none'; return; }
  const dt = fmtDate(DATA.axis[sliceT]);
  const items = [];
  for(let j = 0; j < NR; j++){
    const r = DATA.rows[j];
    const ti = sliceT - r.t0;
    if(ti < 0 || ti >= r.p.length) continue;
    items.push({sym: r.sym, mat: r.mat, p: r.p[ti], v: r.v[ti], oi: r.oi[ti], j});
  }
  items.sort((a, b) => a.mat < b.mat ? -1 : a.mat > b.mat ? 1 : 0);   // 到期日从早到晚
  // 主力/次主力: 持仓量最大/次大 (单次遍历, 避免覆盖)
  let oiMax = -1, oiMax2 = -1;
  for(const it of items){
    if(it.oi > oiMax){ oiMax2 = oiMax; oiMax = it.oi; }
    else if(it.oi > oiMax2){ oiMax2 = it.oi; }
  }
  for(const it of items){ it.rank = (it.oi === oiMax) ? 1 : (it.oi === oiMax2 ? 2 : 0); }
  let html = `<div class="hd">时间切面 · 升贴水</div><div class="dt">${dt}</div>`;
  if(items.length){
    html += `<table><tr style="color:#8a93a6"><td>合约</td><td style="text-align:right">价格</td><td style="text-align:right">升贴水</td><td style="text-align:right">成交量</td><td style="text-align:right">持仓量</td></tr>`;
    for(const it of items){
      const prem = (it.p - items[0].p) / items[0].p * 100;   // 相对最近月
      const cls = prem > 0 ? 'up' : prem < 0 ? 'dn' : '';
      const dim = visIdx[it.j] < 0 ? ' opacity:.45;' : '';
      // 主力(持仓量最大)=蓝色粗体; 次主力(次大)=绿色
      let nameStyle = `color:${col(it.j)}`;
      if(it.rank === 1) nameStyle = 'color:#5aa0ff;font-weight:700';
      else if(it.rank === 2) nameStyle = 'color:#3ddc84;font-weight:600';
      html += `<tr style="${dim}"><td style="${nameStyle}">${it.sym.slice(2)}${it.rank===1?' ★':it.rank===2?' ☆':''}</td>` +
        `<td style="text-align:right">${fmtP(it.p)}</td>` +
        `<td class="${cls}" style="text-align:right">${fmtPct(prem)}</td>` +
        `<td style="text-align:right">${fmtVol(it.v)}</td>` +
        `<td style="text-align:right">${fmtVol(it.oi)}</td></tr>`;
    }
    html += `</table>`;
  } else {
    html += `<div style="color:#6b7280">该日无在挂牌合约</div>`;
  }
  // 保留折线图画布: 先摘出再重建内容
  const chartEl = sliceChart;
  slicePanel.innerHTML = html;
  slicePanel.appendChild(chartEl);
  slicePanel.style.display = 'block';
  drawSliceChart(items);
}

CV.addEventListener('mousemove', e => {
  if(drag){ tip.style.display='none'; return; }
  const rect = CV.getBoundingClientRect();
  const mx = (e.clientX - rect.left) * (W/rect.width);
  const my = (e.clientY - rect.top) * (H/rect.height);
  // 时间切面: 反解鼠标位置对应的时间索引 (在切面平面范围内搜索)
  if(showSlice){
    let bt = -1, bdt = 1e18;
    for(let t = 0; t < NT; t += 2){
      const x = t/(NT-1);
      for(let k = 0; k <= 12; k++){
        for(let m2 = 0; m2 <= 6; m2++){
          const [px, py] = proj(x, -0.02 + 1.04*k/12, m2/6);
          const d = Math.hypot(px - mx, py - my);
          if(d < bdt){ bdt = d; bt = t; }
        }
      }
    }
    if(bdt < 45 && bt >= 0){
      if(bt !== sliceT){ sliceT = bt; render(); }
      updateSlicePanel();
    } else {
      sliceT = -1; render(); updateSlicePanel();
    }
  }
  // 找最近的折线点
  let best = null, bd = 18*18;
  for(let j = 0; j < DATA.rows.length; j++){
    const r = DATA.rows[j];
    if(visIdx[j] < 0) continue;
    const y = yOf(j);
    for(let i = 0; i < r.p.length; i += 2){
      const x = (r.t0+i)/(NT-1);
      const z = 1 - (r.p[i]-pmin)/(pmax-pmin);
      const [px, py] = proj(x, y, z);
      const d2 = (px-mx)**2 + (py-my)**2;
      if(d2 < bd){ bd = d2; best = {j, i, px, py}; }
    }
  }
  if(best){
    const r = DATA.rows[best.j];
    const tIdx = r.t0 + best.i;
    const dt = DATA.axis[tIdx];
    tip.style.display = 'block';
    tip.style.left = Math.min(e.clientX+14, innerWidth-220)+'px';
    tip.style.top = (e.clientY+14)+'px';
    tip.innerHTML = `<b>${r.sym}</b> <span style="color:#8a93a6">到期 ${r.mat.replace('-', '年')}月</span><br>`+
      `<span class="big">${fmtP(r.p[best.i])}</span> ${DATA.mult ? '元' : '点'}<br>`+
      `${fmtDate(dt)}`;
  }else tip.style.display = 'none';
});

document.getElementById('ckMesh').onchange = e => { showMesh = e.target.checked; render(); };
document.getElementById('ckFill').onchange = e => { showFill = e.target.checked; render(); };
document.getElementById('ckBack').onchange = e => { showBack = e.target.checked; render(); };
document.getElementById('ckHideExp').onchange = e => { hideExpired = e.target.checked; render(); };
document.getElementById('ckSlice').onchange = e => {
  showSlice = e.target.checked;
  if(!showSlice){ sliceT = -1; slicePanel.style.display = 'none'; }
  render();
};
document.getElementById('vbFront').onclick = () => setView('front');
document.getElementById('vbTop').onclick   = () => setView('top');
document.getElementById('vbIso').onclick   = () => setView('iso');
document.getElementById('vbSide').onclick  = () => setView('side');

// 品种切换下拉框 (支持 ?prod=XX 指定默认品种)
document.getElementById('prodSel').onchange = e => loadProd(e.target.value);
const urlProd = new URLSearchParams(location.search).get('prod');
const initProd = (urlProd && PRODS.includes(urlProd)) ? urlProd
                : (PRODS.includes('LH') ? 'LH' : PRODS[0]);
document.getElementById('prodSel').value = initProd;

// 双端点时间轴: 根据 T0/T1 画选区与两个圆点 (两端点共享同一根轨道)
const TL_PAD = 9;   // 圆点半径, 使 0%/100% 的圆点不超出轨道
function paintTlSlider(){
  if(!RAW) return;
  const span = (RAW.axis.length - 1) || 1;
  const fa = T0 / span, fb = T1 / span;
  const px = f => `calc(${TL_PAD}px + (100% - ${2 * TL_PAD}px) * ${f.toFixed(5)})`;
  const sel = document.getElementById('tlSel');
  sel.style.left = px(fa);
  sel.style.width = `calc((100% - ${2 * TL_PAD}px) * ${Math.max(0, fb - fa).toFixed(5)})`;
  document.getElementById('tlA').style.left = px(fa);
  document.getElementById('tlB').style.left = px(fb);
}

// 轨道点击 / 拖动: 按点击位置就近抓取 A/B 圆点, 选区内部拖动则整体平移
(function initTlSlider(){
  const track = document.getElementById('tlTrack');
  let mode = null, grabOff = 0, moved = false;
  const idxAt = clientX => {
    const r = track.getBoundingClientRect();
    const w = (r.width - 2 * TL_PAD) || 1;
    const p = (clientX - r.left - TL_PAD) / w;
    return Math.round(Math.max(0, Math.min(1, p)) * (RAW.axis.length - 1));
  };
  const knobX = (i, r) => r.left + TL_PAD + (i / (RAW.axis.length - 1 || 1)) * (r.width - 2 * TL_PAD);
  track.addEventListener('pointerdown', e => {
    if(!RAW) return;
    const r = track.getBoundingClientRect();
    const i = idxAt(e.clientX);
    const dA = Math.abs(e.clientX - knobX(T0, r)), dB = Math.abs(e.clientX - knobX(T1, r));
    // 1) 靠在某个圆点 10px 内 → 拖那个圆点
    if(Math.min(dA, dB) <= 10){
      mode = dA <= dB ? 'A' : 'B';
      grabOff = i - (mode === 'A' ? T0 : T1);
    } else if(i > T0 && i < T1){
      mode = 'M'; grabOff = i - T0;              // 2) 选区内部 → 整体平移
    } else if(dA <= dB){
      mode = 'A'; grabOff = 0;                   // 3) 选区外部点击 → 就近端点跳到点击处
      scheduleRange(Math.min(i, T1), T1);
    } else {
      mode = 'B'; grabOff = 0;
      scheduleRange(T0, Math.max(i, T0));
    }
    moved = false;
    document.getElementById('tl').classList.add('picking');
    document.getElementById(mode === 'B' ? 'tlB' : 'tlA').classList.add('act');
    track.setPointerCapture(e.pointerId);
    e.preventDefault();
  });
  track.addEventListener('pointermove', e => {
    if(!mode || !RAW) return;
    moved = true;
    const span = RAW.axis.length - 1;
    let a = T0, b = T1;
    if(mode === 'M'){
      a = Math.max(0, Math.min(span - (T1 - T0), idxAt(e.clientX) - grabOff));
      b = a + (T1 - T0);
    } else if(mode === 'A'){
      a = Math.min(idxAt(e.clientX) - grabOff, T1);
    } else {
      b = Math.max(idxAt(e.clientX) - grabOff, T0);
    }
    scheduleRange(Math.max(0, a), Math.min(span, b));
  });
  const end = () => {
    if(!mode) return;
    mode = null;
    document.getElementById('tl').classList.remove('picking');
    document.getElementById('tlA').classList.remove('act');
    document.getElementById('tlB').classList.remove('act');
  };
  track.addEventListener('pointerup', end);
  track.addEventListener('pointercancel', end);
})();
for(const [id, yrs] of TL_PRESETS){
  document.getElementById(id).onclick = () => {
    if(!RAW) return;
    const [a, b] = presetRange(yrs);
    scheduleRange(a, b);
  };
}

loadProd(initProd);
</script>
</body></html>"""

html = html.replace('__OPTS__', OPTS).replace('__PRODS__', PRODS_JSON)
out = os.path.join(BASE, '3d.html')
open(out, 'w').write(html)
print('3d.html size:', len(html) // 1024, 'KB,', len(PROD_DATA), 'prods')
big = max(PROD_DATA, key=lambda p: sum(len(r['p']) for r in PROD_DATA[p]['rows']))
nb = sum(len(r['p']) for r in PROD_DATA[big]['rows'])
print(f'largest prod: {big} rows={nb}')