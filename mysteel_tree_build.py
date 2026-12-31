#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""拉取 GL_DATA.MYSTEEL_INDEX -> 本地 CSV -> 过滤更新中 -> 现行快照 -> 树状 JSON

运行（需要 oracledb，只能用 venv_vllm）:
    LD_LIBRARY_PATH=/home/orientlab/futurebasic/oci_client/instantclient \
      /home/orientlab/venv_vllm/bin/python mysteel_tree_build.py

产物:
    mysteel_index.csv        全表原始快照 (386683 行)
    mysteel_tree.json        {meta, cats:[{name, n, types:[{name, n, regions:[{name, n, leaves:[...]}]}]}]}
"""
import json
import os
import time

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, "mysteel_index.csv")
IDX_CSV = os.path.join(HERE, "updateing_index.csv")
OUT = os.path.join(HERE, "mysteel_tree.json")


def load_table_map():
    """index_code -> 数据表 (统一 GL_DATA. 前缀)

    优先级：tb_map_full.json (MB_INDEX_MAIN_INFO 全量 967075 条，最全)
          > updateing_index.csv (旧 CSV，仅 84489 条)
    """
    m = {}
    # 次要：旧 CSV
    if os.path.exists(IDX_CSV):
        ix = pd.read_csv(IDX_CSV, dtype=str, usecols=["index_code", "traget_table"])
        for c, t in zip(ix["index_code"], ix["traget_table"]):
            t = (t or "").strip()
            if t:
                m[str(c).strip()] = "GL_DATA." + t.replace("DM.", "").strip()
    # 主要：MB_INDEX_MAIN_INFO 全量映射
    p = os.path.join(HERE, "tb_map_full.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            full = json.load(f)
        for c, t in full.items():
            if t:
                m[str(c).strip()] = "GL_DATA." + str(t).replace("DM.", "").strip()
    return m


def load_msdata_cnt():
    """index_code -> MYSTEEL_DATA 中的行数（兜底覆盖校验，由 _msdata_cnt.json 提供）"""
    p = os.path.join(HERE, "_msdata_cnt.json")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def fetch():
    import oracledb

    oracledb.init_oracle_client(
        lib_dir="/home/orientlab/futurebasic/oci_client/instantclient")
    con = oracledb.connect(
        user="zxzx_example", password="Zxzx_wd!202501",
        host="10.45.5.19", port=1521, service_name="zxzxsjcj")
    cur = con.cursor()
    cur.execute("SELECT * FROM GL_DATA.MYSTEEL_INDEX")
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    con.close()
    df = pd.DataFrame(rows, columns=cols)
    df.to_csv(CSV, index=False)
    return df


def clean(v):
    if v is None:
        return None
    if isinstance(v, float) and pd.isna(v):
        return None
    s = str(v).strip()
    return s or None


def region_of(r):
    """地区标签: 越具体越优先 (CITY > PORT > PROVINCE > AREA > COUNTRY)"""
    for col in ("CITY", "PORT", "PROVINCE", "AREA", "COUNTRY"):
        v = clean(r[col])
        if v:
            return v
    return "全国/未分地区"


def build(df=None):
    if df is None:
        df = pd.read_csv(CSV, dtype=str)

    n_all = len(df)
    u = df[df["UPDATE_STATUS"] == "更新中"].copy()
    n_upd = len(u)
    u["END_DATE_d"] = pd.to_datetime(u["END_DATE"], errors="coerce")
    u["UPD"] = pd.to_datetime(u["UPDATE_TIME"], errors="coerce")
    # 每个 INDEX_CODE 取现行记录: END_DATE 最新, 并列取 UPDATE_TIME 最新
    cur = u.sort_values(["END_DATE_d", "UPD"]).groupby("INDEX_CODE").tail(1)

    cats = {}
    tbl_map = load_table_map()
    ms_cnt = load_msdata_cnt()
    for r in cur.to_dict("records"):
        cat = clean(r["CATEGORY"]) or "未分类"
        typ = clean(r["INDEX_TYPE"]) or "未分类型"
        reg = region_of(r)
        code = clean(r["INDEX_CODE"])
        tb = tbl_map.get(code)
        tbs = None
        if not tb and ms_cnt.get(code, 0) > 0:
            # MB_INDEX_MAIN_INFO 里查不到的指标，数据在统一的 MYSTEEL_DATA 表里
            tb, tbs = "GL_DATA.MYSTEEL_DATA", "fallback"
        leaf = {
            "tb": tb,
            "tbs": tbs,
            "c": code,
            "n": clean(r["INDEX_NAME"]),
            "s": clean(r["INDEX_SHORT_NAME"]),
            "y": typ,
            "r": reg,
            "f": clean(r["FREQUENCY"]),
            "u": clean(r["UNIT"]),
            "b": clean(r["BEGIN_DATE"]),
            "e": clean(r["END_DATE"]),
            "src": clean(r["SOURCE_NAME"]),
            "d": clean(r["DESCRIPTION"]),
            "o": clean(r["OLD_INDEX_CODE"]),
            "t": clean(r["UPDATE_TIME"]),
            "cty": clean(r["COUNTRY"]),
            "ar": clean(r["AREA"]),
            "pr": clean(r["PROVINCE"]),
            "ci": clean(r["CITY"]),
            "po": clean(r["PORT"]),
        }
        cats.setdefault(cat, {}).setdefault(typ, {}).setdefault(reg, []).append(leaf)

    out = []
    for cat in sorted(cats, key=lambda k: (-sum(len(v) for v in cats[k].values()), k)):
        types = []
        for typ in sorted(cats[cat],
                          key=lambda k: (-sum(len(v) for v in cats[cat][k].values()), k)):
            regions = []
            for reg in sorted(cats[cat][typ],
                              key=lambda k: (-len(cats[cat][typ][k]), k)):
                leaves = sorted(cats[cat][typ][reg], key=lambda x: x["n"])
                regions.append({"name": reg, "n": len(leaves), "leaves": leaves})
            types.append({"name": typ, "n": sum(x["n"] for x in regions),
                          "regions": regions})
        out.append({"name": cat, "n": sum(x["n"] for x in types), "types": types})

    meta = {
        "source": "GL_DATA.MYSTEEL_INDEX",
        "table_map_source": "GL_DATA.MB_INDEX_MAIN_INFO.TRAGET_TABLE",
        "all_rows": n_all,
        "updating_rows": n_upd,
        "dropped_old_snapshots": n_upd - len(cur),
        "indexes": len(cur),
        "tb_from_main_map": sum(
            1 for c in cats.values() for t in c.values()
            for ls in t.values() for lf in ls if lf["tb"] and not lf["tbs"]),
        "tb_fallback_mysteel_data": sum(
            1 for c in cats.values() for t in c.values()
            for ls in t.values() for lf in ls if lf["tbs"] == "fallback"),
        "tb_null": sum(
            1 for c in cats.values() for t in c.values()
            for ls in t.values() for lf in ls if not lf["tb"]),
        "cats": len(out),
        "types": sum(len(c["types"]) for c in out),
        "regions": sum(len(t["regions"]) for c in out for t in c["types"]),
        "built": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    return {"meta": meta, "cats": out}


if __name__ == "__main__":
    df = fetch()
    tree = build(df)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(tree, f, ensure_ascii=False, separators=(",", ":"))
    m = tree["meta"]
    print("meta:", json.dumps(m, ensure_ascii=False))
    print("json size:", round(os.path.getsize(OUT) / 1024, 1), "KB")
