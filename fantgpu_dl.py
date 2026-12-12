#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fantgpu-dl —— 风华（fantasyxpu）驱动历史版本爬取 / 下载小工具

原理（公开页面的正常接口）：
  驱动说明页 https://www.fantasyxpu.com/support/driver-description?id=<ID>
  会调用后端公开接口：
      GET https://www.fantasyxpu.com:8060/home/drive/info?query_id=<ID>
  返回 JSON，其中 data 就是该驱动记录（文件 md5、文件名、OS、CPU 架构、发布时间、
  以及直接可用的 file_url）。不存在/未公开的 ID 返回 {"data": null}。
  所以按 ID 递增探测即可把「下拉列表里看不到的历史驱动」全部枚举出来。

用法：
  python fantgpu_dl.py crawl  [--start 1] [--end 2000] [--step 1] [--fresh]
  python fantgpu_dl.py list   [--os windows|linux] [--q 关键字] [--sort date|id]
  python fantgpu_dl.py show   --id 68
  python fantgpu_dl.py get    --id 68            # 下载单个
  python fantgpu_dl.py get    --all --os windows --out downloads
"""

import argparse
import hashlib
import json
import os
import re
import ssl
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "https://www.fantasyxpu.com:8060/home/drive/info?query_id={id}"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) fantgpu-dl/1.0"
CATALOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "catalog", "fantgpu_catalog.json")

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def fetch_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        raw = r.read()
    for enc in ("utf-8", "gbk"):
        try:
            return json.loads(raw.decode(enc))
        except Exception:
            continue
    raise ValueError("cannot decode response")


def classify(rec):
    """返回 win / linux / other。注意：Windows 包也是 .tar.gz，只能靠文件名/type 里的 win|linux 判断"""
    osv = (rec.get("os_version") or "").lower()
    name = ((rec.get("file_name") or "") + " " + (rec.get("type") or "")).lower()
    if "windows" in osv or re.search(r"[-_]win([-_.]|$)", name) or name.strip().endswith((".exe", ".msi")):
        return "win"
    if any(k in osv for k in ("linux", "kylin", "uos", "ubuntu", "centos", "debian", "麒麟", "统信")) \
            or "linux" in name or name.strip().endswith((".deb", ".rpm", ".run")):
        return "linux"
    return "other"


def parse_arch(rec):
    n = (rec.get("file_name") or "").lower()
    for a in ("loongarch64", "x86_64", "aarch64", "arm64", "amd64", "x86", "generic"):
        if a in n:
            return a
    return ""


def parse_ver(rec):
    n = (rec.get("file_name") or "") + " " + (rec.get("type") or "")
    m = re.search(r"(v?\d+\.\d+(?:\.\d+){0,2})", n)
    return m.group(1) if m else ""


def load_catalog():
    if os.path.exists(CATALOG):
        with open(CATALOG, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_catalog(cat):
    os.makedirs(os.path.dirname(CATALOG), exist_ok=True)
    tmp = CATALOG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cat, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, CATALOG)


def probe_one(i):
    try:
        j = fetch_json(API.format(id=i))
    except Exception as e:
        return i, None, str(e)
    d = j.get("data") if isinstance(j, dict) else None
    return i, d, None


def cmd_crawl(args):
    cat = {} if args.fresh else load_catalog()
    todo = [i for i in range(args.start, args.end + 1, args.step) if str(i) not in cat]
    print(f"[crawl] 计划探测 {len(todo)} 个 ID ({args.start}..{args.end} step {args.step})，已有 {len(cat)} 条")
    found = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for n, (i, d, err) in enumerate(ex.map(probe_one, todo), 1):
            if d:
                key = str(d.get("id", i))
                cat[key] = d
                found += 1
                print(f"  + {d.get('id')}  {d.get('os_version'):<12} {d.get('file_name')}")
            if n % 100 == 0:
                save_catalog(cat)
                print(f"  ... {n}/{len(todo)}  命中 {found}  用时 {time.time()-t0:.0f}s")
    save_catalog(cat)
    print(f"[crawl] 完成：命中 {found}，目录共 {len(cat)} 条 -> {CATALOG}")


def fmt_size(n):
    try:
        n = int(n)
    except Exception:
        return "-"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f}{unit}"
        n /= 1024
    return f"{n:.1f}TB"


def cmd_list(args):
    cat = load_catalog()
    rows = list(cat.values())
    if args.os:
        rows = [r for r in rows if classify(r) == args.os]
    if getattr(args, "ver", None):
        rows = [r for r in rows if args.ver.lower() in parse_ver(r).lower()]
    if args.q:
        q = args.q.lower()
        rows = [r for r in rows if q in (r.get("file_name") or "").lower()
                or q in (r.get("os_version") or "").lower()
                or q in (r.get("type") or "").lower()]
    rows.sort(key=(lambda r: r.get("release_time") or "") if args.sort == "date" else (lambda r: r.get("id", 0)),
              reverse=not args.asc)
    if args.limit:
        rows = rows[:args.limit]
    print(f"{'ID':>5}  {'平台':<5} {'版本':<10} {'架构':<12} {'大小':>8}  {'发布':<10}  文件名")
    for r in rows:
        print(f"{r.get('id',0):>5}  {classify(r):<5} {parse_ver(r):<10} {parse_arch(r):<12} "
              f"{fmt_size(r.get('file_size')):>8}  {str(r.get('release_time'))[:10]:<10}  {r.get('file_name')}")
    print(f"共 {len(rows)} 条")


def cmd_show(args):
    cat = load_catalog()
    r = cat.get(str(args.id))
    if not r:
        print("目录里没有这个 ID，先 crawl 或者直接 probe")
        _, d, err = probe_one(args.id)
        if err:
            print("probe 失败:", err)
            return
        r = d
    if not r:
        print("该 ID 无数据（隐藏/不存在）")
        return
    print(json.dumps(r, ensure_ascii=False, indent=2))


def download(rec, outdir):
    url = rec.get("file_url")
    name = rec.get("file_name") or f"driver-{rec.get('id')}.bin"
    if not url:
        print("  记录没有 file_url，跳过")
        return None
    os.makedirs(outdir, exist_ok=True)
    dst = os.path.join(outdir, name)
    if os.path.exists(dst) and os.path.getsize(dst) == int(rec.get("file_size") or 0):
        print(f"  已存在，跳过：{dst}")
        return dst
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    md5 = hashlib.md5()
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=60, context=CTX) as r, open(dst + ".part", "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            md5.update(chunk)
            done += len(chunk)
            if total:
                pct = done * 100 // total
                print(f"\r  {pct:3d}%  {done/(1<<20):.1f}/{total/(1<<20):.1f} MB", end="")
    print()
    os.replace(dst + ".part", dst)
    exp = (rec.get("file_md5") or "").lower()
    got = md5.hexdigest()
    ok = (not exp) or exp == got
    print(f"  {'MD5 OK' if ok else 'MD5 不匹配! exp=' + exp + ' got=' + got}  {dst}  ({time.time()-t0:.0f}s)")
    return dst


def cmd_export(args):
    """把目录里的记录连同说明文字导出成 markdown 文档"""
    cat = load_catalog()
    rows = list(cat.values())
    if args.os:
        rows = [r for r in rows if classify(r) == args.os]
    rows.sort(key=lambda r: r.get("id", 0))
    outdir = args.out
    os.makedirs(outdir, exist_ok=True)
    n = 0
    for r in rows:
        plat = classify(r)
        ver = parse_ver(r) or "na"
        name = f"{r.get('id'):0>4}_{plat}_{ver}.md"
        path = os.path.join(outdir, name)
        body = (f"---\n"
                f"id: {r.get('id')}\n"
                f"platform: {plat}\n"
                f"version: {ver}\n"
                f"arch: {parse_arch(r)}\n"
                f"file_name: {r.get('file_name')}\n"
                f"file_size: {r.get('file_size')}\n"
                f"file_md5: {r.get('file_md5')}\n"
                f"path_md5: {r.get('path_md5')}\n"
                f"release_time: {r.get('release_time')}\n"
                f"created_at: {r.get('created_at')}\n"
                f"updated_at: {r.get('updated_at')}\n"
                f"product_id: {r.get('product_id')}\n"
                f"file_url: {r.get('file_url')}\n"
                f"---\n\n"
                f"# {r.get('file_name')}\n\n"
                f"{r.get('description') or ''}\n")
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
        n += 1
    print(f"[export] 写出 {n} 篇说明文档 -> {outdir}")


def cmd_get(args):
    cat = load_catalog()
    if args.id:
        rec = cat.get(str(args.id))
        if not rec:
            _, rec, err = probe_one(args.id)
            if err or not rec:
                print("拿不到记录:", err or "无数据")
                return
        download(rec, args.out)
        return
    if not args.all:
        print("用 --id 或 --all")
        return
    rows = list(cat.values())
    if args.os:
        rows = [r for r in rows if classify(r) == args.os]
    if getattr(args, "ver", None):
        rows = [r for r in rows if args.ver.lower() in parse_ver(r).lower()]
    rows.sort(key=lambda r: r.get("id", 0))
    print(f"[get] 共 {len(rows)} 个待下载")
    for r in rows:
        print(f"- {r.get('id')} {r.get('file_name')}")
        try:
            download(r, args.out)
        except Exception as e:
            print("  失败:", e)


def main():
    p = argparse.ArgumentParser(description="风华驱动历史版本爬取/下载")
    sub = p.add_subparsers(dest="cmd", required=True)

    pc = sub.add_parser("crawl", help="按 ID 探测并写入目录")
    pc.add_argument("--start", type=int, default=1)
    pc.add_argument("--end", type=int, default=2000)
    pc.add_argument("--step", type=int, default=1)
    pc.add_argument("--workers", type=int, default=10)
    pc.add_argument("--fresh", action="store_true", help="清空现有目录重新爬")
    pc.set_defaults(func=cmd_crawl)

    pl = sub.add_parser("list", help="列出目录")
    pl.add_argument("--os", choices=["win", "linux", "other"])
    pl.add_argument("--q", help="关键字过滤（文件名/OS/type）")
    pl.add_argument("--sort", choices=["date", "id"], default="date")
    pl.add_argument("--asc", action="store_true")
    pl.add_argument("--ver", help="按版本过滤，如 5.1.36")
    pl.add_argument("--limit", type=int)
    pl.set_defaults(func=cmd_list)

    ps = sub.add_parser("show", help="显示单条记录")
    ps.add_argument("--id", type=int, required=True)
    ps.set_defaults(func=cmd_show)

    pe = sub.add_parser("export", help="把说明文章导出为 markdown")
    pe.add_argument("--os", choices=["win", "linux", "other"])
    pe.add_argument("--out", default="docs")
    pe.set_defaults(func=cmd_export)

    pg = sub.add_parser("get", help="下载")
    pg.add_argument("--id", type=int)
    pg.add_argument("--all", action="store_true")
    pg.add_argument("--os", choices=["win", "linux", "other"])
    pg.add_argument("--ver", help="按版本过滤，如 5.1.36")
    pg.add_argument("--out", default="downloads")
    pg.set_defaults(func=cmd_get)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()
