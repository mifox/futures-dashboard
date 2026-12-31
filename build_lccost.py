#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""碳酸锂 LC 成本与利润页 (lccost.html)

数据来自 data.js (LC 99 连续收盘) + futures.h5 (LC88 主力连续) + 钢联 GL_DATA
碳酸锂序列 (_gl_lc.json), 纯手写 SVG, 零依赖。

核心口径 (见页面内「方法论」弹窗):
    现货价   = 电池级 Li2CO3≥99.5% 晚盘 ID01720085 (可切早盘 ID01551919)
    三口径完全成本 (钢联 DM.MB_YS_DATA_0004, 日度, 元/吨):
        外采锂精矿  ID01835360  (利润 ID01835359)
        外采锂云母  ID01835358  (利润 ID01835361)
        碳化法      ID02215009  (利润 ID02215004)
    恒等式    利润 = 现货价 − 完全成本  (三口径逐日精确成立, med 偏差 = 0)
    上游      锂辉石精矿 6%Li2O 澳大利亚联邦产区 远期现货 ID02194397 (美元/吨, 日度)
    情景      est = 澳矿(USD/t) × 汇率 × 单耗系数 + 加工费
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "lccost.html")

JS = r'''
(function(){
"use strict";
const P = window.LCC;
const D = P.d, LC = P.lc, LC8 = P.lc88, N = D.length;
/* LC = LC99 连续 (834 根, 20230721 起); LC8 = LC88 主力连续 (未复权原始价) */
const G = window.GL || null;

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

/* par.FX    汇率 (人民币/美元), 默认 7.1
   par.MULT  单耗系数 = 完全成本 ÷ (澳矿价 × 汇率), 默认 8.5 (近一年拟合值)
   par.BASE  加工/其他成本 (元/吨), 默认 15000
   par.spotMode 0 = 电池级晚盘 (主口径), 1 = 电池级早盘
   par.estMode  1 = 叠加澳矿情景测算成本曲线 */
const par = { FX: 7.1, MULT: 8.5, BASE: 15000, spotMode: 0, estMode: 1, rng: "all" };
const EL = function(id){ return document.getElementById(id); };
const CSS = { cost: "#ffb347", mi: "#c792ea", cb: "#4fd1c5", spot: "#5aa0ff",
              ind: "#8fc4ff", lc: "#c792ea", lc8: "#ffb347", up: "#e05c5c", dn: "#4caf7d",
              grid: "#1e2431", ax: "#7b8598", spod: "#5aa0ff", util: "#4fd1c5",
              out: "#6c8ebf", stock: "#5aa0ff", sell: "#ffb347", est: "#7b8598" };

/* ---------- 逐日计算 ---------- */
function compute(){
  const out = [];
  for (let i = 0; i < N; i++){
    const day = D[i];
    const spot = glAt(G && G.spot_l, day);
    const spotE = glAt(G && G.spot_e, day);
    const ind = glAt(G && G.ind_e, day);
    const csp = glAt(G && G.cost_sp, day);
    const psp = glAt(G && G.prof_sp, day);
    const cmi = glAt(G && G.cost_mi, day);
    const pmi = glAt(G && G.prof_mi, day);
    const ccb = glAt(G && G.cost_cb, day);
    const pcb = glAt(G && G.prof_cb, day);
    const spod = glAt(G && G.spod, day);
    const px = par.spotMode ? (spotE === null ? spot : spotE) : spot;
    const est = (spod === null) ? null : spod * par.FX * par.MULT + par.BASE;
    out.push({
      px: px, spot: spot, spotE: spotE, ind: ind,
      csp: csp, psp: psp, cmi: cmi, pmi: pmi, ccb: ccb, pcb: pcb,
      dprof: (px === null || csp === null) ? null : px - csp,
      msp: (psp === null || !csp) ? null : psp / csp * 100,
      mmi: (pmi === null || !cmi) ? null : pmi / cmi * 100,
      mcb: (pcb === null || !ccb) ? null : pcb / ccb * 100,
      spod: spod, est: est,
      util: glAt(G && G.util, day),
      sell: glAt(G && G.sell, day),
      outv: glAt(G && G.out, day),
      stock: glAt(G && G.stock, day),
      lc: LC[i], lc8: LC8 ? LC8[i] : LC[i]
    });
  }
  return out;
}

/* ---------- 画布参数 ---------- */
const ML = 70, MR = 56, MT = 14, MB = 28;
function xAt(i, n, w){ return ML + i * (w - ML - MR) / Math.max(1, n - 1); }
function yAt(v, lo, hi, h){ return MT + (hi - v) / (hi - lo) * (h - MT - MB); }
function nice(v){
  const p = Math.pow(10, Math.floor(Math.log(v) / Math.LN10)), f = v / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
}
function yGrid(g, lo, hi, w, h, dec){
  const span = hi - lo, step = Math.max(nice(span / 5), Math.pow(10, -dec));
  const a = Math.ceil(lo / step) * step;
  for (let v = a; v <= hi + step * 1e-9; v += step){
    const y = yAt(v, lo, hi, h);
    if (y < MT - 1 || y > h - MB + 1) continue;
    g.push('<line x1="' + ML + '" y1="' + y.toFixed(1) + '" x2="' + (w - MR) +
           '" y2="' + y.toFixed(1) + '" stroke="' + CSS.grid + '" stroke-width="1"/>');
    g.push('<text x="' + (ML - 9) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" fill="' +
           CSS.ax + '" font-size="11">' + v.toFixed(dec === undefined ? 2 : dec) + '</text>');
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
/* 两线之间的盈亏色带: 以 fa 相对 fb 的符号分段 (null 视为断点) */
function bands(g, R, i0, i1, n, w, h, lo, hi, fa, fb){
  let start = -1, up = null;
  for (let i = i0; i <= i1 + 1; i++){
    let cur = null;
    if (i <= i1){
      const a = fa(R[i]), b = fb(R[i]);
      if (a !== null && a !== undefined && b !== null && b !== undefined) cur = (a - b > 0);
    }
    if (cur !== up){
      if (start >= 0 && start < i){
        const top = [], bot = [];
        for (let j = start; j < i; j++){
          top.push([xAt(j - i0, n, w), yAt(fa(R[j]), lo, hi, h)]);
          bot.push([xAt(j - i0, n, w), yAt(fb(R[j]), lo, hi, h)]);
        }
        g.push('<path d="' + poly(top.concat(bot.reverse())) + 'Z" fill="' + (up ? CSS.up : CSS.dn) +
               '" fill-opacity="0.16"/>');
      }
      start = (cur === null) ? -1 : i;
      up = cur;
    }
  }
}
/* 折线 (跳过 null, 断点重开) */
function segs(g, R, i0, i1, n, w, h, lo, hi, f, col, sw, dash){
  let pts = [];
  for (let i = i0; i <= i1 + 1; i++){
    const v = i <= i1 ? f(R[i]) : null;
    if (v === null || v === undefined || isNaN(v)){
      if (pts.length > 1) g.push('<path d="' + poly(pts) + '" fill="none" stroke="' + col +
        '" stroke-width="' + sw + '"' + (dash || "") + '/>');
      pts = [];
      continue;
    }
    pts.push([xAt(i - i0, n, w), yAt(v, lo, hi, h)]);
  }
}
/* 面积 (跳过 null) */
function area(g, R, i0, i1, n, w, h, lo, hi, f, col, op){
  let pts = [];
  for (let i = i0; i <= i1 + 1; i++){
    const v = i <= i1 ? f(R[i]) : null;
    if (v === null || v === undefined || isNaN(v)){
      if (pts.length > 1){
        const y0 = yAt(lo, lo, hi, h);
        g.push('<path d="' + poly(pts) + 'L' + pts[pts.length - 1][0].toFixed(1) + ' ' + y0.toFixed(1) +
               'L' + pts[0][0].toFixed(1) + ' ' + y0.toFixed(1) + 'Z" fill="' + col +
               '" fill-opacity="' + op + '"/>');
        g.push('<path d="' + poly(pts) + '" fill="none" stroke="' + col + '" stroke-width="1.7"/>');
      }
      pts = [];
      continue;
    }
    pts.push([xAt(i - i0, n, w), yAt(v, lo, hi, h)]);
  }
}

/* ---------- 图1: 三口径完全成本 vs 现货价 ---------- */
function drawMain(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 420, g = [];
  let lo = 1e12, hi = 0;
  for (let i = i0; i <= i1; i++){
    const r = R[i];
    const vs = [r.px, r.ind, r.csp, r.cmi, r.ccb, par.estMode ? r.est : null];
    for (let k = 0; k < vs.length; k++) if (vs[k] !== null && vs[k] !== undefined){ lo = Math.min(lo, vs[k]); hi = Math.max(hi, vs[k]); }
  }
  const pad = (hi - lo) * 0.08; lo -= pad; hi += pad;
  yGrid(g, lo, hi, w, h, 0);
  xTicks(g, i0, i1, w, h, n);
  bands(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.px; }, function(r){ return r.csp; });
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return par.estMode ? r.est : null; }, CSS.est, "1.4", ' stroke-dasharray="2 3"');
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.csp; }, CSS.cost, "1.9");
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.cmi; }, CSS.mi, "1.6");
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.ccb; }, CSS.cb, "1.6");
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.px; }, CSS.spot, "1.8");
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.ind; }, CSS.ind, "1.4", ' stroke-dasharray="6 4"');
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 图2: 三口径吨均生产利润 ---------- */
function drawProfit(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 280, g = [];
  let lo = 0, hi = 0;
  for (let i = i0; i <= i1; i++){
    const r = R[i];
    const vs = [r.psp, r.pmi, r.pcb];
    for (let k = 0; k < vs.length; k++) if (vs[k] !== null && vs[k] !== undefined){ lo = Math.min(lo, vs[k]); hi = Math.max(hi, vs[k]); }
  }
  const pad = Math.max(500, (hi - lo) * 0.1); lo -= pad; hi += pad;
  yGrid(g, lo, hi, w, h, 0);
  xTicks(g, i0, i1, w, h, n);
  const y0 = yAt(0, lo, hi, h);
  g.push('<line x1="' + ML + '" y1="' + y0.toFixed(1) + '" x2="' + (w - MR) +
         '" y2="' + y0.toFixed(1) + '" stroke="#3a4155" stroke-width="1"/>');
  /* 外采锂精矿利润: 红=盈利 / 绿=亏损 填充 */
  let s = -1, up = null;
  for (let i = i0; i <= i1 + 1; i++){
    const v = i <= i1 ? R[i].psp : null;
    const cur = (v === null || v === undefined) ? null : (v > 0);
    if (cur !== up){
      if (s >= 0 && s < i){
        const pts = [[xAt(s - i0, n, w), y0]];
        for (let j = s; j < i; j++) pts.push([xAt(j - i0, n, w), yAt(R[j].psp, lo, hi, h)]);
        pts.push([xAt(i - 1 - i0, n, w), y0]);
        g.push('<path d="' + poly(pts) + 'Z" fill="' + (up ? CSS.up : CSS.dn) + '" fill-opacity="0.6"/>');
      }
      s = (cur === null) ? -1 : i;
      up = cur;
    }
  }
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.pmi; }, CSS.mi, "1.6", ' stroke-dasharray="6 4"');
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.pcb; }, CSS.cb, "1.6", ' stroke-dasharray="3 3"');
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.psp; }, CSS.cost, "1.7");
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 图3: 利润率 (%) ---------- */
function drawMargin(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 260, g = [];
  let lo = 0, hi = 0;
  for (let i = i0; i <= i1; i++){
    const r = R[i];
    const vs = [r.msp, r.mmi, r.mcb];
    for (let k = 0; k < vs.length; k++) if (vs[k] !== null && vs[k] !== undefined){ lo = Math.min(lo, vs[k]); hi = Math.max(hi, vs[k]); }
  }
  const pad = Math.max(2, (hi - lo) * 0.12); lo -= pad; hi += pad;
  yGrid(g, lo, hi, w, h, 0);
  xTicks(g, i0, i1, w, h, n);
  const y0 = yAt(0, lo, hi, h);
  g.push('<line x1="' + ML + '" y1="' + y0.toFixed(1) + '" x2="' + (w - MR) +
         '" y2="' + y0.toFixed(1) + '" stroke="#3a4155" stroke-width="1"/>');
  bands(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.msp; }, function(){ return 0; });
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.mmi; }, CSS.mi, "1.5", ' stroke-dasharray="6 4"');
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.mcb; }, CSS.cb, "1.5", ' stroke-dasharray="3 3"');
  segs(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.msp; }, CSS.cost, "1.8");
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 图4: 上游 锂辉石精矿 6%Li2O 澳矿远期现货 (美元/吨) ---------- */
function drawSpod(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 260, g = [];
  let lo = 1e9, hi = 0;
  for (let i = i0; i <= i1; i++){
    if (R[i].spod === null) continue;
    lo = Math.min(lo, R[i].spod); hi = Math.max(hi, R[i].spod);
  }
  const pad = Math.max(50, (hi - lo) * 0.12); lo -= pad; hi += pad;
  yGrid(g, lo, hi, w, h, 0);
  xTicks(g, i0, i1, w, h, n);
  area(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.spod; }, CSS.spod, "0.14");
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 图5: 供给与库存 (吨) ---------- */
function drawInv(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 280, g = [];
  let hi = 0, cnt = 0;
  for (let i = i0; i <= i1; i++){
    const vs = [R[i].outv, R[i].stock, R[i].sell];
    for (let k = 0; k < vs.length; k++) if (vs[k] !== null && vs[k] !== undefined){ hi = Math.max(hi, vs[k]); cnt++; }
  }
  if (!cnt) return '<div class="dim">所选区间内无供需数据</div>';
  hi *= 1.1;
  yGrid(g, 0, hi, w, h, 0);
  xTicks(g, i0, i1, w, h, n);
  area(g, R, i0, i1, n, w, h, 0, hi, function(r){ return r.outv; }, CSS.out, "0.16");
  segs(g, R, i0, i1, n, w, h, 0, hi, function(r){ return r.stock; }, CSS.stock, "1.6", ' stroke-dasharray="6 4"');
  segs(g, R, i0, i1, n, w, h, 0, hi, function(r){ return r.sell; }, CSS.sell, "1.6");
  return '<svg data-lo="0" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 图6: 产能利用率 (%) ---------- */
function drawUtil(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 240, g = [];
  let lo = 1e9, hi = 0, cnt = 0;
  for (let i = i0; i <= i1; i++){
    if (R[i].util === null) continue;
    lo = Math.min(lo, R[i].util); hi = Math.max(hi, R[i].util); cnt++;
  }
  if (!cnt) return '<div class="dim">所选区间内无产能利用率数据</div>';
  const pad = Math.max(3, (hi - lo) * 0.15); lo -= pad; hi += pad;
  yGrid(g, lo, hi, w, h, 0);
  xTicks(g, i0, i1, w, h, n);
  area(g, R, i0, i1, n, w, h, lo, hi, function(r){ return r.util; }, CSS.util, "0.15");
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 分年度均值 ---------- */
function yearTable(R){
  const agg = {};
  for (let i = 0; i < N; i++){
    const y = Math.floor(D[i] / 10000);
    if (!agg[y]) agg[y] = { s: 0, c: 0, p: 0, n: 0, cs: 0, cm: 0, pm: 0, nm: 0 };
    const a = agg[y], r = R[i];
    if (r.px !== null){ a.s += r.px; a.c += r.csp; a.p += r.psp; a.n++; }
    if (r.cmi !== null){ a.cs += r.cmi; a.cm += r.pmi; a.pm += r.pmi; a.nm++; }
  }
  const rows = [];
  Object.keys(agg).sort().forEach(function(y){
    const a = agg[y];
    if (!a.n) return;
    rows.push("<tr><td>" + y + "</td><td>" + Math.round(a.s / a.n) + "</td><td>" +
              Math.round(a.c / a.n) + '</td><td class="' + (a.p >= 0 ? "pos" : "neg") + '">' +
              (a.p >= 0 ? "+" : "") + Math.round(a.p / a.n) + "</td><td>" +
              Math.round((a.p / a.n) / (a.c / a.n) * 100).toFixed(2) + "%</td><td>" +
              (a.nm ? Math.round(a.cs / a.nm) : "—") + "</td><td>" +
              (a.nm ? Math.round(a.pm / a.nm) : "—") + "</td><td>" + a.n + "</td></tr>");
  });
  return rows.join("");
}

/* ---------- 鼠标悬停 ---------- */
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
  }
  svg.addEventListener("mouseenter", function(){ tip.style.display = "block"; });
  svg.addEventListener("mouseleave", hide);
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
        if (t[0] === null || t[0] === undefined) return;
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
    const sx = xp * rect.width / w, tw = tip.offsetWidth || 160;
    tip.style.left = (sx + 14 + tw > rect.width ? Math.max(0, sx - tw - 14) : sx + 14) + "px";
    tip.style.top = "10px";
  });
}

function kpi(t, v, cls){
  return '<div class="kpi ' + (cls || "") + '"><div class="kv">' + v + '</div><div class="kt">' + t + '</div></div>';
}
function num(v, d){ return (v === null || v === undefined || isNaN(v)) ? "—" : (d === undefined ? Math.round(v).toLocaleString("en-US") : v.toFixed(d)); }
function numu(v, u){ return (v === null || v === undefined || isNaN(v)) ? "—" : (Math.round(v).toLocaleString("en-US") + " " + u); }

/* ---------- 全量渲染 ---------- */
let last = null;
function render(){
  const R = last || (last = compute());
  let i0 = 0;
  if (par.rng === "2") i0 = Math.max(0, N - 487);
  else if (par.rng === "1") i0 = Math.max(0, N - 245);
  const i1 = N - 1, w = 1040;
  EL("c1").innerHTML = drawMain(R, i0, i1, w);
  EL("c2").innerHTML = drawProfit(R, i0, i1, w);
  EL("c3").innerHTML = drawMargin(R, i0, i1, w);
  EL("c4").innerHTML = drawSpod(R, i0, i1, w);
  EL("c5").innerHTML = drawInv(R, i0, i1, w);
  EL("c6").innerHTML = drawUtil(R, i0, i1, w);

  hov(EL("c1"), i0, i1, w, 420, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["电池级晚盘 现货", num(r.spot) + " 元/吨"],
            ["电池级早盘 / 工业级早盘", num(r.spotE) + " / " + num(r.ind)],
            ["外采锂精矿 成本", numu(r.csp, "元/吨")],
            ["外采锂云母 成本", numu(r.cmi, "元/吨")],
            ["碳化法 成本", numu(r.ccb, "元/吨")],
            ["澳矿情景测算成本", numu(r.est, "元/吨")],
            ["LC99 期货", (r.lc === null || r.lc === undefined) ? "—" : r.lc.toFixed(1)]];
  }, function(k){ return [[R[k].px, CSS.spot], [R[k].csp, CSS.cost], [R[k].cmi, CSS.mi],
                           [R[k].ccb, CSS.cb], [R[k].ind, CSS.ind]]; });
  hov(EL("c2"), i0, i1, w, 280, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["外采锂精矿 利润", (r.psp === null ? "—" : (r.psp >= 0 ? "+" : "") + Math.round(r.psp) + " 元/吨")],
            ["外采锂云母 利润", (r.pmi === null ? "—" : (r.pmi >= 0 ? "+" : "") + Math.round(r.pmi) + " 元/吨")],
            ["碳化法 利润", (r.pcb === null ? "—" : (r.pcb >= 0 ? "+" : "") + Math.round(r.pcb) + " 元/吨")],
            ["恒等式校验 现货−成本", (r.dprof === null ? "—" : Math.round(r.dprof) + " 元/吨")]];
  }, function(k){ return [[R[k].psp, R[k].psp >= 0 ? CSS.up : CSS.dn], [R[k].pmi, CSS.mi], [R[k].pcb, CSS.cb]]; });
  hov(EL("c3"), i0, i1, w, 260, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["锂精矿 利润率", (r.msp === null ? "—" : r.msp.toFixed(2) + " %")],
            ["锂云母 利润率", (r.mmi === null ? "—" : r.mmi.toFixed(2) + " %")],
            ["碳化法 利润率", (r.mcb === null ? "—" : r.mcb.toFixed(2) + " %")]];
  }, function(k){ return [[R[k].msp, CSS.cost], [R[k].mmi, CSS.mi], [R[k].mcb, CSS.cb]]; });
  hov(EL("c4"), i0, i1, w, 260, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["锂辉石 6%Li2O 澳矿价", (r.spod === null ? "—" : r.spod.toFixed(1) + " 美元/吨")],
            ["隐含单耗系数 成本÷(矿价×7.1)", ((r.spod && r.csp) ? (r.csp / (r.spod * 7.1)).toFixed(2) : "—")],
            ["外采锂精矿 成本", numu(r.csp, "元/吨")]];
  }, function(k){ return [[R[k].spod, CSS.spod]]; });
  hov(EL("c5"), i0, i1, w, 280, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["月度产量", numu(r.outv, "吨")],
            ["月度库存", numu(r.stock, "吨")],
            ["可售库存 (周)", numu(r.sell, "吨")]];
  }, function(k){ return [[R[k].outv, CSS.out], [R[k].stock, CSS.stock], [R[k].sell, CSS.sell]]; });
  hov(EL("c6"), i0, i1, w, 240, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["产能利用率", (r.util === null ? "—" : r.util.toFixed(1) + " %")],
            ["外采锂精矿 成本", numu(r.csp, "元/吨")]];
  }, function(k){ return [[R[k].util, CSS.util]]; });

  const i = N - 1, r = R[i];
  let kk = i;
  while (kk > 0 && (R[kk].lc === null || R[kk].lc === undefined)) kk--;
  const rl = R[kk];
  EL("kpi").innerHTML =
    kpi("电池级 现货 (晚盘)", num(r.spot) + '<i>元/吨</i>', "") +
    kpi("外采锂精矿 成本", num(r.csp) + '<i>元/吨</i>', "") +
    kpi("外采锂精矿 利润", (r.psp >= 0 ? "+" : "") + Math.round(r.psp) + '<i>元/吨</i>', r.psp >= 0 ? "pos" : "neg") +
    kpi("利润率 (锂精矿)", r.msp.toFixed(2) + '<i>%</i>', r.msp >= 0 ? "pos" : "neg") +
    kpi("外采锂云母 成本 / 利润", num(r.cmi) + " / " + (r.pmi >= 0 ? "+" : "") + Math.round(r.pmi), r.pmi >= 0 ? "pos" : "neg") +
    kpi("碳化法 成本 / 利润", num(r.ccb) + " / " + (r.pcb >= 0 ? "+" : "") + Math.round(r.pcb), r.pcb >= 0 ? "pos" : "neg") +
    kpi("LC99 期货 / 基差 (" + D[kk] + ")", Math.round(rl.lc).toLocaleString("en-US") +
        " / +" + Math.round(rl.spot - rl.lc).toLocaleString("en-US"), "") +
    kpi("产能利用率 / 可售库存", (r.util === null ? "—" : r.util.toFixed(1) + "%") + " / " +
        num(r.sell) + '<i>吨</i>', "");
  EL("ytab").innerHTML = yearTable(R);
  EL("sFXv").textContent = par.FX.toFixed(2);
  EL("sMULTv").textContent = par.MULT.toFixed(1);
  EL("sBASEv").textContent = par.BASE;
  EL("sFX").value = par.FX; EL("sMULT").value = par.MULT; EL("sBASE").value = par.BASE;
  EL("note").textContent =
    "现货: " + (par.spotMode ? "电池级早盘 ID01551919" : "电池级晚盘 ID01720085") +
    " · 成本: 外采锂精矿 ID01835360 / 外采锂云母 ID01835358 / 碳化法 ID02215009 (钢联 DM.MB_YS_DATA_0004, 日度, 元/吨)" +
    "\n当前: 现货 " + num(r.spot) + " · 锂精矿成本 " + num(r.csp) + " (利润 " + (r.psp >= 0 ? "+" : "") + Math.round(r.psp) +
    ", 利润率 " + r.msp.toFixed(2) + "%) · 云母成本 " + num(r.cmi) + " · 碳化法成本 " + num(r.ccb) +
    " · 澳矿 6%Li₂O " + num(r.spod) + " 美元/吨 → 情景测算成本 " + num(r.est) + " 元/吨 (单耗 " + par.MULT.toFixed(1) +
    " × 汇率 " + par.FX.toFixed(2) + " + 加工费 " + par.BASE + ") · 最新交易日 " + D[i];
}

/* ---------- 交互 ---------- */
function bind(id, key, dec){
  const e = EL(id);
  if (!e) return;
  e.addEventListener("input", function(){
    par[key] = parseFloat(e.value);
    EL(id + "v").textContent = dec === 0 ? Math.round(par[key]) : par[key].toFixed(dec);
    last = null; render();
  });
}
bind("sFX", "FX", 2);
bind("sMULT", "MULT", 1);
bind("sBASE", "BASE", 0);
EL("estMode").addEventListener("change", function(e){
  par.estMode = e.target.checked ? 1 : 0; last = null; render();
});
Array.prototype.forEach.call(document.querySelectorAll("[data-sm]"), function(b){
  b.addEventListener("click", function(){
    Array.prototype.forEach.call(document.querySelectorAll("[data-sm]"), function(x){ x.classList.remove("on"); });
    b.classList.add("on"); par.spotMode = parseInt(b.dataset.sm, 10); last = null; render();
  });
});
Array.prototype.forEach.call(document.querySelectorAll("[data-rng]"), function(b){
  b.addEventListener("click", function(){
    Array.prototype.forEach.call(document.querySelectorAll("[data-rng]"), function(x){ x.classList.remove("on"); });
    b.classList.add("on"); par.rng = b.dataset.rng; render();
  });
});

/* ---------- 方法论弹窗 ---------- */
const METH_HTML = [
'<div class="msec"><h3>一、模型框架与恒等式（三口径共用）</h3>',
'<div class="mono">完全成本 C<sub>k</sub>&nbsp;&nbsp;= 钢联 碳酸锂 生产成本（三种原料口径分别给一条，元/吨）</div>',
'<div class="mono">吨均利润 π&nbsp;&nbsp;&nbsp;= 电池级 Li2CO3≥99.5% 现货价 − C<sub>k</sub>&nbsp;&nbsp;(元/吨)</div>',
'<div class="mono">利润率&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;= π / C<sub>k</sub> × 100%</div>',
'<div class="mono">情景测算成本&nbsp;= 澳矿 6%Li2O 价(美元/吨) × 汇率 × 单耗系数 + 加工费</div>',
'<div class="dim">恒等式在 973 个交易日 × 3 个口径上<strong>逐日精确成立</strong>：'
+ 'med(钢联利润 − (现货 − 成本)) = <b>0</b>。因此页面直接用「现货 − 成本」派生利润，钢联利润序列仅作校验。</div></div>',

'<div class="msec"><h3>二、三口径完全成本（钢联 DM.MB_YS_DATA_0004 · 日度 · 元/吨）</h3>',
'<table class="mt"><tr><th>口径</th><th>成本 INDEX_CODE</th><th>利润 INDEX_CODE</th><th>起始</th><th>最新成本</th><th>最新利润</th><th>最新利润率</th></tr>',
'<tr><td><b>外采锂精矿</b>（主口径）</td><td>ID01835360</td><td>ID01835359</td><td>2023-02-01</td><td>85,911</td><td class="pos">+2,339</td><td>+2.72%</td></tr>',
'<tr><td>外采锂云母</td><td>ID01835358</td><td>ID01835361</td><td>2023-05-22</td><td>94,899</td><td class="neg">−6,649</td><td>−7.01%</td></tr>',
'<tr><td>碳化法</td><td>ID02215009</td><td>ID02215004</td><td>2025-10-20</td><td>93,254</td><td class="neg">−5,004</td><td>−5.37%</td></tr>',
'</table>',
'<div class="dim">口径分工：<b>外采锂精矿</b> = 买 6%Li₂O 锂辉石精矿自加工（行业主流路线）；'
+ '<b>外采锂云母</b> = 买锂云母精矿自加工；<b>碳化法</b> = 锂盐厂标准工艺口径（序列 2025-10-20 起，仅 297 天）。'
+ '三者成本区间 85.9k~94.9k，云母法因品位低、能耗高而最贵。</div></div>',

'<div class="msec"><h3>三、价格与上游（钢联 GL_DATA 实测 · 勾选/滑杆参数）</h3>',
'<table class="mt"><tr><th>变量</th><th>钢联指标</th><th>INDEX_CODE</th><th>频率</th><th>最新值</th></tr>',
'<tr><td>电池级 Li2CO3≥99.5% 晚盘（主现货口径）</td><td>电池级碳酸锂 晚盘 市场价格</td><td>ID01720085</td><td>日度</td><td>88,500 元/吨</td></tr>',
'<tr><td>电池级 Li2CO3≥99.5% 早盘（可切换）</td><td>电池级碳酸锂 早盘 市场价格</td><td>ID01551919</td><td>日度</td><td>88,500 元/吨</td></tr>',
'<tr><td>工业级 早盘（图1 虚线对照）</td><td>工业级碳酸锂 早盘 市场价格</td><td>ID01551906</td><td>日度</td><td>86,500 元/吨</td></tr>',
'<tr><td>上游矿端</td><td>锂辉石精矿 6%Li2O 澳大利亚联邦产区 远期现货</td><td>ID02194397</td><td>日度</td><td>1,175 美元/吨</td></tr>',
'<tr><td>矿端备选（备注）</td><td>锂辉石精矿 6%Li2O CIF 均价（月度）</td><td>ID01722298</td><td>月度</td><td>1,238 美元/吨</td></tr>',
'<tr><td>LC99 / LC88 期货</td><td>futures.h5 连续收盘（99 持仓量加权 / 88 主力未复权）</td><td>—</td><td>日度</td><td>84,384 / — 元/吨</td></tr>',
'</table>',
'<div class="dim">现货与成本相关性：corr(电池级晚盘, 锂精矿成本) = <b>0.968</b>，而 corr(电池级晚盘, 锂精矿利润) = <b>0.109</b> —'
+ ' 说明碳酸锂 <b>价格本身不驱动利润</b>：成本曲线随矿价同向移动，行业长期被压在盈亏平衡线上'
+ '（利润率均值仅 <b>0.39%</b>，区间 −33.4% ~ +29.7%）。\n'
+ '上游传导：扣除截距后 成本 ÷ (澳矿价 × 7.1) = 隐含单耗系数，中位 <b>11.46</b>（十分位 9.61~13.12），'
+ '近四日 10.26 / 10.32 / 10.36 / 10.30；滞后扫描 lag0 r²=0.988 最优（lag40 仅 0.851）⇒ 成本与澳矿价同期联动，不做滞后对齐。</div></div>',

'<div class="msec"><h3>四、供给与库存（钢联 GL_DATA · 吨 / %）</h3>',
'<table class="mt"><tr><th>变量</th><th>钢联指标</th><th>INDEX_CODE</th><th>频率</th><th>最新值</th></tr>',
'<tr><td>产能利用率（图6）</td><td>碳酸锂 产能利用率 中华人民共和国</td><td>ID01445893</td><td>周度</td><td>85.2 %</td></tr>',
'<tr><td>产量（图5 面积）</td><td>碳酸锂 产量 中华人民共和国</td><td>ID01865204</td><td>月度</td><td>123,872 吨</td></tr>',
'<tr><td>库存（图5 虚线）</td><td>碳酸锂 库存 中华人民共和国</td><td>ID01865189</td><td>月度</td><td>20,980 吨</td></tr>',
'<tr><td>可售库存（图5 实线）</td><td>碳酸锂 可售库存</td><td>ID02026456</td><td>周度</td><td>9,874 吨</td></tr>',
'<tr><td>产量/库存（旧口径，同值，未重复入图）</td><td>ID01707451 / ID01707131</td><td>—</td><td>月度</td><td>—</td></tr>',
'</table>',
'<div class="dim">供给端：产量自 2022-01 的 21,390 吨升至 2026-11 的 <b>123,872 吨</b>（5.8 倍），'
+ '产能利用率均值 66.7%（区间 45.7%~87.1%），可售库存自 2025-04 的 29,230 吨去化至 9,874 吨。'
+ '产量/库存/可售库存三序列历史起点不一（可售库存仅 2025-04-11 起，月度库存 2023-10-31 起），长周期图已按 null 断开。</div></div>',

'<div class="msec"><h3>五、结论与已知噪声</h3>',
'<table class="mt"><tr><th>维度</th><th>数值</th><th>说明</th></tr>',
'<tr><td>行业利润率</td><td>均值 0.39%</td><td>2023 年均 −12,413 元/吨（亏损）→ 2024 +6,088 → 2025 −1,794 → 2026 +3,070</td></tr>',
'<tr><td>corr(现货, 成本)</td><td>0.968</td><td>价格与成本同涨同跌</td></tr>',
'<tr><td>corr(现货, 利润)</td><td>0.109</td><td>价格不能解释利润 ⇒ 页面的核心叙事是「成本曲线」而非「价格驱动」</td></tr>',
'<tr><td>corr(LC99, 现货)</td><td>0.973</td><td>期货与现货高度一致，基差均值 +3,026 元/吨</td></tr>',
'<tr><td>成本 = 67.33 × 澳矿 + 16,775</td><td>r² 0.988</td><td>残差 sd 8,809 元/吨 ⇒ 仅作敏感度参考，不画回归线</td></tr>',
'<tr><td>周度 生产成本 / 生产毛利</td><td>未入图</td><td>ID01349547 = 88,048、ID01349545 = +551.8（2027-01-01），与日度口径 85,911/+2,339 不自洽（差 5,641 vs 551.8）</td></tr>',
'</table>',
'<div class="dim">⚠ 已剔除的指标：钢联「云母」检索结果全为 USGS 云母膏/云母板等矿产品，与锂云母成本口径无关；'
+ '电池级升贴水 ID01922187 / ID01922207（2024-11-14 起，−500→+2,250 元/吨）与工业级-电池级价差相关性仅 −0.546，未入主图；'
+ '公司出厂价/挂牌价族（DM.MB_NY_DATA_0001）与市场价口径重复，不纳入。'
+ 'ID02475196（2026-09-11 起 18 行）来源待确认，暂不用。</div></div>'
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

render();
})();
'''

