#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""鸡蛋 JD 成本与利润页 (eggcost.html)

数据来自 data.js (JD 鸡蛋 / C 玉米 / M 豆粕 99 连续收盘) + 钢联 GL_DATA 鸡蛋序列
(_gl_egg.json), 纯手写 SVG, 零依赖。
成本口径 (见本文件末尾与页面内「方法论」弹窗):
    配合料价  P_F = 0.6*C + 0.2*M + 0.2*P_O                 (元/吨)
    饲料/只   x_f = E * FCR * P_F / 2000                     (元/只)
    鸡苗/只   x_c = 鸡苗单价                                  (元/只)
    其他/只   x_o = (x_f + x_c) * (1/SH - 1)                 (人工/折旧/防疫/蛋鸡折旧)
    完全成本  K   = (x_f + x_c) / SH                         (元/只)
    单位成本  k   = K / E                                    (元/斤)
    盈利/只       = (蛋价元/斤 − k) * E                      (元/只)
E = 单产 (斤/只·产蛋期, 标定 41.3 斤 ≈ 20.65 kg), FCR = 料蛋比, SH = 饲料占成本比。
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "eggcost.html")

JS = r'''
(function(){
"use strict";
const P = window.EGC;
const D = P.d, C = P.c, M = P.m, JD = P.jd, N = D.length;
/* JD = 鸡蛋 99 连续 (元/斤, 已经 /1000) ; C/M = 玉米/豆粕 99 连续 (元/吨) */
const G = window.GLE || null;

/* 钢联(GL_DATA)实测序列: 按日期取 <= day 的最近一条; 早于序列起点返回 null */
function glAt(ser, day){
  if (!ser || !ser.d || !ser.d.length) return null;
  if (day < ser.d[0]) return null;
  let lo = 0, hi = ser.d.length - 1;
  while (lo < hi){ const mid = (lo + hi + 1) >> 1; if (ser.d[mid] <= day) lo = mid; else hi = mid - 1; }
  return ser.v[lo];
}
function glOr(ser, day, dflt){
  const x = glAt(ser, day);
  return (x === null || x === undefined || isNaN(x)) ? dflt : x;
}

/* par.E   = 单产 斤/只·产蛋期 (41.3 斤 ≈ 20.65 kg, 由 钢联(成本+盈利)/现货 反解标定)
   par.FCR = 料蛋比 (kg 料 / kg 蛋)
   par.SH  = 饲料占完全成本比 (0.85 → 其他 15%)
   par.PO  = 玉米/豆粕之外的其他原料 (元/吨)
   par.CH  = 鸡苗单价 (元/只), 钢联口径下由 ID01201785 驱动并锁定 */
const par = { E: 41.3, FCR: 2.2, SH: 0.85, PO: 2400, CH: 3.5, glMode: 0, rng: "all" };
const EL = function(id){ return document.getElementById(id); };
const CSS = { k: "#ffb347", spot: "#5aa0ff", jd: "#c792ea", up: "#e05c5c", dn: "#4caf7d",
              grid: "#1e2431", ax: "#7b8598", feed: "#ffb347", chick: "#e05c5c",
              other: "#6c8ebf", ratio: "#4fd1c5", ratio2: "#ffb347", gl: "#7b8598" };

/* ---------- 成本计算 ---------- */
function compute(){
  const out = [];
  for (let i = 0; i < N; i++){
    const day = D[i];
    /* 口径: 默认 = 期货 99 连续 + 参数; glMode = 钢联现货 玉米/豆粕/鸡苗 */
    const cU = par.glMode ? glOr(G && G.corn, day, C[i]) : C[i];
    const mU = par.glMode ? glOr(G && G.meal, day, M[i]) : M[i];
    const chU = par.glMode ? glOr(G && G.chick, day, par.CH) : par.CH;
    const PF = 0.6 * cU + 0.2 * mU + 0.2 * par.PO;          // 元/吨 配合料
    const xf = par.E * par.FCR * PF / 2000;                 // 元/只 饲料 (E 斤 → E/2 kg 蛋, × FCR kg 料/kg 蛋)
    const K0 = (xf + chU) / par.SH;                         // 元/只 完全成本
    const xo = K0 - xf - chU;                               // 元/只 其他 (人工/折旧/防疫/蛋鸡)
    const kj = K0 / par.E;                                  // 元/斤 单位成本
    const spot = glAt(G && G.spot, day);                    // 元/斤 钢联主产区均价
    const jd = JD[i];                                       // 元/斤 鸡蛋 99 连续
    const sp = (spot === null) ? jd : spot;
    out.push({ feed: PF, xf: xf, xc: chU, xo: xo, K: K0, kj: kj, px: jd, spot: sp, jd: jd,
               cU: cU, mU: mU, chU: chU,
               prof: (sp - kj) * par.E,         // 现货口径 元/只
               profJ: (jd - kj) * par.E,        // 期货口径 元/只
               ratio: sp / (cU / 2000),         // 蛋粮比 (现货 元/斤 ÷ 玉米 元/斤)
               kratio: kj / (cU / 2000),        // 保本蛋粮比
               efr: sp * 2000 / PF,             // 蛋料比 (现货 元/吨 ÷ 料 元/吨)
               kefr: kj * 2000 / PF,            // 保本蛋料比
               glK: glAt(G && G.cost, day), glP: glAt(G && G.prof, day),
               stock: glAt(G && G.stock, day) });
  }
  return out;
}

/* ---------- 画布参数 ---------- */
const ML = 66, MR = 56, MT = 14, MB = 28;
function xAt(i, n, w){ return ML + i * (w - ML - MR) / Math.max(1, n - 1); }
function yAt(v, lo, hi, h){ return MT + (hi - v) / (hi - lo) * (h - MT - MB); }

function nice(v){ // 取整刻度步长
  const p = Math.pow(10, Math.floor(Math.log(v) / Math.LN10)), f = v / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
}
function yGrid(g, lo, hi, w, h){
  const span = hi - lo, step = Math.max(nice(span / 5), 0.1);
  const a = Math.ceil(lo / step) * step;
  for (let v = a; v <= hi + step * 1e-9; v += step){
    const y = yAt(v, lo, hi, h);
    if (y < MT - 1 || y > h - MB + 1) continue;
    g.push('<line x1="' + ML + '" y1="' + y.toFixed(1) + '" x2="' + (w - MR) +
           '" y2="' + y.toFixed(1) + '" stroke="' + CSS.grid + '" stroke-width="1"/>');
    g.push('<text x="' + (ML - 9) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" fill="' +
           CSS.ax + '" font-size="11">' + v.toFixed(2) + '</text>');
  }
}
function xTicks(g, i0, i1, w, h, n){
  let prev = -1;
  for (let i = i0; i <= i1; i++){
    const y = Math.floor(D[i] / 10000);
    if (y !== prev && (i === i0 || D[i] % 10000 <= 130)){
      prev = y;
      const x = xAt(i - i0, n, w);
      g.push('<line x1="' + x.toFixed(1) + '" y1="' + (h - MB) + '" x2="' + x.toFixed(1) +
             '" y2="' + (h - MB + 4) + '" stroke="' + CSS.ax + '"/>');
      g.push('<text x="' + x.toFixed(1) + '" y="' + (h - MB + 17) + '" text-anchor="middle" fill="' +
             CSS.ax + '" font-size="11">' + y + '</text>');
    }
  }
}
function poly(pts){
  let s = "";
  for (let i = 0; i < pts.length; i++) s += (i ? "L" : "M") + pts[i][0].toFixed(1) + " " + pts[i][1].toFixed(1);
  return s;
}
/* 两线之间的盈亏色带: 以 a 线 (价格/比值) 相对 b 线 (成本线) 的符号分段 */
function bands(g, R, i0, i1, n, w, h, lo, hi, fa, fb){
  let s = i0;
  for (let i = i0 + 1; i <= i1 + 1; i++){
    const cur = i <= i1 ? (fa(R[i]) - fb(R[i]) > 0) : null;
    const prv = fa(R[i - 1]) - fb(R[i - 1]) > 0;
    if (cur !== prv){
      const up = prv, top = [], bot = [];
      for (let j = s; j < i; j++){
        top.push([xAt(j - i0, n, w), yAt(fa(R[j]), lo, hi, h)]);
        bot.push([xAt(j - i0, n, w), yAt(fb(R[j]), lo, hi, h)]);
      }
      g.push('<path d="' + poly(top.concat(bot.reverse())) + 'Z" fill="' + (up ? CSS.up : CSS.dn) +
             '" fill-opacity="0.18"/>');
      s = i;
    }
  }
}
function line(g, R, i0, i1, n, w, h, lo, hi, f, col, sw, dash){
  const pts = [];
  for (let i = i0; i <= i1; i++) pts.push([xAt(i - i0, n, w), yAt(f(R[i]), lo, hi, h)]);
  g.push('<path d="' + poly(pts) + '" fill="none" stroke="' + col + '" stroke-width="' + sw + '"' + (dash || "") + '/>');
}

/* ---------- 主图: 单位成本 k(元/斤) vs 现货 / JD 期货 ---------- */
function drawMain(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 400, g = [];
  let lo = 1e9, hi = 0;
  for (let i = i0; i <= i1; i++){
    lo = Math.min(lo, R[i].kj, R[i].jd, R[i].spot);
    hi = Math.max(hi, R[i].kj, R[i].jd, R[i].spot);
    if (par.glMode && R[i].glK !== null) { lo = Math.min(lo, R[i].glK / par.E); hi = Math.max(hi, R[i].glK / par.E); }
  }
  const pad = (hi - lo) * 0.08; lo -= pad; hi += pad;
  yGrid(g, lo, hi, w, h);
  xTicks(g, i0, i1, w, h, n);
  bands(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.spot; }, function(r){ return r.kj; });
  line(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.kj; }, CSS.k, "1.8");
  line(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.spot; }, CSS.spot, "1.7");
  line(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.jd; }, CSS.jd, "1.5", ' stroke-dasharray="6 4"');
  if (par.glMode){
    const pts = [];
    for (let i = i0; i <= i1; i++){
      if (R[i].glK === null) continue;
      pts.push([xAt(i - i0, n, w), yAt(R[i].glK / par.E, lo, hi, h)]);
    }
    if (pts.length) g.push('<path d="' + poly(pts) + '" fill="none" stroke="' + CSS.gl +
                           '" stroke-width="1.4" stroke-dasharray="2 3"/>');
  }
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 只均盈利 (元/只): 现货口径 + 期货口径 ---------- */
function drawProfit(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 250, g = [];
  let lo = 0, hi = 0;
  for (let i = i0; i <= i1; i++){
    lo = Math.min(lo, R[i].prof, R[i].profJ); hi = Math.max(hi, R[i].prof, R[i].profJ);
    if (par.glMode && R[i].glP !== null){ lo = Math.min(lo, R[i].glP); hi = Math.max(hi, R[i].glP); }
  }
  const pad = (hi - lo) * 0.1; lo -= pad; hi += pad;
  yGrid(g, lo, hi, w, h);
  xTicks(g, i0, i1, w, h, n);
  const y0 = yAt(0, lo, hi, h);
  g.push('<line x1="' + ML + '" y1="' + y0.toFixed(1) + '" x2="' + (w - MR) +
         '" y2="' + y0.toFixed(1) + '" stroke="#3a4155" stroke-width="1"/>');
  /* 现货口径填充 (红=盈利 / 绿=亏损) */
  let s = i0;
  for (let i = i0 + 1; i <= i1 + 1; i++){
    const cur = i <= i1 ? R[i].prof > 0 : null, prv = R[i - 1].prof > 0;
    if (cur !== prv){
      const up = prv, pts = [[xAt(s - i0, n, w), y0]];
      for (let j = s; j < i; j++) pts.push([xAt(j - i0, n, w), yAt(R[j].prof, lo, hi, h)]);
      pts.push([xAt(i - 1 - i0, n, w), y0]);
      g.push('<path d="' + poly(pts) + 'Z" fill="' + (up ? CSS.up : CSS.dn) + '" fill-opacity="0.65"/>');
      s = i;
    }
  }
  line(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.profJ; }, CSS.jd, "1.5", ' stroke-dasharray="6 4"');
  if (par.glMode){
    const pts = [];
    for (let i = i0; i <= i1; i++){
      if (R[i].glP === null) continue;
      pts.push([xAt(i - i0, n, w), yAt(R[i].glP, lo, hi, h)]);
    }
    if (pts.length) g.push('<path d="' + poly(pts) + '" fill="none" stroke="' + CSS.gl +
                           '" stroke-width="1.4" stroke-dasharray="2 3"/>');
  }
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 成本构成 (堆叠, 元/只) ---------- */
function drawStack(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 250, g = [];
  let hi = 0;
  for (let i = i0; i <= i1; i++) hi = Math.max(hi, R[i].xf + R[i].xc + R[i].xo);
  hi *= 1.12;
  yGrid(g, 0, hi, w, h);
  xTicks(g, i0, i1, w, h, n);
  const keys = ["xf", "xc", "xo"], cols = [CSS.feed, CSS.chick, CSS.other];
  let base = new Array(n).fill(0);
  for (let ki = 0; ki < 3; ki++){
    const top = [], bot = [];
    for (let i = i0; i <= i1; i++){
      const b = base[i - i0], t = b + R[i][keys[ki]];
      bot.push([xAt(i - i0, n, w), yAt(b, 0, hi, h)]);
      top.push([xAt(i - i0, n, w), yAt(t, 0, hi, h)]);
      base[i - i0] = t;
    }
    g.push('<path d="' + poly(top.concat(bot.reverse())) + 'Z" fill="' + cols[ki] +
           '" fill-opacity="0.8"/>');
  }
  return '<svg data-lo="0" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 蛋粮比 (现货 ÷ 玉米) 与 保本蛋粮比 ---------- */
function drawRatio(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 260, g = [];
  let lo = 1e9, hi = 0;
  for (let i = i0; i <= i1; i++){
    lo = Math.min(lo, R[i].ratio, R[i].kratio); hi = Math.max(hi, R[i].ratio, R[i].kratio);
  }
  const pad = (hi - lo) * 0.12; lo -= pad; hi += pad;
  yGrid(g, lo, hi, w, h);
  xTicks(g, i0, i1, w, h, n);
  bands(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.ratio; }, function(r){ return r.kratio; });
  line(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.kratio; }, CSS.ratio2, "1.6", ' stroke-dasharray="5 4"');
  line(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.ratio; }, CSS.ratio, "1.7");
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 蛋鸡存栏 (钢联月频, 亿只) ---------- */
function drawStock(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 220, g = [];
  let lo = 1e9, hi = 0, cnt = 0;
  for (let i = i0; i <= i1; i++){
    if (R[i].stock === null) continue;
    lo = Math.min(lo, R[i].stock); hi = Math.max(hi, R[i].stock); cnt++;
  }
  if (!cnt) return '<div class="dim">所选区间内无存栏数据</div>';
  const pad = Math.max(0.4, (hi - lo) * 0.15); lo -= pad; hi += pad;
  yGrid(g, lo, hi, w, h);
  xTicks(g, i0, i1, w, h, n);
  const pts = [];
  for (let i = i0; i <= i1; i++){
    if (R[i].stock === null) continue;
    pts.push([xAt(i - i0, n, w), yAt(R[i].stock, lo, hi, h)]);
  }
  g.push('<path d="' + poly(pts) + 'L' + pts[pts.length - 1][0].toFixed(1) + ' ' + yAt(lo, lo, hi, h).toFixed(1) +
         'L' + pts[0][0].toFixed(1) + ' ' + yAt(lo, lo, hi, h).toFixed(1) + 'Z" fill="' + CSS.spot +
         '" fill-opacity="0.12"/>');
  g.push('<path d="' + poly(pts) + '" fill="none" stroke="' + CSS.spot + '" stroke-width="1.7"/>');
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 年度表 ---------- */
function yearTable(R){
  const agg = {};
  for (let i = 0; i < N; i++){
    const y = Math.floor(D[i] / 10000);
    if (!agg[y]) agg[y] = { k: 0, s: 0, j: 0, ps: 0, pj: 0, n: 0 };
    const a = agg[y];
    a.k += R[i].K; a.s += R[i].spot; a.j += R[i].jd; a.ps += R[i].prof; a.pj += R[i].profJ; a.n++;
  }
  const rows = [];
  Object.keys(agg).sort().forEach(function(y){
    const a = agg[y], k = a.k / a.n, s = a.s / a.n, j = a.j / a.n, ps = a.ps / a.n, pj = a.pj / a.n;
    rows.push("<tr><td>" + y + "</td><td>" + Math.round(k) + "</td><td>" + (k / par.E).toFixed(2) +
              "</td><td>" + s.toFixed(2) + "</td><td>" + j.toFixed(2) +
              '</td><td class="' + (ps >= 0 ? "pos" : "neg") + '">' + (ps >= 0 ? "+" : "") + Math.round(ps) +
              '</td><td class="' + (pj >= 0 ? "pos" : "neg") + '">' + (pj >= 0 ? "+" : "") + Math.round(pj) +
              "</td><td>" + a.n + "</td></tr>");
  });
  return rows.join("");
}

/* ---------- 鼠标悬停: 跟随的垂直线 + 数值提示 ---------- */
function hov(el, i0, i1, w, h, rows, dots){
  const svg = el.querySelector("svg");
  if (!svg) return;
  const n = i1 - i0 + 1, NS = "http://www.w3.org/2000/svg";
  const lo = parseFloat(svg.getAttribute("data-lo")), hi = parseFloat(svg.getAttribute("data-hi"));
  const ln = document.createElementNS(NS, "line");
  ln.setAttribute("stroke", "#93a3bd"); ln.setAttribute("stroke-width", "1");
  ln.setAttribute("stroke-dasharray", "4 3");
  ln.setAttribute("y1", MT); ln.setAttribute("y2", h - MB);
  ln.setAttribute("x1", ML); ln.setAttribute("x2", ML);
  ln.style.display = "none";
  svg.appendChild(ln);
  const tip = document.createElement("div");
  tip.className = "hovtip";
  el.appendChild(tip);
  let dd = [];
  function hide(){
    ln.style.display = "none"; tip.style.display = "none";
    dd.forEach(function(c){ svg.removeChild(c); }); dd = [];
  }
  svg.addEventListener("mousemove", function(ev){
    const rect = svg.getBoundingClientRect();
    if (!rect.width) return;
    const x = (ev.clientX - rect.left) * (w / rect.width);
    let j = Math.round((x - ML) * (n - 1) / Math.max(1, w - ML - MR));
    if (j < 0) j = 0;
    if (j > n - 1) j = n - 1;
    const k = i0 + j, xp = xAt(j, n, w);
    ln.setAttribute("x1", xp); ln.setAttribute("x2", xp); ln.style.display = "";
    dd.forEach(function(c){ svg.removeChild(c); }); dd = [];
    if (dots){
      dots(k).forEach(function(t){
        if (t[0] === null) return;
        const c = document.createElementNS(NS, "circle");
        c.setAttribute("cx", xp); c.setAttribute("cy", yAt(t[0], lo, hi, h));
        c.setAttribute("r", "3.4"); c.setAttribute("fill", t[1]);
        c.setAttribute("stroke", "#0d1017"); c.setAttribute("stroke-width", "1.2");
        svg.appendChild(c); dd.push(c);
      });
    }
    let html = "";
    rows(k).forEach(function(rw){
      html += '<div class="hr"><span>' + rw[0] + '</span><b>' + rw[1] + '</b></div>';
    });
    tip.innerHTML = html; tip.style.display = "block";
    const sx = xp * rect.width / w, tw = tip.offsetWidth || 150;
    tip.style.left = (sx + 14 + tw > rect.width ? Math.max(0, sx - tw - 14) : sx + 14) + "px";
    tip.style.top = "10px";
  });
  svg.addEventListener("mouseleave", hide);
}

/* ---------- 全量渲染 ---------- */
let last = null;
function render(){
  const R = last || (last = compute());
  let i0 = 0;
  if (par.rng === "3") i0 = Math.max(0, N - 730);
  else if (par.rng === "1") i0 = Math.max(0, N - 245);
  const i1 = N - 1, w = 1040;
  EL("c1").innerHTML = drawMain(R, i0, i1, w);
  EL("c2").innerHTML = drawProfit(R, i0, i1, w);
  EL("c3").innerHTML = drawStack(R, i0, i1, w);
  EL("c4").innerHTML = drawRatio(R, i0, i1, w);
  EL("c5").innerHTML = drawStock(R, i0, i1, w);
  hov(EL("c1"), i0, i1, w, 400, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["单位成本 k", r.kj.toFixed(3) + " 元/斤"],
            ["鸡蛋现货(主产区)", r.spot.toFixed(2) + " 元/斤"],
            ["鸡蛋 JD 期货", r.jd.toFixed(2) + " 元/斤"],
            ["现货 − 成本", (r.spot - r.kj >= 0 ? "+" : "") + (r.spot - r.kj).toFixed(2) + " 元/斤"],
            ["只均盈利(现货)", (r.prof >= 0 ? "+" : "") + Math.round(r.prof) + " 元/只"]];
  }, function(k){ return [[R[k].spot, CSS.spot], [R[k].kj, CSS.k], [R[k].jd, CSS.jd]]; });
  hov(EL("c2"), i0, i1, w, 250, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["只均盈利(现货)", (r.prof >= 0 ? "+" : "") + Math.round(r.prof) + " 元/只"],
            ["只均盈利(JD)", (r.profJ >= 0 ? "+" : "") + Math.round(r.profJ) + " 元/只"],
            ["完全成本 K", Math.round(r.K) + " 元/只"]];
  }, function(k){ return [[R[k].prof, R[k].prof >= 0 ? CSS.up : CSS.dn], [R[k].profJ, CSS.jd]]; });
  hov(EL("c3"), i0, i1, w, 250, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["饲料 x_f", Math.round(r.xf) + " 元/只"],
            ["鸡苗 x_c", r.xc.toFixed(2) + " 元/只"],
            ["其他 x_o", Math.round(r.xo) + " 元/只"],
            ["合计", Math.round(r.xf + r.xc + r.xo) + " 元/只"]];
  });
  hov(EL("c4"), i0, i1, w, 260, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["蛋粮比 (现货/玉米)", r.ratio.toFixed(2)],
            ["保本蛋粮比", r.kratio.toFixed(2)],
            ["鸡蛋现货", r.spot.toFixed(2) + " 元/斤"],
            ["玉米 C", Math.round(r.cU) + " 元/吨"]];
  }, function(k){ return [[R[k].ratio, CSS.ratio], [R[k].kratio, CSS.ratio2]]; });
  hov(EL("c5"), i0, i1, w, 220, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["蛋鸡存栏", (r.stock === null ? "—" : r.stock.toFixed(2) + " 亿只")],
            ["只均盈利(现货)", (r.prof >= 0 ? "+" : "") + Math.round(r.prof) + " 元/只"]];
  }, function(k){ return [[R[k].stock, CSS.spot]]; });

  const i = N - 1, r = R[i];
  EL("kpi").innerHTML =
    kpi("完全成本 K", Math.round(r.K) + '<i>元/只</i>', "") +
    kpi("单位成本 k", r.kj.toFixed(2) + '<i>元/斤</i>', "") +
    kpi("鸡蛋现货 (主产区)", r.spot.toFixed(2) + '<i>元/斤</i>', "") +
    kpi("只均盈利 (现货口径)", (r.prof >= 0 ? "+" : "") + Math.round(r.prof) + '<i>元/只</i>', r.prof >= 0 ? "pos" : "neg") +
    kpi("鸡蛋 JD 期货", r.jd.toFixed(2) + '<i>元/斤</i>', "") +
    kpi("只均盈利 (JD 口径)", (r.profJ >= 0 ? "+" : "") + Math.round(r.profJ) + '<i>元/只</i>', r.profJ >= 0 ? "pos" : "neg") +
    kpi("蛋粮比 / 保本", r.ratio.toFixed(2) + " / " + r.kratio.toFixed(2), "") +
    kpi("蛋鸡存栏 (钢联)", (r.stock === null ? "—" : r.stock.toFixed(2) + '<i>亿只</i>'), "");
  EL("ytab").innerHTML = yearTable(R);
  /* 滑杆显示值: 钢联口径下鸡苗为序列实测值(已锁定), 否则为参数值 */
  EL("sEv").textContent = par.E.toFixed(1);
  EL("sFCRv").textContent = par.FCR.toFixed(2);
  EL("sSHv").textContent = (par.SH * 100).toFixed(0);
  EL("sPOv").textContent = par.PO;
  EL("sCHv").textContent = r.chU.toFixed(2);
  EL("sE").value = par.E; EL("sFCR").value = par.FCR;
  EL("sSH").value = Math.round(par.SH * 100); EL("sPO").value = par.PO;
  EL("sCH").value = Math.min(8, Math.max(1.5, par.CH));
  EL("note").textContent = (par.glMode
      ? "钢联 GL_DATA 实测口径: 鸡蛋主产区 ID01201783 (日) / 玉米 ID01208430 (日) / 豆粕 ID00402686 (日) / 蛋鸡鸡苗 ID01201785 (周, 已锁定) · 校验: 综合成本 ID01362880 / 综合盈利 ID01362874 / 存栏 ID01201784"
      : "期货口径: 鸡蛋 JD99 / 玉米 C99 / 豆粕 M99 连续收盘 + 参数 (单产 " + par.E.toFixed(1) + " 斤/只, 料蛋比 " + par.FCR.toFixed(2) + ", 饲料占比 " + (par.SH * 100).toFixed(0) + "%, P_O " + par.PO + " 元/吨, 鸡苗 " + par.CH.toFixed(2) + " 元/只)") +
    "\n当前: 玉米 " + Math.round(r.cU) + ", 豆粕 " + Math.round(r.mU) + ", 配合料 " + Math.round(r.feed) +
    " 元/吨, 鸡苗 " + r.chU.toFixed(2) + " 元/只, 饲料 " + Math.round(r.xf) + " / 其他 " + Math.round(r.xo) +
    " 元/只 → 完全成本 " + Math.round(r.K) + " 元/只 (" + r.kj.toFixed(2) + " 元/斤) · 蛋粮比 " +
    r.ratio.toFixed(2) + " (保本 " + r.kratio.toFixed(2) + ") · 蛋料比 " + r.efr.toFixed(2) +
    " (保本 " + r.kefr.toFixed(2) + ") · 最新交易日 " + D[i];
}
function kpi(t, v, cls){
  return '<div class="kpi ' + (cls || "") + '"><div class="kv">' + v + '</div><div class="kt">' + t + '</div></div>';
}

/* ---------- 交互 ---------- */
function bind(id, key, dec, mul){
  const e = EL(id);
  if (!e) return;
  e.addEventListener("input", function(){
    if (par.glMode && key === "CH") { last = null; render(); return; }
    par[key] = parseFloat(e.value) * (mul || 1);
    EL(id + "v").textContent = dec === 0 ? Math.round(par[key]) : par[key].toFixed(dec);
    last = null; render();
  });
}
bind("sE", "E", 1);
bind("sFCR", "FCR", 2);
bind("sSH", "SH", 0, 0.01);
bind("sPO", "PO", 0);
bind("sCH", "CH", 2);
/* 钢联口径下: 鸡苗价由 ID01201785 驱动 → 锁定滑杆 (同生猪页) */
function syncLock(){
  const on = !!par.glMode;
  const e = EL("sCH");
  if (e) e.disabled = on;
  const l = EL("lbCH");
  if (l) l.classList.toggle("locked", on);
  EL("lkCH").textContent = on ? "(钢联实测)" : "";
}
EL("glMode").addEventListener("change", function(e){
  par.glMode = e.target.checked ? 1 : 0;
  syncLock();
  last = null; render();
});
Array.prototype.forEach.call(document.querySelectorAll("[data-rng]"), function(b){
  b.addEventListener("click", function(){
    Array.prototype.forEach.call(document.querySelectorAll("[data-rng]"), function(x){ x.classList.remove("on"); });
    b.classList.add("on"); par.rng = b.dataset.rng; render();
  });
});

/* ---------- 方法论弹窗 ---------- */
const METH_HTML = [
'<div class="msec"><h3>一、成本模型框架（两口径共用）</h3>',
'<div class="mono">配合料价  P_F = 0.6·C + 0.2·M + 0.2·P_O&nbsp;&nbsp;(元/吨)</div>',
'<div class="mono">饲料/只   x_f = E · FCR · P_F / 2000&nbsp;&nbsp;(元/只)</div>',
'<div class="mono">鸡苗/只   x_c = 鸡苗单价&nbsp;&nbsp;(元/只，行业 3~4 元/羽)</div>',
'<div class="mono">其他/只   x_o = (x_f + x_c) · (1/SH − 1)&nbsp;&nbsp;（人工/折旧/防疫/蛋鸡折旧）</div>',
'<div class="mono">完全成本  K   = (x_f + x_c) / SH&nbsp;&nbsp;(元/只)</div>',
'<div class="mono">单位成本  k   = K / E&nbsp;&nbsp;(元/斤)</div>',
'<div class="mono">只均盈利      = (蛋价 − k) · E = 蛋价·E − K&nbsp;&nbsp;(元/只)</div>',
'<div class="dim">E = 单产 41.3 斤/只·产蛋期（≈20.65 kg，约 300 枚×60g 上下的产蛋周期），由钢联'
+ '「综合成本 ID01362880 + 综合盈利 ID01362874 ÷ 主产区蛋价 ID01201783」反解标定（n=3528，均值 41.29、std 0.84）。',
'FCR（料蛋比）与 SH（饲料占成本比）为人工参数；SH 默认 0.85 即「其他」占 15%。</div></div>',

'<div class="msec"><h3>二、不用钢联数据（默认 · 期货口径）</h3>',
'<table class="mt"><tr><th>变量</th><th>取值来源</th><th>当前值</th><th>备注</th></tr>',
'<tr><td>玉米 C</td><td><b>期货 99 连续收盘</b>（DCE 玉米主连）</td><td>2159 元/吨</td><td>data.js 序列 C</td></tr>',
'<tr><td>豆粕 M</td><td><b>期货 99 连续收盘</b>（DCE 豆粕主连）</td><td>2931 元/吨</td><td>data.js 序列 M</td></tr>',
'<tr><td>鸡蛋价</td><td><b>现货主产区均价</b>（钢联，仅作价格基准） 与 <b>JD99 连续</b> 分列</td><td>3.86 / 2.87 元/斤</td><td>盈利分「现货口径」「JD 口径」两条线</td></tr>',
'<tr><td>其他原料 P_O</td><td><b>人工参数</b>（滑杆，默认 2400 元/吨）</td><td>2400 元/吨</td><td>碎米、麸皮、石粉、预混料等</td></tr>',
'<tr><td>料蛋比 FCR</td><td><b>人工参数</b>（滑杆，默认 2.20）</td><td>2.20</td><td>行业 2.1~2.3；由 钢联成本 回归得有效值 ≈2.20</td></tr>',
'<tr><td>单产 E</td><td><b>人工参数</b>（滑杆，默认 41.3 斤/只）</td><td>41.3 斤</td><td>≈20.65 kg/只·期</td></tr>',
'<tr><td>饲料占比 SH</td><td><b>人工参数</b>（滑杆，默认 85%）</td><td>85%</td><td>其余 15% 为鸡苗之外的人工/折旧/防疫</td></tr>',
'<tr><td>鸡苗价</td><td><b>人工参数</b>（滑杆，默认 3.50 元/只）</td><td>3.50 元/只</td><td>钢联口径下改为实测序列</td></tr>',
'</table>',
'<div class="dim">标定结果（与钢联 2365 个共同交易日对照）：corr(K, 钢联综合成本) = <b>0.977</b>，'
+ 'K 均值 133.9 vs 135.8 元/只；corr(只均盈利, 钢联综合盈利) = <b>0.988</b>（现货口径）。</div></div>',

'<div class="msec"><h3>三、用钢联数据（GL_DATA 实测口径 · 勾选开关后）</h3>',
'<table class="mt"><tr><th>变量</th><th>钢联指标</th><th>INDEX_CODE</th><th>频率</th><th>最新值</th></tr>',
'<tr><td>鸡蛋现货</td><td>鸡蛋 主产区 均价（价格基准）</td><td>ID01201783</td><td>日度</td><td>3.86 元/斤</td></tr>',
'<tr><td>鸡蛋现货(销区)</td><td>鸡蛋 主销区 均价（备用/未入图）</td><td>ID01201782</td><td>日度</td><td>3.87 元/斤</td></tr>',
'<tr><td>玉米 C</td><td>我的钢铁网 玉米 全国均价</td><td>ID01208430</td><td>日度</td><td>2198 元/吨</td></tr>',
'<tr><td>豆粕 M</td><td>豆粕 43%蛋白 汇总均价</td><td>ID00402686</td><td>日度</td><td>3201 元/吨</td></tr>',
'<tr><td>鸡苗 x_c</td><td>蛋鸡鸡苗 商品代 均价（<b>锁定滑杆</b>）</td><td>ID01201785</td><td>周度</td><td>3.74 元/羽</td></tr>',
'<tr><td>综合成本（校验）</td><td>蛋鸡 综合养殖成本（图上灰虚线）</td><td>ID01362880</td><td>日度</td><td>131.72 元/只</td></tr>',
'<tr><td>综合盈利（校验）</td><td>蛋鸡 综合养殖盈利（图上灰虚线）</td><td>ID01362874</td><td>日度</td><td>24.44 元/只</td></tr>',
'<tr><td>蛋鸡存栏</td><td>蛋鸡 存栏数（第 5 图）</td><td>ID01201784</td><td>月度</td><td>12.47 亿只</td></tr>',
'<tr><td>蛋鸡料（校验）</td><td>蛋鸡料 配合料 均价（仅备注，不入公式）</td><td>ID01538403</td><td>周度</td><td>3.22 元/kg</td></tr>',
'<tr><td>其他原料 P_O</td><td><b>仍用人工参数</b>（滑杆 2400）</td><td>—</td><td>—</td><td>2400 元/吨</td></tr>',
'</table>',
'<div class="dim">取值规则：按日期二分查找 ≤ 当前交易日的最近一条记录；序列未起始的日期回退到默认常数。',
'效果：corr(K, 钢联综合成本) 0.977 → <b>0.999</b>，K 均值 135.7 vs 135.8；corr(只均盈利, 钢联综合盈利) 0.988 → 0.989。</div></div>',

'<div class="msec"><h3>四、蛋粮比 / 蛋料比 与盈亏平衡</h3>',
'<table class="mt"><tr><th>比率</th><th>定义</th><th>均值</th><th>保本阈值</th><th>说明</th></tr>',
'<tr><td>蛋粮比（现货）</td><td>蛋价(元/斤) ÷ 玉米(元/吨)/2000</td><td>3.57</td><td><b>2.96</b>（本模型成本蛋粮比）</td><td>与钢联综合盈利 corr 0.949；回归零点 2.66~2.71</td></tr>',
'<tr><td>蛋料比（现货）</td><td>蛋价(元/斤)×2 ÷ 蛋鸡料(元/kg)</td><td>2.43</td><td><b>2.01</b>（钢联料价口径）</td><td>与钢联综合盈利 corr 0.967</td></tr>',
'<tr><td>蛋料比（本模型）</td><td>蛋价×2000 ÷ 配合料 P_F(元/吨)</td><td>3.21</td><td><b>2.67</b></td><td>P_F 由玉米/豆粕合成 (≈2362)，低于实际蛋鸡料 3220 元/吨</td></tr>',
'</table>',
'<div class="dim">注：钢联「蛋鸡料」现货 3.22 元/kg 折算到只均饲料成本需 FCR≈1.6，与实际料蛋比 2.2 不符，'
+ '故本页只用玉米/豆粕合成配合料 + 可调料蛋比，蛋鸡料序列仅作备注。</div></div>',

'<div class="msec"><h3>五、两口径差异与已知噪声</h3>',
'<table class="mt"><tr><th>维度</th><th>期货口径（不用钢联）</th><th>钢联实测口径（用钢联）</th></tr>',
'<tr><td>玉米/豆粕</td><td>期货 99 连续收盘</td><td>现货均价（我的钢铁网）</td></tr>',
'<tr><td>鸡苗</td><td>常数 3.50 元/只</td><td>周度实测 3.74 元/羽</td></tr>',
'<tr><td>数据依赖</td><td>data.js（99 连续）+ 人工常数</td><td>data.js + 钢联 Oracle GL_DATA</td></tr>',
'<tr><td>corr(K, 钢联成本)</td><td>0.977</td><td><b>0.999</b></td></tr>',
'<tr><td>corr(盈利, 钢联盈利)</td><td>0.988（现货口径）</td><td>0.989（现货口径）</td></tr>',
'</table>',
'<div class="dim">⚠ 鸡蛋期货对现货的解释力明显弱于生猪：corr(鸡蛋现货 3.86, JD 期货 2.87) = <b>0.554</b>，'
+ 'JD 长期贴水现货（基差均值 −0.04、std 0.66 元/斤）；用 JD 算只均盈利与钢联综合盈利的 corr 仅 <b>0.39</b>。',
'因此本页把「现货口径盈利」与「JD 口径盈利」分两条线呈现 — 现货线才是养殖户真实盈亏，JD 线更接近盘面/交割视角。</div></div>'
].join("");

function openMeth(){
  EL("methBody").innerHTML = METH_HTML;
  EL("methMask").classList.add("on");
  document.body.style.overflow = "hidden";
}
function closeMeth(){
  EL("methMask").classList.remove("on");
  document.body.style.overflow = "";
}
EL("btnMeth").addEventListener("click", openMeth);
EL("btnMeth2").addEventListener("click", openMeth);
EL("methClose").addEventListener("click", closeMeth);
EL("methMask").addEventListener("click", function(e){
  if (e.target === EL("methMask")) closeMeth();
});
document.addEventListener("keydown", function(e){
  if (e.key === "Escape") closeMeth();
});

syncLock();
render();
})();
'''

