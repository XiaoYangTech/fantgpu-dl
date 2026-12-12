# fantgpu-dl

风华（fantasyxpu）GPU 驱动**历史版本**的爬取与下载小工具。

官网的「驱动下载」页只展示当前版本，但驱动说明页背后的一个公开接口可以按 ID 枚举出**全部记录**——
包括下拉列表里根本看不到的历史驱动。本工具把这件事做成了一个几十行的 Python 脚本，顺便把已经扒到的
目录和说明文档一起留档。

> 不是破解、没有绕过鉴权，用的就是官网页面自己调用的接口。频率请克制，仅供个人备份/兼容性测试。

## 原理

驱动说明页：

```
https://www.fantasyxpu.com/support/driver-description?id=<ID>
```

是 Next.js 客户端渲染的，真正的数据来自后端公开接口：

```
GET https://www.fantasyxpu.com:8060/home/drive/info?query_id=<ID>
```

返回：

```json
{"code":200,"message":"success","data":{
   "id":340,
   "file_name":"fantgpu-fh2m_v5.1.36-win-sp.tar.gz",
   "file_md5":"b8586d8f12bf5839da4fb4856b8572dd",
   "file_size":"69714411",
   "release_time":"2026-02-06 00:00:00",
   "created_at":"2026-02-09 10:35:16",
   "file_url":"https://www.fantasyxpu.com:8060/uploads/bigFiles/<hash>/<file_name>"
}}
```

- `data` 为 `null`：该 ID 不存在或未公开；
- `file_url` 直接可下载，不需要自己拼 `uploads/bigFiles/<hash>/<name>`；
- ID 全局递增，从 1 往上遍历即可枚举全部记录（实测 400 以后为空，全站 46 条）。

## 快速开始

无第三方依赖，Python 3.8+：

```bash
# 爬一遍（几十秒）
python fantgpu_dl.py crawl --start 1 --end 800 --workers 10

# 看有哪些版本
python fantgpu_dl.py list --os win
python fantgpu_dl.py list --os linux --sort id
python fantgpu_dl.py list --ver 5.1.36

# 看单条记录（含 file_url / md5 / 说明）
python fantgpu_dl.py show --id 340

# 下载（自动校验 md5）
python fantgpu_dl.py get --id 340
python fantgpu_dl.py get --all --os win --out downloads
python fantgpu_dl.py get --all --ver 5.1.36

# 把说明文章导出成 markdown
python fantgpu_dl.py export --out docs
```

目录默认写到脚本同级的 `fantgpu_catalog.json`，可以用 `--fresh` 清空重爬。

## 命令一览

| 命令 | 说明 |
|---|---|
| `crawl` | 按 ID 探测接口，增量写入目录；`--start/--end/--step/--workers/--fresh` |
| `list` | 列出目录；`--os win\|linux\|other`、`--ver`、`--q`、`--sort date\|id`、`--limit` |
| `show` | 显示单条完整记录（可绕开目录直接探） |
| `get` | 下载；`--id`、`--all`、`--os`、`--ver`、`--out`，带 md5 校验和断点式 `.part` |
| `export` | 每条记录导出一篇 front-matter + 说明的 markdown |

## 已收录的数据

- `catalog/fantgpu_catalog.json`：46 条记录（28 个唯一文件），含 md5、大小、`release_time`、`created_at`、`file_url`
- `docs/`：46 篇驱动说明（`0340_win_v5.1.36.md` 这种命名）
- `REPORT.md`：站点盘点（产品线、完整性、日期偏差）

### Windows 历史版本

| ID | 版本 | 大小 | 网站发布日期 | 入库时间 | 文件内构建时间 |
|---|---|---|---|---|---|
| 68 | v4.3.8 | 64MB | 2024-09-29 | 2024-09-29 | — |
| 336/337 | v5.1.12 | 133MB | 2025-07-01 | 2025-07-01 | — |
| 338 | v5.1.25 | 67MB | 2025-09-30 | 2025-11-11 | — |
| 339 | v5.1.28 | 133MB | 2025-11-11 | 2025-11-11 | — |
| 340 | v5.1.36 | 66MB | 2026-02-06 | 2026-02-09 | 2026-01-23 |
| 341 | v5.1.40 | 67MB | 2026-05-19 | 2026-06-01 | — |
| 350/357 | v5.1.42 | 67MB | 2026-06-24 / 06-30 | 2026-06-29 / 07-07 | 2026-06-12 |
| 364 | v5.1.54 | 67MB | 2026-10-23 | 2026-10-29 | 2026-10-13 |

Linux 侧 36 条（3.3.3.42 ~ 3.3.9.135，`x86_64 / arm64 / loongarch64`），`--os linux` 查看。

## 两个坑

1. **Windows 和 Linux 都是 `.tar.gz`**，光看后缀分不出来。本工具按文件名/`type` 里的 `-win-`、
   `linux` 关键字判断，`parse_arch()` 再单独提取架构。
2. 同一版本可能有**多次上传**（例如 v5.1.12 的两条差 1 字节，v5.1.42 的两条差 200 字节），
   目录里按 `file_md5` 可以区分，去重后是 28 个唯一文件。

## 目录结构

```
fantgpu-dl/
├── fantgpu_dl.py          # 主程序（零依赖）
├── catalog/
│   └── fantgpu_catalog.json
├── docs/                  # 46 篇驱动说明
├── REPORT.md              # 站点盘点
└── README.md
```

## 免责声明

数据来自风华官网的公开接口，版权归厂商所有；本项目只做索引与下载辅助，不包含任何驱动二进制。
下载前请确认用途合法，并遵守厂商的使用条款。

## License

[MIT](LICENSE) © 2026 XiaoYangTech