PAGE = r'''<!DOCTYPE html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>碳酸锂 LC · 成本与利润</title>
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
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin-bottom:16px}
.kpi{background:#141821;border:1px solid #232833;border-radius:10px;padding:12px 14px}
.kv{font-size:19px;color:#e8edf5;font-variant-numeric:tabular-nums}
.kv i{font-size:11px;color:#7b8598;font-style:normal;margin-left:5px}
.kt{font-size:12px;color:#7b8598;margin-top:2px}
.kpi.pos .kv{color:#e05c5c}.kpi.neg .kv{color:#4caf7d}
.ctl{display:flex;gap:18px;flex-wrap:wrap;align-items:flex-end}
.sl{display:flex;flex-direction:column;gap:4px;font-size:12px;color:#9aa4b8}
.sl input[type=range]{width:150px}
.sl b{color:#ffb347;font-weight:600}
.rng,.sm{display:inline-flex;gap:6px}
.sm{display:inline-flex;gap:6px}
.rng{margin-left:auto}
.rng button,.sm button{background:#1b2130;border:1px solid #2a3142;color:#9aa4b8;border-radius:6px;padding:4px 11px;cursor:pointer;font-size:12px}
.rng button.on,.sm button.on{background:#232f47;border-color:#3c5480;color:#cfe0ff}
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
.dlg .x{position:absolute;top:12px;right:18px;background:none;border:none;color:#7b8598;font-size:22px;cursor:pointer;line-height:1}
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
#c1,#c2,#c3,#c4,#c5,#c6{position:relative}
#c1 svg,#c2 svg,#c3 svg,#c4 svg,#c5 svg,#c6 svg{cursor:crosshair}
.hovtip{position:absolute;pointer-events:none;display:none;background:#0b0f16;border:1px solid #2f3b52;border-radius:6px;padding:6px 10px;font-size:11.5px;color:#c8ced9;white-space:nowrap;line-height:1.8;z-index:5;box-shadow:0 4px 14px rgba(0,0,0,.45)}
.hovtip .hr{display:flex;gap:14px;justify-content:space-between}
.hovtip .hr span{color:#8a94a8}
.hovtip .hr b{color:#e8edf5;font-weight:600;font-variant-numeric:tabular-nums}
</style>
</head><body>
<div class="wrap">
<div class="top"><h1>碳酸锂 LC · 成本与利润</h1>
<a href="/futurebasic/">← 返回品种图鉴</a>
<a href="/futurebasic/lhcost.html">生猪成本页 →</a>
<a href="/futurebasic/eggcost.html">鸡蛋成本页 →</a>
<button class="mbtn" id="btnMeth">方法论 · 用了哪些数据</button></div>
<div class="sub">三口径完全成本（外采锂精矿 / 外采锂云母 / 碳化法, 钢联日度实测）对比电池级现货价
 → <code>利润 = 现货价 − 完全成本</code>, 逐日精确成立 (med 偏差 0)</div>
<div class="kpis" id="kpi"></div>
<div class="card"><div class="ct">参数与口径</div>
<div class="cd">切换现货口径 / 情景测算成本参数 · 拖动滑杆实时重算</div>
<div class="ctl">
<label class="sl">汇率 <b id="sFXv">7.10</b> 元/美元
<input id="sFX" type="range" min="6.4" max="7.8" step="0.05" value="7.1"></label>
<label class="sl">单耗系数 <b id="sMULTv">8.5</b> ×矿价
<input id="sMULT" type="range" min="7.5" max="11.5" step="0.1" value="8.5"></label>
<label class="sl">加工费 <b id="sBASEv">15000</b> 元/吨
<input id="sBASE" type="range" min="0" max="40000" step="500" value="15000"></label>
<label class="sl"><span><input id="estMode" type="checkbox" checked> 叠加澳矿情景测算成本</span></label>
<span class="sm"><button data-sm="0" class="on">电池级 晚盘</button><button data-sm="1">电池级 早盘</button></span>
<span class="rng"><button data-rng="all" class="on">全部</button>
<button data-rng="2">近 2 年</button><button data-rng="1">近 1 年</button></span>
</div><div class="note" id="note"></div>
<div style="margin-top:10px"><button class="mbtn" id="btnMeth2">方法论 · 用了哪些数据</button></div></div>
<div class="card"><div class="ct">三口径完全成本 vs 碳酸锂现货价</div>
<div class="cd">元/吨 · 红带 = 盈利区间 (现货 &gt; 锂精矿成本), 绿带 = 亏损区间 · 鼠标移入显示逐日数值</div>
<div class="legend"><span><i style="background:#5aa0ff"></i>电池级 现货 (晚盘/早盘)</span>
<span><i style="background:#ffb347"></i>外采锂精矿 完全成本</span>
<span><i style="background:#c792ea"></i>外采锂云母 完全成本</span>
<span><i style="background:#4fd1c5"></i>碳化法 完全成本</span>
<span><i style="background:#8fc4ff"></i>工业级 早盘</span>
<span><i style="background:#7b8598"></i>澳矿情景测算成本</span></div>
<div id="c1"></div></div>
<div class="card"><div class="ct">吨均生产利润（三口径）</div>
<div class="cd">元/吨 = 现货 − 完全成本 · 实心带 = 外采锂精矿 (红盈利 / 绿亏损), 紫虚线 = 外采锂云母, 青虚线 = 碳化法</div>
<div class="legend"><span><i style="background:#e05c5c"></i>盈利 (锂精矿)</span>
<span><i style="background:#4caf7d"></i>亏损 (锂精矿)</span>
<span><i style="background:#c792ea"></i>外采锂云母</span>
<span><i style="background:#4fd1c5"></i>碳化法</span></div>
<div id="c2"></div></div>
<div class="card"><div class="ct">利润率（π ÷ 完全成本）</div>
<div class="cd">% · 红带 = 盈利, 绿带 = 亏损 · 长期贴近 0 线 = 行业处于盈亏平衡</div>
<div class="legend"><span><i style="background:#ffb347"></i>外采锂精矿</span>
<span><i style="background:#c792ea"></i>外采锂云母</span>
<span><i style="background:#4fd1c5"></i>碳化法</span></div>
<div id="c3"></div></div>
<div class="card"><div class="ct">上游 · 锂辉石精矿 6%Li₂O 澳矿远期现货价</div>
<div class="cd">美元/吨 · 澳大利亚联邦产区 远期现货 (ID02194397, 日度) · 成本曲线随矿价同期联动 (lag0 r² 0.988 最优)</div>
<div id="c4"></div></div>
<div class="card"><div class="ct">供给与库存</div>
<div class="cd">吨 · 蓝面积 = 月度产量, 蓝虚线 = 月度库存, 橙线 = 可售库存 (周度)</div>
<div class="legend"><span><i style="background:#6c8ebf"></i>月度产量</span>
<span><i style="background:#5aa0ff"></i>月度库存</span>
<span><i style="background:#ffb347"></i>可售库存 (周)</span></div>
<div id="c5"></div></div>
<div class="card"><div class="ct">产能利用率（钢联周度）</div>
<div class="cd">% · 均值 66.7%, 区间 45.7%~87.1%</div>
<div id="c6"></div></div>
<div class="card"><div class="ct">分年度均值</div>
<table><thead><tr><th>年</th><th>电池级现货 (元/吨)</th><th>锂精矿成本</th>
<th>锂精矿利润</th><th>利润率</th><th>锂云母成本</th><th>锂云母利润</th><th>样本</th></tr></thead>
<tbody id="ytab"></tbody></table></div>
<div class="note">数据: 钢联 GL_DATA 碳酸锂序列 (现货 ID01720085/ID01551919, 三口径成本利润 ID01835360/1835359/1835358/1835361/22015009/22015004, 澳矿 ID02194397, 供需 ID01445893/1865204/1865189/2026456) + futures.h5 LC99/LC88 连续收盘 (834 根, 2023-07-21 → 2026-12-28) · 样本 973 个交易日 (2023-02-01 → 2026-12-30)</div>
</div>
<div class="mask" id="methMask"><div class="dlg">
<button class="x" id="methClose">×</button>
<h2>方法论 · 成本模型、口径与数据来源</h2>
<div class="dim">碳酸锂成本曲线与利润 — 点右上角 × / Esc / 空白处关闭</div>
<div id="methBody"></div></div></div>
<script>window.LCC = __DATA__;</script>
<script>window.GL = __GL__;</script>
<script>__JS__</script>
</body></html>
'''