PAGE = r'''<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>鸡蛋 JD · 成本与养殖利润</title>
<style>
body{margin:0;background:#0d1017;color:#c8ced9;font:14px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
a{color:#5aa0ff;text-decoration:none}
.wrap{max-width:1180px;margin:0 auto;padding:22px 18px 60px}
h1{font-size:22px;margin:0 0 6px;color:#e8edf5}
.top{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap}
.top a{font-size:13px}
.sub{color:#7b8598;font-size:13px;margin-bottom:18px}
.card{background:#141821;border:1px solid #232833;border-radius:10px;padding:14px 16px;margin-bottom:16px}
.ct{font-size:14px;color:#e8edf5;margin-bottom:2px;font-weight:600}
.cd{font-size:12px;color:#7b8598;margin-bottom:8px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-bottom:16px}
.kpi{background:#141821;border:1px solid #232833;border-radius:10px;padding:12px 14px}
.kv{font-size:19px;color:#e8edf5;font-variant-numeric:tabular-nums}
.kv i{font-size:11px;color:#7b8598;font-style:normal;margin-left:5px}
.kt{font-size:12px;color:#7b8598;margin-top:2px}
.kpi.pos .kv{color:#e05c5c}.kpi.neg .kv{color:#4caf7d}
.ctl{display:flex;gap:18px;flex-wrap:wrap;align-items:flex-end}
.sl{display:flex;flex-direction:column;gap:4px;font-size:12px;color:#9aa4b8}
.sl input[type=range]{width:150px}
.sl b{color:#ffb347;font-weight:600}
.sl.locked{opacity:.42}
.sl.locked input{pointer-events:none;cursor:not-allowed}
.sl.locked b{color:#7b8598}
.lkhint{font-size:11px;color:#5aa0ff;margin-left:4px}
.rng{display:inline-flex;gap:6px;margin-left:auto}
.rng.flat{margin-left:0}
.rng button{background:#1b2130;border:1px solid #2a3142;color:#9aa4b8;border-radius:6px;padding:4px 11px;cursor:pointer;font-size:12px}
.rng button.on{background:#232f47;border-color:#3c5480;color:#cfe0ff}
table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:6px 9px;text-align:right;border-bottom:1px solid #1e2431}
th{color:#7b8598;font-weight:500;text-align:right}
td:first-child,th:first-child{text-align:left}
.pos{color:#e05c5c}.neg{color:#4caf7d}
.note{color:#7b8598;font-size:12px;margin-top:8px;white-space:pre-line}
.mbtn{background:#1b2230;border:1px solid #2c3648;color:#c8ced9;border-radius:8px;padding:6px 14px;font-size:13px;cursor:pointer}
.mbtn:hover{border-color:#5aa0ff;color:#e8edf5}
.mask{position:fixed;inset:0;background:rgba(5,8,13,.78);display:none;align-items:flex-start;justify-content:center;z-index:50;overflow-y:auto;padding:40px 16px}
.mask.on{display:flex}
.dlg{background:#141821;border:1px solid #2c3648;border-radius:12px;max-width:920px;width:100%;padding:20px 24px 26px;position:relative}
.dlg h2{font-size:18px;margin:0 0 4px;color:#e8edf5}
.dlg .x{position:absolute;top:12px;right:16px;background:none;border:none;color:#7b8598;font-size:22px;cursor:pointer;line-height:1}
.dlg .x:hover{color:#e8edf5}
.msec{margin-top:16px}
.msec h3{font-size:14px;color:#5aa0ff;margin:0 0 8px;font-weight:600}
.mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13px;color:#c8ced9;padding:3px 0}
.dim{color:#7b8598;font-size:12px;margin-top:8px;line-height:1.7}
.mt{width:100%;border-collapse:collapse;font-size:12.5px}
.mt th{text-align:left;color:#7b8598;font-weight:500;padding:6px 8px;border-bottom:1px solid #232833}
.mt td{padding:6px 8px;border-bottom:1px solid #1b2029;color:#c8ced9;vertical-align:top}
.mt td b{color:#e8edf5}
code{background:#1b2130;padding:1px 5px;border-radius:4px;color:#b9c4d6;font-size:12px}
.legend{display:flex;gap:14px;font-size:12px;color:#9aa4b8;margin-bottom:4px;flex-wrap:wrap}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:middle}
#c1,#c2,#c3,#c4,#c5{position:relative}
#c1 svg,#c2 svg,#c3 svg,#c4 svg,#c5 svg{cursor:crosshair}
.hovtip{position:absolute;pointer-events:none;display:none;background:#0b0f16;border:1px solid #2f3b52;border-radius:6px;padding:6px 10px;font-size:11.5px;color:#c8ced9;white-space:nowrap;line-height:1.8;z-index:5;box-shadow:0 4px 14px rgba(0,0,0,.45)}
.hovtip .hr{display:flex;gap:14px;justify-content:space-between}
.hovtip .hr span{color:#8a94a8}
.hovtip .hr b{color:#e8edf5;font-weight:600;font-variant-numeric:tabular-nums}
</style>
</head><body>
<div class="wrap">
<div class="top"><h1>鸡蛋 JD · 成本与养殖利润</h1>
<a href="/futurebasic/">← 返回品种图鉴</a>
<a href="/futurebasic/lhcost.html">生猪成本页 →</a>
<button class="mbtn" id="btnMeth">方法论 · 用了哪些数据</button></div>
<div class="sub">成本口径: 饲料占 85% (玉米 60% + 豆粕 20% + 其他原料 20%), 料蛋比 2.2, 单产 41.3 斤/只·期
 → <code>K = (x_f + 鸡苗) / 0.85</code>, 单位成本 <code>k = K / E</code></div>
<div class="kpis" id="kpi"></div>
<div class="card"><div class="ct">参数</div>
<div class="cd">拖动滑杆实时重算全部图表; 默认值即标定后的口径 (与钢联综合成本 corr 0.977)</div>
<div class="ctl">
<label class="sl" id="lbE">单产 E <b id="sEv">41.3</b> 斤/只
<input id="sE" type="range" min="36" max="46" step="0.1" value="41.3"></label>
<label class="sl" id="lbFCR">料蛋比 FCR <b id="sFCRv">2.20</b>
<input id="sFCR" type="range" min="1.8" max="2.6" step="0.02" value="2.2"></label>
<label class="sl" id="lbSH">饲料占成本 <b id="sSHv">85</b> %
<input id="sSH" type="range" min="70" max="95" step="1" value="85"></label>
<label class="sl" id="lbPO">其他原料 P_O <b id="sPOv">2400</b> 元/吨
<input id="sPO" type="range" min="1800" max="3200" step="50" value="2400"></label>
<label class="sl" id="lbCH">鸡苗价 <b id="sCHv">3.50</b> 元/只<span class="lkhint" id="lkCH"></span>
<input id="sCH" type="range" min="1.5" max="8" step="0.05" value="3.5"></label>
<label class="sl"><span><input id="glMode" type="checkbox"> 钢联 GL_DATA 实测口径 (玉米/豆粕/鸡苗现货, 叠加钢联综合成本校验)</span></label>
<span class="rng"><button data-rng="all" class="on">全部</button>
<button data-rng="3">近 3 年</button><button data-rng="1">近 1 年</button></span>
</div><div class="note" id="note"></div>
<div style="margin-top:10px"><button class="mbtn" id="btnMeth2">方法论 · 用了哪些数据</button></div></div>
<div class="card" id="cwrap"><div class="ct">单位成本 k vs 鸡蛋现货 / JD 期货</div>
<div class="cd">元/斤 · 红带 = 盈利区间 (现货 &gt; 成本), 绿带 = 亏损区间 · 鼠标移入显示逐日数值</div>
<div class="legend"><span><i style="background:#ffb347"></i>单位成本 k = K/E</span>
<span><i style="background:#5aa0ff"></i>鸡蛋现货 (主产区均价)</span>
<span><i style="background:#c792ea"></i>鸡蛋 JD99 期货连续</span>
<span><i style="background:#7b8598"></i>钢联综合成本 (仅钢联口径下显示)</span></div>
<div id="c1"></div></div>
<div class="card"><div class="ct">只均盈利</div>
<div class="cd">元/只 = (蛋价 − k) × 单产 E · 实心带 = 现货口径, 紫虚线 = JD 期货口径</div>
<div class="legend"><span><i style="background:#e05c5c"></i>盈利 (现货口径)</span>
<span><i style="background:#4caf7d"></i>亏损 (现货口径)</span>
<span><i style="background:#c792ea"></i>JD 期货口径盈利</span></div>
<div id="c2"></div></div>
<div class="card"><div class="ct">成本构成</div>
<div class="cd">元/只 · 堆叠</div>
<div class="legend"><span><i style="background:#ffb347"></i>饲料 x_f</span>
<span><i style="background:#e05c5c"></i>鸡苗 x_c</span>
<span><i style="background:#6c8ebf"></i>其他 (人工/折旧/防疫)</span></div>
<div id="c3"></div></div>
<div class="card"><div class="ct">蛋粮比 (现货 ÷ 玉米)</div>
<div class="cd">青线 = 现货蛋粮比, 橙虚线 = 本模型保本蛋粮比 k ÷ (C/2000); 红带盈利 / 绿带亏损</div>
<div id="c4"></div></div>
<div class="card"><div class="ct">蛋鸡存栏 (钢联月频)</div>
<div class="cd">亿只 · 供给端: 存栏高位对应后期蛋价与盈利承压</div>
<div id="c5"></div></div>
<div class="card"><div class="ct">分年度均值</div>
<table><thead><tr><th>年</th><th>成本 K (元/只)</th><th>单位成本 (元/斤)</th><th>现货 (元/斤)</th>
<th>JD (元/斤)</th><th>盈利/现货</th><th>盈利/JD</th><th>样本</th></tr></thead><tbody id="ytab"></tbody></table></div>
<div class="note">数据: futures.h5 99 连续收盘 (JD/C/M, 3196 个共同交易日, 2013-11-08 → 2026-12-28) + 钢联 GL_DATA 鸡蛋序列 ·
外部校验: 钢联 蛋鸡综合养殖成本 ID01362880 / 综合养殖盈利 ID01362874</div>
</div>
<div class="mask" id="methMask"><div class="dlg">
<button class="x" id="methClose">×</button>
<h2>方法论 · 两套口径分别用了哪些数据</h2>
<div class="dim">成本模型、数据来源与参数标定 — 点右上角 × / Esc / 空白处关闭</div>
<div id="methBody"></div></div></div>
<script>window.EGC = __DATA__;</script>
<script>window.GLE = __GL__;</script>
<script>__JS__</script>
</body></html>
'''


