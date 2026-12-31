#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生猪 LH 成本曲线页 (lhcost.html)

数据来自 data.js (C 玉米 / M 豆粕 / LH 生猪 99 连续收盘), 纯手写 SVG, 零依赖。
成本口径见 LH_cost.md:
    配合料价  P_F = 0.6*C + 0.2*M + 0.2*P_O            (元/吨)
    饲料/头   x_f = W*FCR*P_F/1000
    仔猪/头   x_p = x_f*20/56   (或 仔猪现货式 PIGW*仔猪价)
    其他/头   x_o = x_f*24/56
    完全成本  K   = (x_f + x_p + x_o)/W*1000           (元/吨)
    头均盈利      = (LH - K)*W/1000
"""
import json, os

import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import contract_change

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "lhcost.html")

JS = r'''
(function(){
"use strict";
const P = window.LHC;
const D = P.d, C = P.c, M = P.m, LH = P.lh, LHM = P.lhm || P.lh, N = D.length;
/* LH = LH99 持仓量加权连续; LHM = LH88 主力连续 (未复权原始价) */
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

const par = { PO: 2400, FCR: 2.8, W: 115, pigMode: 0, pigPrice: 23.2, PIGW: 15,
              glMode: 0, lhmode: 0, rng: "all" };
const EL = function(id){ return document.getElementById(id); };
const CSS = { k: "#ffb347", lh: "#5aa0ff", lhm: "#8fc4ff", up: "#e05c5c", dn: "#4caf7d",
              grid: "#1e2431", ax: "#7b8598", feed: "#ffb347", pig: "#e05c5c",
              other: "#6c8ebf", ratio: "#c792ea" };

/* ---------- 成本计算 ---------- */
function compute(){
  const out = [];
  const PX = par.lhmode ? LHM : LH;          /* 猪价口径: 0=LH99, 1=LH88 主力连续 (未复权) */
  for (let i = 0; i < N; i++){
    const day = D[i];
    /* 口径: 默认 = 期货 99 连续 + 参数; glMode = 钢联 GL_DATA 实测 (玉米/豆粕/料肉比/体重/仔猪现货) */
    const cU = par.glMode ? glOr(G && G.corn, day, C[i]) : C[i];
    const mU = par.glMode ? glOr(G && G.meal, day, M[i]) : M[i];
    const fcrU = par.glMode ? glOr(G && G.fcr, day, par.FCR) : par.FCR;
    const wU = par.glMode ? glOr(G && G.w, day, par.W) : par.W;
    const feed = 0.6 * cU + 0.2 * mU + 0.2 * par.PO;        // 元/吨 配合料
    const xf = wU * fcrU * feed / 1000;                     // 元/头 饲料
    let xp, pigSrc;
    if (par.glMode){
      const pig = glAt(G && G.piglet, day);                 // 7kg 仔猪 元/头
      xp = (pig === null) ? par.PIGW * par.pigPrice : pig;
      pigSrc = (pig === null) ? 0 : 1;
    } else {
      xp = par.pigMode ? par.PIGW * par.pigPrice : xf * 20 / 56;
      pigSrc = par.pigMode ? 1 : 0;
    }
    const xo = xf * 24 / 56;
    const tot = xf + xp + xo;
    const K = tot / wU * 1000;
    out.push({ feed: feed, xf: xf, xp: xp, xo: xo, K: K, px: PX[i],
               cU: cU, mU: mU, fcrU: fcrU, wU: wU, pigSrc: pigSrc,
               prof: (PX[i] - K) * wU / 1000,
               ratio: PX[i] / cU, Kratio: K / cU });
  }
  return out;
}

/* ---------- 画布参数 ---------- */
const W0 = 1040, ML = 66, MR = 56, MT = 14, MB = 28;
function fit(){ const e = EL("cwrap"); return Math.max(560, Math.min(1200, e.clientWidth || 1000)); }

function xAt(i, n, w){ return ML + i * (w - ML - MR) / Math.max(1, n - 1); }
function yAt(v, lo, hi, h){ return MT + (hi - v) / (hi - lo) * (h - MT - MB); }

function nice(v){ // 取整刻度步长
  const p = Math.pow(10, Math.floor(Math.log(v) / Math.LN10)), f = v / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
}
function yGrid(g, lo, hi, w, h, dec, suffix){
  const span = hi - lo, step = Math.max(nice(span / 5), Math.pow(10, -dec));
  const a = Math.ceil(lo / step) * step;
  for (let v = a; v <= hi + step * 1e-9; v += step){
    const y = yAt(v, lo, hi, h);
    if (y < MT - 1 || y > h - MB + 1) continue;
    g.push('<line x1="' + ML + '" y1="' + y.toFixed(1) + '" x2="' + (w - MR) +
           '" y2="' + y.toFixed(1) + '" stroke="' + CSS.grid + '" stroke-width="1"/>');
    g.push('<text x="' + (ML - 9) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" fill="' +
           CSS.ax + '" font-size="11">' + v.toFixed(dec) + (suffix || "") + '</text>');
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

/* ---------- 主图: LH vs 成本 K ---------- */
function drawMain(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 400, g = [];
  const ks = [], ls = [];
  for (let i = i0; i <= i1; i++){ ks.push(R[i].K); ls.push(LH[i]); ls.push(LHM[i]); }
  let lo = Math.min.apply(null, ks.concat(ls)), hi = Math.max.apply(null, ks.concat(ls));
  const pad = (hi - lo) * 0.08; lo -= pad; hi += pad;
  yGrid(g, lo, hi, w, h, 0);
  xTicks(g, i0, i1, w, h, n);
  /* 盈亏色带: 按符号分段填两线之间的多边形 (以所选猪价口径为准) */
  let s = i0;
  for (let i = i0 + 1; i <= i1 + 1; i++){
    const cur = i <= i1 ? (R[i].px - R[i].K > 0) : null;
    const prv = R[i - 1].px - R[i - 1].K > 0;
    if (cur !== prv){
      const up = prv;
      const top = [], bot = [];
      for (let j = s; j < i; j++){
        top.push([xAt(j - i0, n, w), yAt(R[j].px, lo, hi, h)]);
        bot.push([xAt(j - i0, n, w), yAt(R[j].K, lo, hi, h)]);
      }
      g.push('<path d="' + poly(top.concat(bot.reverse())) + 'Z" fill="' + (up ? CSS.up : CSS.dn) +
             '" fill-opacity="0.16"/>');
      s = i;
    }
  }
  const lines = [[R.map(function(r){ return r.K; }), CSS.k, "1.7", ""],
                 [LH, CSS.lh, "1.7", ""],
                 [LHM, CSS.lhm, "1.5", ' stroke-dasharray="6 4"']];
  for (const [arr, col, sw, dash] of lines){
    const pts = [];
    for (let i = i0; i <= i1; i++) pts.push([xAt(i - i0, n, w), yAt(arr[i], lo, hi, h)]);
    g.push('<path d="' + poly(pts) + '" fill="none" stroke="' + col + '" stroke-width="' + sw + '"' + dash + '/>');
  }
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 头均盈利 ---------- */
function drawProfit(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 250, g = [];
  let lo = 0, hi = 0;
  for (let i = i0; i <= i1; i++){ lo = Math.min(lo, R[i].prof); hi = Math.max(hi, R[i].prof); }
  const pad = (hi - lo) * 0.1; lo -= pad; hi += pad;
  yGrid(g, lo, hi, w, h, 0);
  xTicks(g, i0, i1, w, h, n);
  const y0 = yAt(0, lo, hi, h);
  g.push('<line x1="' + ML + '" y1="' + y0.toFixed(1) + '" x2="' + (w - MR) +
         '" y2="' + y0.toFixed(1) + '" stroke="#3a4155" stroke-width="1"/>');
  let s = i0;
  for (let i = i0 + 1; i <= i1 + 1; i++){
    const cur = i <= i1 ? R[i].prof > 0 : null;
    const prv = R[i - 1].prof > 0;
    if (cur !== prv){
      const up = prv, pts = [[xAt(s - i0, n, w), y0]];
      for (let j = s; j < i; j++) pts.push([xAt(j - i0, n, w), yAt(R[j].prof, lo, hi, h)]);
      pts.push([xAt(i - 1 - i0, n, w), y0]);
      g.push('<path d="' + poly(pts) + 'Z" fill="' + (up ? CSS.up : CSS.dn) + '" fill-opacity="0.75"/>');
      s = i;
    }
  }
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 成本构成 (堆叠, 元/头) ---------- */
function drawStack(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 250, g = [];
  let hi = 0;
  for (let i = i0; i <= i1; i++) hi = Math.max(hi, R[i].xf + R[i].xp + R[i].xo);
  hi *= 1.12;
  yGrid(g, 0, hi, w, h, 0);
  xTicks(g, i0, i1, w, h, n);
  const keys = ["xf", "xp", "xo"], cols = [CSS.feed, CSS.pig, CSS.other];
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

/* ---------- 猪粮比 ---------- */
function drawRatio(R, i0, i1, w){
  const n = i1 - i0 + 1, h = 230, g = [];
  let lo = 1e9, hi = 0;
  for (let i = i0; i <= i1; i++){ lo = Math.min(lo, R[i].ratio); hi = Math.max(hi, R[i].ratio); }
  lo = Math.min(lo, 4) - 0.3; hi = Math.max(hi, 6.2) + 0.3;
  yGrid(g, lo, hi, w, h, 1);
  xTicks(g, i0, i1, w, h, n);
  for (const [v, lab, col] of [[6, "盈亏平衡 6:1", "#9aa4b8"], [5, "一级预警 5:1", CSS.up]]){
    const y = yAt(v, lo, hi, h);
    g.push('<line x1="' + ML + '" y1="' + y.toFixed(1) + '" x2="' + (w - MR) + '" y2="' +
           y.toFixed(1) + '" stroke="' + col + '" stroke-dasharray="5 4" stroke-width="1"/>');
    g.push('<text x="' + (w - MR - 4) + '" y="' + (y - 5).toFixed(1) + '" text-anchor="end" fill="' +
           col + '" font-size="10">' + lab + '</text>');
  }
  /* 盈亏色带: LH/C 相对 6:1 */
  let s0 = i0;
  for (let i = i0 + 1; i <= i1 + 1; i++){
    const cur = i <= i1 ? R[i].ratio > 6 : null, prv = R[i - 1].ratio > 6;
    if (cur !== prv){
      const y6 = yAt(6, lo, hi, h), pts = [[xAt(s0 - i0, n, w), y6]];
      for (let j = s0; j < i; j++) pts.push([xAt(j - i0, n, w), yAt(R[j].ratio, lo, hi, h)]);
      pts.push([xAt(i - 1 - i0, n, w), y6]);
      g.push('<path d="' + poly(pts) + 'Z" fill="' + (prv ? CSS.up : CSS.dn) + '" fill-opacity="0.18"/>');
      s0 = i;
    }
  }
  const pts = [];
  for (let i = i0; i <= i1; i++) pts.push([xAt(i - i0, n, w), yAt(R[i].ratio, lo, hi, h)]);
  g.push('<path d="' + poly(pts) + '" fill="none" stroke="' + CSS.ratio + '" stroke-width="1.7"/>');
  return '<svg data-lo="' + lo + '" data-hi="' + hi + '" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">' + g.join("") + '</svg>';
}

/* ---------- 年度表 ---------- */
function yearTable(R){
  const agg = {};
  for (let i = 0; i < N; i++){
    const y = Math.floor(D[i] / 10000);
    if (!agg[y]) agg[y] = { k: 0, p: 0, n: 0, pf: 0 };
    agg[y].k += R[i].K; agg[y].p += R[i].px; agg[y].pf += R[i].prof; agg[y].n++;
  }
  const rows = [];
  Object.keys(agg).sort().forEach(function(y){
    const a = agg[y], k = a.k / a.n, p = a.p / a.n, pf = a.pf / a.n;
    rows.push("<tr><td>" + y + "</td><td>" + Math.round(k) + "</td><td>" + Math.round(p) +
              '</td><td class="' + (p - k >= 0 ? "pos" : "neg") + '">' + (p - k >= 0 ? "+" : "") +
              Math.round(p - k) + '</td><td class="' + (pf >= 0 ? "pos" : "neg") + '">' +
              (pf >= 0 ? "+" : "") + Math.round(pf) + "</td><td>" + a.n + "</td></tr>");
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
  const i1 = N - 1, w = W0;
  EL("c1").innerHTML = drawMain(R, i0, i1, w);
  EL("c2").innerHTML = drawProfit(R, i0, i1, w);
  EL("c3").innerHTML = drawStack(R, i0, i1, w);
  EL("c4").innerHTML = drawRatio(R, i0, i1, w);
  const PXN = par.lhmode ? "LH88" : "LH99";
  hov(EL("c1"), i0, i1, w, 400, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["完全成本 K", Math.round(r.K) + " 元/吨"],
            ["生猪 " + PXN, Math.round(r.px) + " 元/吨"],
            ["价差 LH−K", (r.px - r.K >= 0 ? "+" : "") + Math.round(r.px - r.K)],
            ["头均盈利", (r.prof >= 0 ? "+" : "") + Math.round(r.prof) + " 元/头"]];
  }, function(k){ return [[R[k].px, CSS.lh], [R[k].K, CSS.k]]; });
  hov(EL("c2"), i0, i1, w, 250, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["头均盈利", (r.prof >= 0 ? "+" : "") + Math.round(r.prof) + " 元/头"],
            ["出栏体重 W", Math.round(r.wU) + " kg"]];
  }, function(k){ return [[R[k].prof, R[k].prof >= 0 ? CSS.up : CSS.dn]]; });
  hov(EL("c3"), i0, i1, w, 250, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["饲料 x_f", Math.round(r.xf) + " 元/头"],
            ["仔猪 x_p", Math.round(r.xp) + " 元/头"],
            ["其他 x_o", Math.round(r.xo) + " 元/头"],
            ["合计", Math.round(r.xf + r.xp + r.xo) + " 元/头"]];
  });
  hov(EL("c4"), i0, i1, w, 230, function(k){
    const r = R[k];
    return [["日期", String(D[k])],
            ["猪粮比 " + PXN + " / C", r.ratio.toFixed(2)],
            ["生猪 " + PXN, Math.round(r.px) + " 元/吨"],
            ["玉米 C", Math.round(r.cU) + " 元/吨"]];
  }, function(k){ return [[R[k].ratio, CSS.ratio]]; });
  const i = N - 1, r = R[i];
  EL("kpi").innerHTML =
    kpi("完全成本 K", Math.round(r.K) + '<i>元/吨</i>', "") +
    kpi(par.lhmode ? "生猪 LH88 主力连续" : "生猪 LH99 持仓加权", Math.round(r.px) + '<i>元/吨</i>', "") +
    kpi("头均盈利", (r.prof >= 0 ? "+" : "") + Math.round(r.prof) + '<i>元/头</i>', r.prof >= 0 ? "pos" : "neg") +
    kpi("猪粮比 LH/C", r.ratio.toFixed(2), r.ratio < 5 ? "neg" : "") +
    kpi("饲料 / 仔猪 / 其他", Math.round(r.xf) + " / " + Math.round(r.xp) + " / " + Math.round(r.xo) + '<i>元/头</i>', "") +
    kpi("成本拆解", Math.round(r.feed) + '<i>元/吨 料价</i>', "");
  EL("ytab").innerHTML = yearTable(R);
  /* 滑杆显示值: 钢联口径下显示序列实测值(滑杆已锁定), 否则显示参数值 */
  EL("sFCRv").textContent = r.fcrU.toFixed(2);
  EL("sWv").textContent = Math.round(r.wU);
  EL("sFCR").value = Math.min(3.2, Math.max(2.5, r.fcrU));
  EL("sW").value = Math.min(130, Math.max(100, Math.round(r.wU)));
  if (r.pigSrc){
    /* 钢联 7kg 仔猪 元/头 口径 */
    EL("uPIGP").textContent = "元/头 (7kg)";
    EL("sPIGPv").textContent = Math.round(r.xp);
    EL("sPIGP").value = Math.min(45, Math.max(15, r.xp / par.PIGW));
  } else {
    EL("uPIGP").textContent = "元/kg";
    EL("sPIGPv").textContent = par.pigPrice.toFixed(1);
    EL("sPIGP").value = Math.min(45, Math.max(15, par.pigPrice));
  }
  EL("sPOv").textContent = par.PO;
  EL("sPO").value = par.PO;
  EL("note").textContent = (par.glMode
      ? "钢联 GL_DATA 实测口径: 玉米 ID01208430 (日) / 豆粕 ID00402686 (日) / 料肉比 ID01348495 (月) / 出栏体重 ID01208800 (周) / 7kg 仔猪 ID01208717 (周) / 猪粮比 ID01450117 (日)"
      : "期货口径(" + (par.lhmode ? "LH88 主力连续(未复权)" : "LH99 持仓加权") + "): P_O=" + par.PO + " 元/吨, FCR=" + par.FCR + ", 出栏体重 " + par.W + " kg" +
        (par.pigMode ? ", 仔猪 " + par.PIGW + "kg × " + par.pigPrice.toFixed(1) + " 元/kg" : ", 仔猪按饲料 20/56 反推")) +
    "\n当前: 玉米 " + Math.round(r.cU) + ", 豆粕 " + Math.round(r.mU) +
    ", FCR " + r.fcrU.toFixed(2) + ", 体重 " + Math.round(r.wU) + " kg, " +
    (r.pigSrc ? "仔猪 钢联现货 " + Math.round(r.xp) + " 元/头" : "仔猪 比例法 " + Math.round(r.xp) + " 元/头") +
    " · 猪价口径 " + (par.lhmode ? "LH88 主力连续(未复权) " : "LH99 持仓加权 ") + Math.round(r.px) + " 元/吨" +
    " · 最新交易日 " + D[i];
}
function kpi(t, v, cls){
  return '<div class="kpi ' + (cls || "") + '"><div class="kv">' + v + '</div><div class="kt">' + t + '</div></div>';
}

/* ---------- 交互 ---------- */
function bind(id, key, dec, mul){
  const e = EL(id);
  if (!e) return;
  e.addEventListener("input", function(){
    if (par.glMode && (key === "FCR" || key === "W" || key === "pigPrice")) { last = null; render(); return; }
    par[key] = parseFloat(e.value) * (mul || 1);
    EL(id + "v").textContent = par[key].toFixed(dec);
    last = null; render();
  });
}
bind("sPO", "PO", 0);
bind("sFCR", "FCR", 1);
bind("sW", "W", 0);
bind("sPIGP", "pigPrice", 1);
EL("pigMode").addEventListener("change", function(e){
  par.pigMode = e.target.checked ? 1 : 0;
  if (par.pigMode) { par.glMode = 0; EL("glMode").checked = false; }
  last = null; render();
});
/* 钢联口径下: FCR / W / 仔猪价 由 GL_DATA 序列驱动 → 锁定对应滑杆 */
function syncLock(){
  const on = !!par.glMode;
  ["sFCR", "sW", "sPIGP", "pigMode"].forEach(function(id){
    const e = EL(id);
    if (e) e.disabled = on;
  });
  ["lbFCR", "lbW", "lbPIGP", "lbPIGM"].forEach(function(id){
    const e = EL(id);
    if (e) e.classList.toggle("locked", on);
  });
  ["lkFCR", "lkW", "lkPIGP"].forEach(function(id){
    const e = EL(id);
    if (e) e.textContent = on ? "(钢联实测)" : "";
  });
}
EL("glMode").addEventListener("change", function(e){
  par.glMode = e.target.checked ? 1 : 0;
  if (par.glMode) { par.pigMode = 0; EL("pigMode").checked = false; }
  syncLock();
  last = null; render();
});
Array.prototype.forEach.call(document.querySelectorAll("[data-px]"), function(b){
  b.addEventListener("click", function(){
    Array.prototype.forEach.call(document.querySelectorAll("[data-px]"), function(x){ x.classList.remove("on"); });
    b.classList.add("on"); par.lhmode = parseInt(b.dataset.px, 10); last = null; render();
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
'<div class="msec"><h3>一、成本模型框架（两口径共用）</h3>',
'<div class="mono">配合料价  P_F = 0.6·C + 0.2·M + 0.2·P_O&nbsp;&nbsp;(元/吨)</div>',
'<div class="mono">饲料/头   x_f = W · FCR · P_F / 1000&nbsp;&nbsp;(元/头)</div>',
'<div class="mono">仔猪/头   x_p = 20/56·x_f （比例法） 或 仔猪现货价（元/头）</div>',
'<div class="mono">其他/头   x_o = 24/56·x_f&nbsp;&nbsp;（人工+折旧+防疫等，按饲料 24/56 折算）</div>',
'<div class="mono">完全成本  K   = (x_f + x_p + x_o) / W · 1000&nbsp;&nbsp;(元/吨)</div>',
'<div class="mono">头均盈利      = (LH − K) · W / 1000&nbsp;&nbsp;(元/头)</div>',
'<div class="dim">比例 56 : 20 : 24 来自饲料 / 仔猪 / 其他三项的历史成本结构；W、FCR、P_O 可滑杆调参。</div></div>',

'<div class="msec"><h3>二、不用钢联数据（默认 · 期货口径）</h3>',
'<table class="mt"><tr><th>变量</th><th>取值来源</th><th>当前值</th><th>备注</th></tr>',
'<tr><td>玉米 C</td><td><b>期货 99 连续收盘</b>（DCE 玉米主连）</td><td>2159 元/吨</td><td>data.js 序列 C</td></tr>',
'<tr><td>豆粕 M</td><td><b>期货 99 连续收盘</b>（DCE 豆粕主连）</td><td>2931 元/吨</td><td>data.js 序列 M</td></tr>',
'<tr><td>生猪 LH</td><td><b>LH99 持仓量加权连续</b>（默认） 或 <b>LH88 主力连续</b>（未复权原始价，按钮切换）</td><td>9177 / 8410 元/吨</td><td>KPI、盈利、猪粮比、年度表均随口径联动；不采用复权 LH888</td></tr>',
'<tr><td>其他原料 P_O</td><td><b>人工参数</b>（滑杆，默认 2400 元/吨）</td><td>2400 元/吨</td><td>玉米/豆粕之外的碎米、麸皮、预混料等</td></tr>',
'<tr><td>料肉比 FCR</td><td><b>人工参数</b>（滑杆，默认 2.8）</td><td>2.8</td><td>行业常数（原 2.8 → 实测 2.55）</td></tr>',
'<tr><td>出栏体重 W</td><td><b>人工参数</b>（滑杆，默认 115 kg）</td><td>115 kg</td><td>行业常数（原 115 → 实测 126）</td></tr>',
'<tr><td>仔猪价</td><td><b>默认比例法 20/56</b>；可勾选“仔猪现货价”用 15kg×23.2 元/kg</td><td>272 元/头（比例法）</td><td>15kg×23.2 现货式 → 348 元/头</td></tr>',
'<tr><td>猪价参考</td><td>LH 自身</td><td>9177 元/吨</td><td>猪粮比由 LH/C 现场计算</td></tr>',
'</table>',
'<div class="dim">特点：完全基于期货 99 连续行情 + 3 个行业常数，无第三方付费数据源；',
'corr(K, LH) = 0.648，K 区间 11456~15543，定位「底部支撑」而非定价上限。</div></div>',

'<div class="msec"><h3>三、用钢联数据（GL_DATA 实测口径 · 勾选开关后）</h3>',
'<table class="mt"><tr><th>变量</th><th>钢联指标</th><th>INDEX_CODE</th><th>频率</th><th>最新值</th></tr>',
'<tr><td>玉米 C</td><td>我的钢铁网 玉米 全国均价</td><td>ID01208430</td><td>日度</td><td>2198 元/吨</td></tr>',
'<tr><td>豆粕 M</td><td>豆粕 43%蛋白 汇总均价</td><td>ID00402686</td><td>日度</td><td>3201 元/吨</td></tr>',
'<tr><td>料肉比 FCR</td><td>生猪 料肉比</td><td>ID01348495</td><td>月度</td><td>2.55</td></tr>',
'<tr><td>出栏体重 W</td><td>生猪 出栏平均体重</td><td>ID01208800</td><td>周度</td><td>126.08 kg</td></tr>',
'<tr><td>仔猪 x_p</td><td>7kg 仔猪 规模化出栏均价</td><td>ID01208717</td><td>周度</td><td>119.29 元/头</td></tr>',
'<tr><td>猪粮比</td><td>官方 猪粮比价（用于交叉验证）</td><td>ID01450117</td><td>日度</td><td>4.22</td></tr>',
'<tr><td>饲料价校验</td><td>生猪饲料价格（仅校验，不入公式）</td><td>ID00402673</td><td>周度</td><td>2.67 元/kg</td></tr>',
'<tr><td>其他原料 P_O</td><td><b>仍用人工参数</b>（滑杆 2400）</td><td>—</td><td>—</td><td>2400 元/吨</td></tr>',
'</table>',
'<div class="dim">取值规则：按日期二分查找 ≤ 当前交易日的最近一条记录；序列未起始的日期回退到默认常数（FCR 2.8 / W 115 / 比例法）。',
'效果：corr(K, LH) 0.648 → 0.924，K 区间 9500~25211，最新 K 9836、头均 −83 元/头。</div></div>',

'<div class="msec"><h3>四、两口径差异一句话</h3>',
'<table class="mt"><tr><th>维度</th><th>期货口径（不用钢联）</th><th>钢联实测口径（用钢联）</th></tr>',
'<tr><td>玉米/豆粕</td><td>期货 99 连续收盘</td><td>现货均价（我的钢铁网）</td></tr>',
'<tr><td>料肉比 / 体重</td><td>常数 2.8 / 115</td><td>逐月 / 逐周实测</td></tr>',
'<tr><td>仔猪成本</td><td>饲料 × 20/56 比例反推</td><td>7kg 仔猪现货 元/头 直接代入</td></tr>',
'<tr><td>数据依赖</td><td>仅 data.js（99 连续）+ 人工常数</td><td>data.js + 钢联 Oracle GL_DATA</td></tr>',
'<tr><td>corr(K, LH)</td><td>0.648</td><td><b>0.924</b></td></tr>',
'</table></div>'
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

PAGE = (
    '<!DOCTYPE html>\n<html lang="zh-CN"><head>\n<meta charset="utf-8">\n'
    '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
    '<title>生猪 LH · 成本曲线与养殖利润</title>\n'
    '<style>\n'
    'body{margin:0;background:#0d1017;color:#c8ced9;font:14px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}\n'
    'a{color:#5aa0ff;text-decoration:none}\n'
    '.wrap{max-width:1180px;margin:0 auto;padding:22px 18px 60px}\n'
    'h1{font-size:22px;margin:0 0 6px;color:#e8edf5}\n'
    '.top{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap}\n'
    '.top a{font-size:13px}\n'
    '.sub{color:#7b8598;font-size:13px;margin-bottom:18px}\n'
    '.card{background:#141821;border:1px solid #232833;border-radius:10px;padding:14px 16px;margin-bottom:16px}\n'
    '.ct{font-size:14px;color:#e8edf5;margin-bottom:2px;font-weight:600}\n'
    '.cd{font-size:12px;color:#7b8598;margin-bottom:8px}\n'
    '.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-bottom:16px}\n'
    '.kpi{background:#141821;border:1px solid #232833;border-radius:10px;padding:12px 14px}\n'
    '.kv{font-size:19px;color:#e8edf5;font-variant-numeric:tabular-nums}\n'
    '.kv i{font-size:11px;color:#7b8598;font-style:normal;margin-left:5px}\n'
    '.kt{font-size:12px;color:#7b8598;margin-top:2px}\n'
    '.kpi.pos .kv{color:#e05c5c}.kpi.neg .kv{color:#4caf7d}\n'
    '.ctl{display:flex;gap:18px;flex-wrap:wrap;align-items:flex-end}\n'
    '.sl{display:flex;flex-direction:column;gap:4px;font-size:12px;color:#9aa4b8}\n'
    '.sl input[type=range]{width:150px}\n'
    '.sl b{color:#ffb347;font-weight:600}\n'
    '.sl.locked{opacity:.42}\n'
    '.sl.locked input{pointer-events:none;cursor:not-allowed}\n'
    '.sl.locked b{color:#7b8598}\n'
    '.lkhint{font-size:11px;color:#5aa0ff;margin-left:4px}\n'

    '.rng{display:inline-flex;gap:6px;margin-left:auto}\n'
    '.rng.flat{margin-left:0}\n'
    '.rng button{background:#1b2130;border:1px solid #2a3142;color:#9aa4b8;border-radius:6px;padding:4px 11px;cursor:pointer;font-size:12px}\n'
    '.rng button.on{background:#232f47;border-color:#3c5480;color:#cfe0ff}\n'
    'table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}\n'
    'th,td{padding:6px 9px;text-align:right;border-bottom:1px solid #1e2431}\n'
    'th{color:#7b8598;font-weight:500;text-align:right}\n'
    'td:first-child,th:first-child{text-align:left}\n'
    '.pos{color:#e05c5c}.neg{color:#4caf7d}\n'
    '.note{color:#7b8598;font-size:12px;margin-top:8px}\n'    '.mbtn{background:#1b2230;border:1px solid #2c3648;color:#c8ced9;border-radius:8px;padding:6px 14px;font-size:13px;cursor:pointer}\n'
    '.mbtn:hover{border-color:#5aa0ff;color:#e8edf5}\n'
    '.mask{position:fixed;inset:0;background:rgba(5,8,13,.78);display:none;align-items:flex-start;justify-content:center;z-index:50;overflow-y:auto;padding:40px 16px}\n'
    '.mask.on{display:flex}\n'
    '.dlg{background:#141821;border:1px solid #2c3648;border-radius:12px;max-width:920px;width:100%;padding:20px 24px 26px;position:relative}\n'
    '.dlg h2{font-size:18px;margin:0 0 4px;color:#e8edf5}\n'
    '.dlg .x{position:absolute;top:12px;right:16px;background:none;border:none;color:#7b8598;font-size:22px;cursor:pointer;line-height:1}\n'
    '.dlg .x:hover{color:#e8edf5}\n'
    '.msec{margin-top:16px}\n'
    '.msec h3{font-size:14px;color:#5aa0ff;margin:0 0 8px;font-weight:600}\n'
    '.mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13px;color:#c8ced9;padding:3px 0}\n'
    '.dim{color:#7b8598;font-size:12px;margin-top:8px;line-height:1.7}\n'
    '.mt{width:100%;border-collapse:collapse;font-size:12.5px}\n'
    '.mt th{text-align:left;color:#7b8598;font-weight:500;padding:6px 8px;border-bottom:1px solid #232833}\n'
    '.mt td{padding:6px 8px;border-bottom:1px solid #1b2029;color:#c8ced9;vertical-align:top}\n'
    '.mt td b{color:#e8edf5}\n'

    'code{background:#1b2130;padding:1px 5px;border-radius:4px;color:#b9c4d6;font-size:12px}\n'
    '.legend{display:flex;gap:14px;font-size:12px;color:#9aa4b8;margin-bottom:4px}\n'
    '#c1,#c2,#c3,#c4{position:relative}\n'
    '#c1 svg,#c2 svg,#c3 svg,#c4 svg{cursor:crosshair}\n'
    '.hovtip{position:absolute;pointer-events:none;display:none;background:#0b0f16;border:1px solid #2f3b52;border-radius:6px;padding:6px 10px;font-size:11.5px;color:#c8ced9;white-space:nowrap;line-height:1.8;z-index:5;box-shadow:0 4px 14px rgba(0,0,0,.45)}\n'
    '.hovtip .hr{display:flex;gap:14px;justify-content:space-between}\n'
    '.hovtip .hr span{color:#8a94a8}\n'
    '.hovtip .hr b{color:#e8edf5;font-weight:600;font-variant-numeric:tabular-nums}\n'
    '.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:middle}\n'
    '</style>\n</head><body>\n<div class="wrap">\n'
    '<div class="top"><h1>生猪 LH · 成本曲线与养殖利润</h1>'
    '<a href="/futurebasic/">← 返回品种图鉴</a>'
    '<button class="mbtn" id="btnMeth">方法论 · 用了哪些数据</button></div>\n'
    '<div class="sub">成本口径: 饲料 56% + 仔猪 20% + 其他 24%; 饲料 = 玉米 60% + 豆粕 20% + 其他原料 20%'
    ' → 简化式 <code>K = 3·C + M + 2400</code> 元/吨 (P_O=2400)</div>\n'
    '<div class="kpis" id="kpi"></div>\n'
    '<div class="card"><div class="ct">参数</div>'
    '<div class="cd">拖动滑杆实时重算全部图表; 默认值即 LH_cost.md 的口径</div>'
    '<div class="ctl">'
    '<label class="sl" id="lbPO">其他原料 P_O <b id="sPOv">2400</b> 元/吨'
    '<input id="sPO" type="range" min="1800" max="3200" step="50" value="2400"></label>'
    '<label class="sl" id="lbFCR">料肉比 FCR <b id="sFCRv">2.8</b><span class="lkhint" id="lkFCR"></span>'
    '<input id="sFCR" type="range" min="2.5" max="3.2" step="0.05" value="2.8"></label>'
    '<label class="sl" id="lbW">出栏体重 W <b id="sWv">115</b> kg<span class="lkhint" id="lkW"></span>'
    '<input id="sW" type="range" min="100" max="130" step="1" value="115"></label>'
    '<label class="sl" id="lbPIGP">仔猪现货价 <b id="sPIGPv">23.2</b> <span id="uPIGP">元/kg</span><span class="lkhint" id="lkPIGP"></span>'
    '<input id="sPIGP" type="range" min="15" max="45" step="0.2" value="23.2"></label>'
    '<label class="sl" id="lbPIGM"><span><input id="pigMode" type="checkbox"> 用仔猪现货价替代 20/56 比例法 (15kg 标准猪苗)</span></label>'
    '<label class="sl"><span><input id="glMode" type="checkbox"> 钢联 GL_DATA 实测口径 (玉米/豆粕/料肉比 2.55/体重 126/仔猪 119 元头)</span></label>'
    '<span class="rng flat" id="pxrng"><button data-px="0" class="on">猪价 LH99</button>'
    '<button data-px="1">猪价 LH88 主力连续</button></span>'
    '<span class="rng"><button data-rng="all" class="on">全部</button>'
    '<button data-rng="3">近 3 年</button><button data-rng="1">近 1 年</button></span>'
    '</div><div class="note" id="note"></div>'
    '<div style="margin-top:10px"><button class="mbtn" id="btnMeth2">方法论 · 用了哪些数据</button></div></div>\n'
    '<div class="card" id="cwrap"><div class="ct">完全成本 K vs 生猪 LH</div>'
    '<div class="cd">元/吨 · 红带 = 盈利区间 (LH &gt; K), 绿带 = 亏损区间 (LH &lt; K) · 鼠标移入显示逐日数值</div>'
    '<div class="legend"><span><i style="background:#ffb347"></i>完全成本 K</span>'
    '<span><i style="background:#5aa0ff"></i>生猪 LH99 持仓加权</span>'
    '<span><i style="background:#8fc4ff"></i>生猪 LH88 主力连续(未复权)</span></div>'
    '<div id="c1"></div></div>\n'
    '<div class="card"><div class="ct">头均盈利</div>'
    '<div class="cd">元/头 = (LH − K) × 出栏体重 / 1000</div><div id="c2"></div></div>\n'
    '<div class="card"><div class="ct">成本构成</div>'
    '<div class="cd">元/头 · 堆叠</div>'
    '<div class="legend"><span><i style="background:#ffb347"></i>饲料</span>'
    '<span><i style="background:#e05c5c"></i>仔猪</span>'
    '<span><i style="background:#6c8ebf"></i>其他(人工折旧)</span></div>'
    '<div id="c3"></div></div>\n'
    '<div class="card"><div class="ct">猪粮比 LH / C</div>'
    '<div class="cd">对照发改委 6:1 盈亏平衡线 与 5:1 过度下跌一级预警线</div>'
    '<div id="c4"></div></div>\n'
    '<div class="card"><div class="ct">分年度均值</div>'
    '<table><thead><tr><th>年</th><th>成本 K</th><th>猪价 LH</th><th>价差</th>'
    '<th>头均盈利</th><th>样本</th></tr></thead><tbody id="ytab"></tbody></table></div>\n'
    '<div class="note">数据: futures.h5 99 连续收盘 (LH/C/M, 1447 个共同交易日) · '
    '外部校验: 发改委猪粮比 2026-03~09 连续 7 月 &lt;5:1; 农业农村部仔猪集贸价 2026 均值 23.22 元/kg</div>\n'
    '</div>\n'
    '<div class="mask" id="methMask"><div class="dlg">'
    '<button class="x" id="methClose">\u00d7</button>'
    '<h2>方法论 · 两套口径分别用了哪些数据</h2>'
    '<div class="dim">成本模型、数据来源与参数说明 — 点右上角 × / Esc / 空白处关闭</div>'
    '<div id="methBody"></div></div></div>\n'
'<script>window.LHC = __DATA__;</script>\n<script>window.GL = __GL__;</script>\n<script>__JS__</script>\n</body></html>\n'
)


def _load_series():
    p = os.path.join(HERE, "data.js")
    txt = open(p, encoding="utf-8").read()
    d = json.loads(txt.split("=", 1)[1].rstrip().rstrip(";"))
    B = d["bars"]
    ser = {s: dict(zip(B[s]["d"], B[s]["c"])) for s in ("C", "M", "LH")}
    days = sorted(set(ser["C"]) & set(ser["M"]) & set(ser["LH"]))
    return {"d": days,
            "c": [round(ser["C"][x], 2) for x in days],
            "m": [round(ser["M"][x], 2) for x in days],
            "lh": [round(ser["LH"][x], 2) for x in days],
            "lhm": _load_lh88(days)}


def _load_lh88(days):
    """LH88 主力连续收盘 (futures.h5, 未复权原始价); 缺失处回退 LH99。"""
    import h5py
    H5 = "/home/orientlab/ruijian/factorlab/bundle/futures.h5"
    out = []
    try:
        import contract_change as _cc
        f = h5py.File(H5, "r")
        m8 = {int(t["datetime"]) // 1_000_000: float(t["close"]) for t in f["LH88"][:]}
        m99 = {int(t["datetime"]) // 1_000_000: float(t["close"]) for t in f["LH99"][:]}
        def _cut(_m):               # 合约变更/停更截断 (见 contract_change.py)
            if not _cc.info("LH"):
                return _m
            _ds = sorted(_m)
            _i0, _i1 = _cc.keep_index(_ds, "LH"), _cc.keep_n(_ds, "LH")
            _keep = set(_ds[_i0:_i1])
            return {k: v for k, v in _m.items() if k in _keep}
        m8, m99 = _cut(m8), _cut(m99)
        for x in days:
            v = m8.get(x, m99.get(x))
            out.append(round(v, 2) if v is not None else None)
    except Exception:
        out = [None] * len(days)
    return out


def _load_gl_series():
    """钢联 GL_DATA 实测序列 (由 /tmp/gl_fetch.py 落盘为 _gl_series.json)。"""
    p = os.path.join(HERE, "_gl_series.json")
    if not os.path.exists(p):
        return {}
    raw = json.load(open(p, encoding="utf-8"))
    out = {}
    for k, v in raw.items():
        # 日期转 int yyyymmdd 便于与 D 比较
        out[k] = {"d": [int(str(x).replace("-", "")) for x in v["d"]],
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
    print("lhcost.html size: %d KB" % (len(h.encode("utf-8")) // 1024))