def _load_series():
    p = os.path.join(HERE, "data.js")
    txt = open(p, encoding="utf-8").read()
    d = json.loads(txt.split("=", 1)[1].rstrip().rstrip(";"))
    B = d["bars"]
    lc = dict(zip(B["LC"]["d"], B["LC"]["c"]))
    cs = json.load(open(os.path.join(HERE, "_gl_lc.json"), encoding="utf-8"))["cost_sp"]["d"]
    days = sorted(set(lc) | set(int(x) for x in cs))
    return {"d": days,
            "lc": [round(lc[x], 2) if x in lc else None for x in days],
            "lc88": _load_lc88(days)}


def _load_lc88(days):
    """LC88 主力连续收盘 (futures.h5, 未复权原始价); 缺失处回退 LC99。"""
    import h5py
    H5 = "/home/orientlab/ruijian/factorlab/bundle/futures.h5"
    out = []
    try:
        f = h5py.File(H5, "r")
        m8 = {int(t["datetime"]) // 1_000_000: float(t["close"]) for t in f["LC88"][:]}
        m99 = {int(t["datetime"]) // 1_000_000: float(t["close"]) for t in f["LC99"][:]}
        for x in days:
            v = m8.get(x, m99.get(x))
            out.append(round(v, 2) if v is not None else None)
    except Exception:
        out = [None] * len(days)
    return out


def _load_gl_series():
    """钢联 GL_DATA 碳酸锂序列 (_gl_lc.json, 日期 yyyymmdd 字符串 → int)。"""
    p = os.path.join(HERE, "_gl_lc.json")
    if not os.path.exists(p):
        return {}
    raw = json.load(open(p, encoding="utf-8"))
    out = {}
    for k, v in raw.items():
        out[k] = {"d": [int(str(x).replace("-", "")) for x in v["d"]],
                  "v": [round(float(x), 2) for x in v["v"]]}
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
    print("lccost.html size: %d KB" % (len(h.encode("utf-8")) // 1024))
