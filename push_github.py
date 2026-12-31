#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 /home/orientlab/futurebasic 的静态站点推到 GitHub Pages。

用法:
    export GITHUB_TOKEN=ghp_xxx        # personal access token (scope: repo)
    python3 push_github.py --repo futures-dashboard          # 推送到 github.com/<owner>/futures-dashboard
    python3 push_github.py --repo futures-dashboard --dry   # 只打印将要做的事

脚本做的事:
 1. 生成 GitHub Pages 可用的副本 (站点根目录): 把 /futurebasic/ 绝对路径改成相对路径
 2. git init 一个独立的发布仓库 (不影响本地 .git 历史)
 3. 用 token 创建 GitHub repo (已存在则复用) 并 force push 到 gh-pages 分支
 4. 开启 Pages (从 gh-pages 分支) 并打印访问地址
"""
import argparse, json, os, shutil, subprocess, sys, urllib.request, urllib.error

SRC = os.path.dirname(os.path.abspath(__file__))
PUB = os.path.join(os.path.dirname(SRC), "_futurebasic_gh")
PAGES_BASE = "/futurebasic"

# 需要把绝对路径改写为相对路径的文件
REWRITE = ["index.html", "graph.html", "treemap.html", "treemap_oi.html",
           "3d.html", "lh3d.html", "lhcost.html","eggcost.html","lccost.html"]
# 发布时排除的文件
EXCLUDE = {".git", ".gitignore", "__pycache__", "oci_client", "instantclient.zip",
           "index_main_map.csv", "mysteel_index.csv", "mysteel_tree.json",
           "tb_map_full.json", "updateing_index.csv", "_msdata_cnt.json"}


def run(cmd, **kw):
    print("+", " ".join(cmd) if isinstance(cmd, list) else cmd)
    return subprocess.run(cmd, shell=isinstance(cmd, str), check=False,
                          text=True, capture_output=True, **kw)


def api(method, path, token, data=None):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        data=json.dumps(data).encode() if data else None,
        headers={"Authorization": "Bearer " + token,
                 "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def prepare():
    if os.path.exists(PUB):
        shutil.rmtree(PUB)
    os.makedirs(PUB)
    for name in sorted(os.listdir(SRC)):
        if name in EXCLUDE or name.startswith("_"):
            continue
        sp, dp = os.path.join(SRC, name), os.path.join(PUB, name)
        if os.path.isdir(sp):
            shutil.copytree(sp, dp)
        else:
            shutil.copy2(sp, dp)
    # 重写绝对路径 -> 相对
    for f in REWRITE:
        p = os.path.join(PUB, f)
        if not os.path.exists(p):
            continue
        s = open(p, encoding="utf-8").read()
        s = s.replace('href="' + PAGES_BASE + '/"', 'href="./"')
        s = s.replace('href="' + PAGES_BASE + '/index.html', 'href="./index.html')
        s = s.replace('href="' + PAGES_BASE + '/', 'href="./')
        s = s.replace("fetch('" + PAGES_BASE + "/3d_data/'", "fetch('3d_data/'")
        s = s.replace('"' + PAGES_BASE + '/3d_data/"', '"3d_data/"')
        s = s.replace("'" + PAGES_BASE + "/3d_data/'", "'3d_data/'")
        s = s.replace(PAGES_BASE + "/3d_data/", "3d_data/")
        s = s.replace("location.href = '" + PAGES_BASE + "/?focus='", "location.href = './?focus='")
        # 局域网绝对地址 -> 相对路径 (发布后不能指向 192.168.x.x)
        s = s.replace("http://192.168.106.141:8701" + PAGES_BASE + "/", "./")
        open(p, "w", encoding="utf-8").write(s)
    # .nojekyll 让 GitHub Pages 不跑 Jekyll (下划线开头的文件也能发布)
    open(os.path.join(PUB, ".nojekyll"), "w").close()
    print("发布副本 ->", PUB)


def check_clean():
    r = subprocess.run(["git", "-C", SRC, "status", "--porcelain"], text=True, capture_output=True)
    if r.stdout.strip():
        print("警告: 本地仓库有未提交改动:\n" + r.stdout)
    return r.stdout.strip() == ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="futures-dashboard")
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN", ""))
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--owner", default="")
    a = ap.parse_args()

    if a.dry:
        prepare()
        print("dry-run: 未推送")
        return
    if not a.token:
        sys.exit("缺少 token: export GITHUB_TOKEN=...")
    st, me = api("GET", "/user", a.token)
    if st != 200:
        sys.exit("token 无效: %s %s" % (st, me.get("message")))
    owner = a.owner or me["login"]
    print("账号:", owner)

    prepare()

    # 建仓 (已存在则复用)
    st, r = api("POST", "/user/repos", a.token, {"name": a.repo, "private": False,
                 "description": "Futures varieties atlas (静态站点)"})
    if st == 422:
        print("仓库已存在, 复用:", owner + "/" + a.repo)
    elif st != 201:
        sys.exit("建仓失败: %s %s" % (st, r.get("message")))
    else:
        print("已创建:", r["html_url"])

    # 独立 git 发布
    g = ["git", "-C", PUB]
    subprocess.run(g + ["init", "-q", "-b", "gh-pages"], check=True)
    subprocess.run(g + ["config", "user.name", owner], check=True)
    subprocess.run(g + ["config", "user.email", "dingchaoqun@gmail.com"], check=True)
    subprocess.run(g + ["add", "-A"], check=True)
    subprocess.run(g + ["commit", "-q", "-m", "deploy: static site to GitHub Pages"], check=True)
    url = "https://%s:%s@github.com/%s/%s.git" % (owner, a.token, owner, a.repo)
    subprocess.run(g + ["config", "http.version", "HTTP/1.1"], check=False)
    subprocess.run(g + ["config", "http.postBuffer", "524288000"], check=False)
    r = subprocess.run(g + ["push", "-f", "-q", url, "gh-pages"], text=True, capture_output=True)
    if r.returncode:
        # 避免 token 出现在报错里
        print(r.stderr.replace(a.token, "***")[-800:])
        sys.exit("push 失败")
    print("已推送 gh-pages")

    # 开启 Pages
    st, r = api("PUT", "/repos/%s/%s/pages" % (owner, a.repo), a.token,
                {"source": {"branch": "gh-pages", "path": "/"}})
    if st in (201, 204):
        print("Pages 已开启:", "https://%s.github.io/%s/" % (owner, a.repo))
    else:
        print("Pages 设置:", st, r.get("message", ""))
    print("Pages 地址: https://%s.github.io/%s/" % (owner, a.repo))


if __name__ == "__main__":
    main()
