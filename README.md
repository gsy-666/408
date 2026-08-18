# 408 公益真题墙（公开目录版）

这是一个用 Scrapling 抓取公开目录、再在本地复刻“考点目录 + 年份真题墙”交互的非商业演示。

项目刻意遵守目标站点的产品权限边界：匿名用户可以浏览真题墙索引，但点击题目时，原站会要求登录并通过邀请码开通题库。因此爬虫只请求公开分组、考点树和真题墙三个接口，**不会调用单题接口，也不抓取选项、答案、解析、笔记或用户数据**。

## 快速运行

PowerShell：

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python scraper.py
.venv\Scripts\python -m http.server 8000 -d app
```

浏览器访问 <http://localhost:8000>。

本项目的普通 HTTP 抓取不依赖浏览器内核。如果以后确实需要抓取你有权访问的 JavaScript 页面，再执行：

```powershell
.venv\Scripts\scrapling install --force
```

## 爬虫行为

`scraper.py` 默认执行 4 次请求：

1. 检查 `/robots.txt`；目标站当前返回 404，即未提供规则文件。
2. 获取公开题库分组。
3. 获取公开考点树。
4. 获取公开真题墙索引。

请求之间默认间隔 1.25 秒，最低限制为 0.5 秒。输出写入 `app/data/catalog.json`。

为避免未经确认的第三方题目内容被误提交，仓库默认忽略这个抓取结果文件；它只应在本地或获得授权后生成和使用。

可选参数：

```powershell
.venv\Scripts\python scraper.py --delay 2 --output app\data\catalog.json
```

代码中有端点白名单，并显式拒绝 `/zhenti/front/timu` 单题接口，避免因为后端接口裸露而绕过前端的登录/邀请码检查。

## 数据范围与公开部署

生成的数据包含年份、题号、考点路径、难度、分值和公开题干预览。题目正文、答案和解析可能涉及第三方内容权利；“公益”本身不自动等于获得复制或再发布许可。

如果你要正式上线：

- 先取得题目内容和解析的书面授权，或使用你自己编写/明确允许再分发的数据。
- 更换站名、视觉和说明，避免造成与原站有关联或官方授权的误解。
- 保留来源、许可和更新日期，并提供纠错及下架渠道。
- 部署前重新检查目标站的服务条款和 `robots.txt`。

当前前端只读取 `catalog.json`，因此可以安全地把它替换成你拥有权利的同结构数据源。
