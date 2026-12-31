# -*- coding: utf-8 -*-
"""
合约变更 / 数据断层 配置文件 (唯一权威来源)。

背景
----
futures.h5 中的 xx99 连续序列在「主力换月 / 合约规格重设 / 长期无成交后复牌」处
会出现价格跳变(台阶)。若把变化点之前的历史与之后混用, 收益率、波动率、相关性、
成本模型(如 FB 旧胶合板 90 元/张 → 新纤维板 1480 元/张)全部失效。

本文件记录已核实的变更点; 读取 h5 的所有构建脚本统一调用 keep_mask() 截断:
**只保留变化点(含)之后的数据, 变化点之前全部丢弃。**

判定口径(见探测 A–AJ, 明细记录在本文件 KEEP 的 note 字段)
--------------------------------------------------------
1. 主判据: xx99 出现量级台阶, 而 xx888(复权连续) 同日 ratio≈1.0  ⇒ 拼接缝。
2. 同日多合约重定价中位数 medcon(ncon>=3) ≈ r99 ⇒ 市场整体同涨跌, 属真实行情, 不截断;
   medcon≈1 而 r99 大跳 ⇒ 拼接 / 薄市噪声。
3. 全合约同日一起被重定价 ⇒ 规格/挂牌重设 (FB 20191202); 仅 99 跳而单合约不动 ⇒ 换月。
4. 长期 vol==0 空转后复牌 ⇒ 有效新起点 (BB 20240506, FU 20180716, WR 20181016)。

用法
----
    from contract_change import keep_mask, keep_index, info
    mask = keep_mask(dates, 'FB')          # bool 数组, True = 保留
    i0   = keep_index(dates, 'FB')         # 第一个保留位置的整型下标 (0 = 不截)
    info('FB')                             # -> {'keep_from': 20191202, 'reason': ..., ...} or None
"""
from bisect import bisect_left

# 变化点之前的全部丢弃；不设 keep_until 时一直保留到序列末尾。
# 如需「只保留到某日为止」，返回元组 (keep_from, keep_until)，keep_until 可为 None。
KEEP = {
    # ---------------- 合约规格 / 挂牌重设 (量纲变化) ----------------
    'FB': {
        'keep_from': 20191202,
        'keep_until': None,
        'kind': 'spec_reset',
        'reason': '胶合板 → 纤维板 规格重设: 20191202 当日全体在交易合约由 ~90 元/张 重定价到 '
                  '1350–1550 元/张 (FB2005 90.25 → FB2006 1200.00, 相邻月合约中位数比 13.30; '
                  '新规格合约 FB2010/FB2011 挂牌日 = 20191202); FB99 当日 r=15.338 而 FB888 r=1.000。',
        'note': '旧规格 20131206–20191129 (close 47–102 元) 全部丢弃; '
                '新规格自 20191202 (close 1480.89) 起。',
    },
    # ---------------- 长期零成交后复牌 (有效新起点) ----------------
    'BB': {
        'keep_from': 20240506,
        'keep_until': None,
        'kind': 'resume_after_dormant',
        'reason': '胶合板 2022-06-28 → 2024-04-30 共 448 个交易日 vol==0 (2023 全年 0 成交), '
                  '2024-05-06 复牌 (pre close 400.00 → 361.58, v=19, oi=4), 其后恢复连续成交; '
                  '加上 20180914–20210929 共 8 处 888FLAT 的挂牌价整体上移, 旧段价格无可交易性。',
        'note': '2013-12-06 → 2024-04-30 全部丢弃; 自 20240506 起 (2024 年后 vol>0 天数 150–225)。',
    },
    'FU': {
        'keep_from': 20180716,
        'keep_until': None,
        'kind': 'resume_after_dormant',
        'reason': '燃料油 2012–2017 几乎全年零成交 (6 年合计不足 4 万手, 年均仅数千手至万手级别), '
                  '20170926–20180508 连续 142 根 + 20180510–20180628 连续 35 根 vol==0; '
                  '20180716 恢复连续成交 (v=59658, 其后 2018 成交 7853 万手)。'
                  '当日 r99=0.793 而同日 3 张合约中位数 medcon=0.762 → 真实大跌, 非拼接缝。',
        'note': '2005-01-04 → 20180628 全部丢弃; 自 20180716 (c=2984.50) 起。',
    },
    'WR': {
        'keep_from': 20181016,
        'keep_until': None,
        'kind': 'resume_after_dormant',
        'reason': '线材 2016/2017 年成交总量仅 122/196 手, 20180511–20180831 连续 80 根 vol==0; '
                  '20181016 恢复连续成交 (v=16958, oi=3294, 其后 2019 年 vol>0 天数 237/244)。'
                  '此前 20180515 起的 99 台阶来自无成交合约挂牌价整体上移。',
        'note': '2009-03-27 → 20180914 全部丢弃; 自 20181016 (c=3980.46) 起。',
    },
}