def _load_series():
    p = os.path.join(HERE, "data.js")
    txt = open(p, encoding="utf-8").read()
    d = json.loads(txt.split("=", 1)[1].rstrip().rstrip(";"))
    B = d["bars"]
    ser = {s: dict(zip(B[s]["d"], B[s]["c"])) for s in ("JD", "C", "M")}
    days = sorted(set(ser["JD"]) & set(ser["C"]) & set(ser["M"]))
    return {"d": days,
            "jd": [round(ser["JD"][x] / 1000.0, 4) for x in days],
            "c": [round(ser["C"][x], 2) for x in days],
            "m": [round(ser["M"][x], 2) for x in days]}


def _load_gl_series():
    """钢联 GL_DATA 鸡蛋序列 (由 /tmp/ego_*.csv 落盘为 _gl_egg.json)。"""
    p = os.path.join(HERE, "_gl_egg.json")
    if not os.path.exists(p):
        return {}
    raw = json.load(open(p, encoding="utf-8"))
    out = {}
    for k, v in raw.items():
        out[k] = {"d": [int(x) for x in v["d"]],
                  "v": [round(float(x), 4) for x in v["v"]]}
    return out


def build_page():
    dat = _load_series()
    gl = _load_gl_series()
    html = (PAGE.replace("__DATA__", json.dumps(dat, separators=(",", ":")))
              .replace("__GL__", json.dumps(gl, separators=(",", ":")))
              .replace("__JS__", JS))
    return html


if __name__ == "__main__":
    h = build_page()
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(h)
    print("eggcost.html size: %d KB" % (len(h.encode("utf-8")) // 1024))
