<div align="center">

# ✦ 星笺 · Starlit

**把说不出口的话，写成一整片会发光的星河。**

> *Some words are too shy to be spoken. So we give them a sky.*

[![License: MIT](https://img.shields.io/badge/License-MIT-e9c98f.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.9%2B-2a1c4d.svg)](https://python.org)
[![Flask](https://img.shields.io/badge/Flask-3.x-f8f1e8.svg)](https://flask.palletsprojects.com/)

</div>

---

有些话，打字太轻，开口太重。

于是我们做了 **星笺**：一个免费的、开源的小平台。你挑一片喜欢的星光，
放上你们的照片，写下那些当面说不出口的句子，它就会把这些拼成**一封只属于你们的信**，
再给这封信一个可以发到任何地方的链接。

不必会写代码，不必注册邮箱，不必付一分钱。
选特效 → 上传照片 → 导出分享，三步之后，那片星光就替你开口了。

---

## ✧ 它长什么样

- **一扇神秘的门**：内测期访问首页需要一句暗号，门后是深紫雪夜与金色星环。
- **205 片星光**：圣诞树、爱心、烟花、3D 照片墙、生日蛋糕、文字表白……每一个都能实时点开看动效，
  并且会告诉你「建议准备几张照片 + 一句什么样的话」。
- **一封会翻页的信**：你选的每个特效成为一页，照片以拍立得的姿态浮在星光里，
  想说的话逐字浮现；最后所有照片铺成长廊，所有句子汇成一封手写信。
- **四种夜色**：极光紫、玫瑰、初雪、银河，随你挑那一晚的天色。
- **一首不需要文件的八音盒**：用 Web Audio 现场生成，轻轻一点就有旋律。
- **手机竖屏与电脑大屏**：同一封信，两种看法。手机是第一次拆开礼物，电脑是以后一起回看。

<div align="center">

```
   选 择 特 效   ───────   上 传 照 片   ───────   导 出 分 享
   挑一片星光        放上你们的日子        让它去到 TA 手里
```

</div>

---

## ✧ 三步，写完一封信

**01 · 选择特效**
浏览编号特效库，点开看动效，可以只选一个，也可以把最多 8 个串成一整封信。
每张卡片都会写明：建议几张照片、写一句什么样的话。

**02 · 上传照片**
给自己取一个名字（昵称 + 密码，完全自定义，**不用邮箱、不用手机、不验证任何东西**），
填好标题、写给谁、落款，拖进照片，写下每一页的话。
写不出来？点一下「✦ 帮我写得更好一点」，会得到温柔 / 诗意 / 直白三个版本，点一下就能采用。

**03 · 导出分享**
先实时预览（可切换手机 / 电脑视图），再看一眼星光赞助位，
这封信就免费发布，并生成一个专属链接。复制链接发给 TA，故事就开始了。

---

## ✧ 快速开始

```bash
git clone https://github.com/bimianwangzhe/starlit.git
cd starlit
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
# 打开 http://127.0.0.1:8130/  ，默认暗号 Aa123456
```

生产环境：

```bash
pip install gunicorn
gunicorn -w 4 -b 127.0.0.1:8130 --timeout 120 app:app
```

再用 nginx 反代 `127.0.0.1:8130` 并开启 HTTPS，示例见
[`scripts/nginx.conf.example`](scripts/nginx.conf.example) 与
[`scripts/starlit.service`](scripts/starlit.service)。

> 数据全部落在 `data/`（SQLite + 上传的照片），已加入 `.gitignore`。
> 备份时只要打包 `data/` 与 `fx/` 即可。

---

## ✧ 配置

所有配置都是环境变量，前缀 `STARLIT_`。复制 `.env.example` 后按需修改。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `STARLIT_GATE_PASSWORD` | `Aa123456` | 内测门限暗号 |
| `STARLIT_GATE_SHARE` | `1` | 设 `0` 则分享链接无需暗号即可打开（正式开放时建议） |
| `STARLIT_SECRET_KEY` | 自动生成 | 会话签名密钥，`data/secret.key` 持久化 |
| `STARLIT_AI_ENDPOINT` | OpenAI 兼容端点 | 任意 OpenAI 格式 `/chat/completions` |
| `STARLIT_AI_KEY` | 空 | 留空则使用内置「星笺润色引擎」，零成本、零依赖 |
| `STARLIT_AI_MODEL` | `gpt-4o-mini` | 模型名 |
| `STARLIT_AD_MODE` | `sponsor` | `sponsor` / `adsense` / `custom` / `none` |
| `STARLIT_SPONSOR_*` | — | 赞助位标题、描述、图片、跳转链接 |
| `STARLIT_ADSENSE_CLIENT` / `STARLIT_ADSENSE_SLOT` | 空 | AdSense 参数 |
| `STARLIT_CUSTOM_AD_HTML` | 空 | 任意广告联盟的 HTML 代码 |
| `STARLIT_MAX_WORKS` | `5` | 每人最多保存几封信 |
| `STARLIT_MAX_PHOTOS` | `12` | 每封最多几张照片 |
| `STARLIT_MAX_PHOTO_MB` | `8` | 单张照片上限 |
| `STARLIT_QUOTA_MB` | `60` | 每人存储配额 |
| `STARLIT_BRAND` | `星笺` | 站点名 |

**AI 润色**是可选的。没配 key 时，内置的润色引擎会把用户朴素的话改写成三种风格，
完全离线、开箱即用；配了 key 就自动切换成任意 OpenAI 兼容大模型（也支持自建 / 中转端点）。

---

## ✧ 关于「不付费」这件事

我们想让每一封信都免费。但免费的代价是服务器要替所有人扛下照片、流量和带宽。
星笺的答案是：**让用户看一眼广告，替这一页星光买单。**

平台内置三个广告位：

1. **发布前的一次驻足** —— 生成预览之后、发布按钮亮起之前，有一小段温柔的等待与一个赞助位。
   用户不掏钱，只付出几秒注意力，就能免费发布。
2. **信末的一行微光** —— 作品页最末尾一个不打扰阅读的广告位，随每一次打开持续产生曝光。
3. **可配置的广告模式**：
   - `sponsor`：**最现实的第一笔收入**。把这块位置直接卖给一个花店、咖啡馆、摄影工作室，
     或者放上自己的收款码 / 赞助页，钱直接进你手里，不需要任何平台审核。
   - `adsense`：接 Google AdSense，填 client / slot 即可自动插入。
   - `custom`：贴任意广告联盟的代码，或任何你想展示的 HTML。
   - `none`：纯净模式，今晚的星光纯粹送人。

> 说实话：广告收入不会凭空出现，它需要流量，也需要广告平台的审核
> （国内个人站接 AdSense 通常还要备案）。**最稳妥的路径是先用 `sponsor` 卖一个赞助位，
> 等有了稳定访问量再换联盟广告。** 星笺能做的是把位置、时机和配置都铺好，
> 让「免费」不至于把你压垮。

### 为了避免服务器被压垮，还做了这些

| 风险 | 对策 |
| --- | --- |
| 批量注册刷账号 | 算术验证码（服务端判分）+ 同 IP 注册 / 登录限流 + 蜜罐字段 |
| 疯狂上传撑爆磁盘 | 文件头校验类型、单图 8MB、每封 12 张、每人 60MB 配额、每人 5 封上限 |
| 大模型调用被刷 | 润色接口每小时限流、输入截断、失败自动降级到本地引擎 |
| 大视频拖垮带宽 | `build_fx.py` 把 40–150MB 的原片压成 480p / 8 秒预览片，文件名不变 |
| 流量费 | 静态资源由 nginx 直接吐、带长期缓存；建议再套一层 Cloudflare 免费 CDN |
| 僵尸草稿 | 临时上传目录 2 小时自动清理；作品可随时删除 |

想更省的话：把 `fx/` 与 `data/media/` 挂到对象存储 / CDN，
把 `STARLIT_GATE_SHARE=0` 配合缓存头开放分享页，
并在 nginx 层加一层 `limit_req`。这些都写在部署示例的注释里。

---

## ✧ 它是什么做的

```
starlit/
├── app.py                    # Flask 单文件后端：门限 / 账号 / 防刷 / 上传 / AI / 广告 / 作品
├── static/
│   ├── index.html            # 平台主界面（三步向导）
│   ├── app.css               # 雪夜、星环、玻璃卡片、响应式
│   └── app.js                # 零框架交互逻辑
├── templates/
│   ├── gate.html             # 内测暗号门
│   └── work.html             # 生成的专属情书（分享出去的那一页）
├── fx/                       # 205 个特效及其依赖（由 build_fx.py 生成）
├── scripts/
│   ├── build_fx.py           # 素材整理 + 大视频压缩
│   ├── nginx.conf.example
│   └── starlit.service
├── data/                     # 运行时数据（不进版本库）
└── README.md
```

后端只有 **Flask + 标准库**：SQLite 存账号与作品，Werkzeug 做密码哈希，
`urllib` 调大模型，前端零框架零 CDN。没有 Redis、没有 Celery、没有 Docker Compose
—— 一台最便宜的轻量服务器就能跑起来。

**门限与分享**：默认全站（含分享页）都要暗号，适合内测；正式开放时把
`STARLIT_GATE_SHARE=0` 即可让链接直接打开，而后台与注册仍在门内。

---

## ✧ 特效素材

`fx/` 里的网页特效来自公开收集的示例，版权归各自作者所有，本仓库仅作索引与学习之用。
生成后保持原始相对路径，因此特效 HTML 里的图片、音乐、视频引用都能直接使用。
若你有自己的素材，改 `scripts/build_fx.py` 里的 `ROOTS` 与 `STARLIT_EFFECTS_JSON` 重跑即可；
`effects.json` 的每个条目会自动附带「建议提供哪些内容」的提示。

---

## ✧ 常见问题

**Q：为什么不要邮箱和手机？**
因为写情书不该先交出隐私。昵称与密码自己定，服务端只存哈希。

**Q：分享出去的链接会被别人看到吗？**
分享链接是 12 位随机串，不可枚举；内测期默认还要暗号。想彻底公开就设 `STARLIT_GATE_SHARE=0`。

**Q：能不能接自己的大模型？**
可以，`STARLIT_AI_ENDPOINT` 指向任何 OpenAI 兼容端点即可；留空则完全离线。

**Q：能商用吗？**
MIT 协议，随便用、随便改。广告位与配额参数都可以按你的场景调。

---

## ✧ 最后

我们总以为，浪漫需要很贵的代价。
可其实它只需要：几张舍不得删的照片，一句改了又改的话，
和一个愿意替你把星光点亮的小地方。

**愿所有说不出口的话，都有一片愿意替它发光的星空。** ✦

<div align="center">

MIT © Starlit Contributors · 用一整夜的星光写成

</div>