# 尾部长期零成交 (但保留全部历史有量段): 数据只保留到「最后一个有成交日」为止。
# 这些是已退市/停更品种, 有效区间为 首日 → TRIM_TAIL。
TRIM_TAIL = {
    'JR': {'last_active': 20221230, 'zero_days': 966, 'reason': '2023 年起连续 966 根 vol==0 (0 成交)'},
    'LR': {'last_active': 20220630, 'zero_days': 862, 'reason': '2022-07 起连续 862 根 vol==0'},
    'PM': {'last_active': 20220711, 'zero_days': 1084, 'reason': '2022-07 起连续 1084 根 vol==0'},
    'RI': {'last_active': 20220630, 'zero_days': 1091, 'reason': '2022-07 起连续 1091 根 vol==0 (2023–2026 全 0)'},
    'TC': {'last_active': 20160308, 'zero_days': 22, 'reason': '2016-03 起连续 22 根 vol==0 (已退市)'},
    'WH': {'last_active': 20250815, 'zero_days': 331, 'reason': '2025-08 起连续 331 根 vol==0'},
    'WT': {'last_active': 20121030, 'zero_days': 17, 'reason': '2012-10-30 最后有量日 (已退市)'},
    'ZC': {'last_active': 20221230, 'zero_days': 966,
           'reason': '20221230 为最后一个有成交日 (c=810.85, v=4, oi=12; 前一日 1022.80 v=0); '
                     '20230103 起连续 966 根 vol==0, oi 12→0, 价格恒 801.40 → 动力煤已实质停更, '
                     '尾部零成交段全部裁掉 (r=0.793 系最后一日薄市定价, 非量纲变更)。'},
}

# 已核实「不是」断裂的品种 (勿截断), 仅作记录:
FALSE_ALARM = {
    'CU': '20081010 暴跌: prev_close 逐日衔接, 多日 o=h=l=c 跌停, 同日多合约同幅 → 真实行情',
    'EC': '20241008 r=0.755 但 medcon=0.740/ncon=6 → 全市场同幅下跌, 真实行情',
    'RO': '无 888 序列; 20080507/0509 r=0.743/1.304 但 medcon=0.981/1.001/ncon=6 → 非市场整体',
}


def info(sym):
    """返回某品种的变更配置 (合并 KEEP 与 TRIM_TAIL); 无配置返回 None。"""
    out = _cfg(sym)
    if out is None:
        return None
    out.setdefault('keep_from', None)
    out['sym'] = sym
    return out


def _cfg(sym):
    a, b = KEEP.get(sym), TRIM_TAIL.get(sym)
    if not a and not b:
        return None
    out = dict(a or {})
    out.update(b or {})
    return out


def keep_index(dates, sym):
    """返回第一个保留交易日的下标 (0 表示整段保留)。dates 需为升序 yyyymmdd 整数序列。"""
    cfg = _cfg(sym)
    if not cfg or not cfg.get('keep_from'):
        return 0
    kf = int(cfg['keep_from'])
    i = bisect_left(list(dates), kf)
    if i >= len(dates):
        return max(len(dates) - 1, 0)
    return i


def keep_n(dates, sym):
    """返回保留区间的末尾下标 (切片上界, 开区间)。"""
    t = _cfg(sym)
    if not t or not t.get('last_active'):
        return len(dates)
    la = int(t['last_active'])
    lo, hi = 0, len(dates)
    while lo < hi:
        mid = (lo + hi) // 2
        if dates[mid] <= la:
            lo = mid + 1
        else:
            hi = mid
    return lo


def keep_mask(dates, sym):
    """bool 列表: True = 保留 (变化点之后 / 停更点之前)。"""
    i0, i1 = keep_index(dates, sym), keep_n(dates, sym)
    return [i0 <= i < i1 for i in range(len(dates))]


def trim(dates, closes, sym, extra=None):
    """按配置截断 (dates, closes[, extra...]) -> 截断后的列表; 无配置原样返回。"""
    i0, i1 = keep_index(dates, sym), keep_n(dates, sym)
    if extra is None:
        return list(dates[i0:i1]), list(closes[i0:i1])
    return (list(dates[i0:i1]), list(closes[i0:i1])) + tuple(list(a[i0:i1]) for a in extra)


if __name__ == '__main__':
    print('KEEP (合约变更, 只留变化点之后):')
    for k, v in KEEP.items():
        print('  %-4s keep_from=%s  %s' % (k, v['keep_from'], v['kind']))
    print('TRIM_TAIL (停更, 只留到最后一个有成交日):')
    for k, v in TRIM_TAIL.items():
        print('  %-4s last_active=%s  zero_days=%d' % (k, v['last_active'], v['zero_days']))
    print('共 %d 个品种需要截断。' % (len(set(KEEP) | set(TRIM_TAIL))))
