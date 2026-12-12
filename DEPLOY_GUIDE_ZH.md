# 零基础部署与使用指南（アニイベ｜日本动漫/声优活动追踪 PWA）

本指南面向**完全没有编程基础**的同学，全程免费、无需购买云服务器、无需 Mac 电脑，跟着步骤点鼠标即可上线属于自己的日本动漫/声优/演唱会活动追踪 App，并实现 **iPhone 锁屏推送 + 本机 DSH 官方 QQ 机器人推送 + iPhone 原生日历自动提醒**。

---

## 第一步：创建 GitHub 仓库并上传代码

1. 打开 [GitHub](https://github.com/) 并登录（没有账号可直接免费注册）。
2. 点击页面右上角的 **`+`** → **`New repository`**。
3. 填写仓库信息：
   - **Repository name**：随便起个英文名，例如 `jp-anime-events`。
   - **可见性**：选择 **`Public`**（免费版 GitHub Pages 需要公开仓库；放心，您的机器人密钥和推送地址绝不会存放在代码里）。
   - 点击绿色按钮 **`Create repository`**。
4. 上传本项目文件夹（`jp-anime-events`）里的全部文件：
   - 最简单的方式：在新仓库页面点击 **`uploading an existing file`**，直接把 `jp-anime-events` 目录下的所有文件和子文件夹拖进浏览器（注意：不要拖入 `node_modules` 或 `.env` 文件），然后拉到底部点击 **`Commit changes`**。
   - 若本机有 GitHub Desktop，也可以直接用 GitHub Desktop 一键发布。

---

## 第二步：开启 GitHub Pages 与 GitHub Actions 自动运行

1. 在您的 GitHub 仓库页面，点击顶部菜单 **`Settings`**（设置）。
2. 左侧栏点击 **`Pages`**：
   - 在 **Build and deployment → Source** 下拉框中，选择 **`GitHub Actions`**（不要选 Deploy from a branch）。
3. 左侧栏点击 **`Actions` → `General`**：
   - 拉到页面最底部的 **Workflow permissions**，勾选 **`Read and write permissions`**，点击 **`Save`** 保存（这样定时任务才能自动保存「已推送记录」，防止重复刷屏）。
4. 手动触发第一次部署：
   - 点击仓库顶部菜单 **`Actions`** → 左侧选择 **`Update Anime Events & Deploy PWA`** → 点击右侧 **`Run workflow`** → 绿色 **`Run workflow`**。
   - 等待约 1～2 分钟，看到绿色对勾后，回到 **`Settings → Pages`** 顶部即可看到您的专属应用网址，形如：
     `https://你的用户名.github.io/jp-anime-events/`

> 以后每 **2 小时** GitHub 会自动在云端抓取最新日本活动、更新网页并触发推送，完全免运维！

---

## 第三步：配置主动消息推送（推荐双通道并行）

### 通道 1（强烈推荐・7×24 小时免开机）：Bark iPhone 锁屏推送

Bark 是完全免费的 iPhone 推送工具，无需电脑开机、无 IP 白名单限制，活动公布或开票前会直接弹到您的 iPhone 锁屏，点击通知即可直达购票页。

1. 在 iPhone App Store 搜索并免费下载 **`Bark`**。
2. 打开 Bark，允许通知权限，点击页面上的 **复制按钮**，您会得到一个类似下面格式的链接：
   `https://api.day.app/一串随机字符`
3. 回到您的 GitHub 仓库 → **`Settings`** → 左侧 **`Secrets and variables`** → **`Actions`**。
4. 点击右上角绿色按钮 **`New repository secret`**：
   - **Name** 填：`BARK_URL`
   - **Secret** 粘贴您刚复制的 Bark 链接
   - 点击 **`Add secret`** 完成！

---

### 通道 2：对接您电脑上的 DSH 官方 QQ 机器人

> **为什么需要在本机 DSH 侧拉取？**  
> 腾讯 QQ 开放平台对官方机器人主动发消息有严格的 **IP 白名单校验**，而 GitHub Actions 的服务器 IP 每次都在变化，无法加入白名单。因此在您的电脑上定时拉取公开的 `events.json` 再通过 DSH/QQ 机器人发送，是最稳妥且零成本的方案。

1. 在本机 `jp-anime-events` 文件夹中，找到 `config/dsh_qq_poller.example.env`，将其复制一份并重命名为 **`.env`** 放在 `jp-anime-events` 根目录（`.env` 已被自动忽略，不会上传到 GitHub）。
2. 用记事本打开 `.env`，填入您的配置：
   ```env
   # 改成您第二步获得的 GitHub Pages 网址 + /data/events.json
   EVENTS_JSON_URL=https://你的用户名.github.io/jp-anime-events/data/events.json

   # 如果您想直连 QQ 官方机器人 API（需在 QQ 开放平台配置白名单或沙箱）：
   QQ_BOT_APP_ID=您的AppID
   QQ_BOT_APP_SECRET=您的AppSecret
   QQ_BOT_TARGET_OPENID=您的单聊user_openid或群group_openid
   QQ_BOT_TARGET_TYPE=c2c
   QQ_BOT_SANDBOX=false

   # 或者如果您在 DSH 中启用了 Webhook / 信使桥接插件，直接填 Webhook 地址即可：
   DSH_WEBHOOK_URL=
   ```
   - *如何获取群或单聊 OpenID？* 在 QQ 里直接 `@机器人` 询问或查看 DSH 日志即可看到对应的 `openid`（注意不是普通 QQ 号或群号）。
   - *提示*：官方 QQ 机器人单聊需互为好友且未关闭「接收主动消息」；电脑关机期间 DSH 无法推送，但通道 1 的 Bark 仍会在云端准点送达。
3. **开启 Windows 自动定时拉取**：
   - 找到 `scripts/setup_dsh_windows_task.ps1`，右键点击 → **「使用 PowerShell 运行」**。
   - 看到绿色 `[成功]` 提示后，电脑开机期间每 1 小时会自动检查新活动和即将开票的活动，并去重推送给您的 QQ！
4. **进阶用法（直接让 DSH Agent 主动发 QQ）**：
   - 您也可以在 DSH 的定时任务中配置每小时执行：
     `python scripts/dsh_qq_poller.py --json-output`
   - 当输出的 `count > 0` 时，直接让 DSH 调用内置 `send_qq_message` 工具把 `notifications` 推送到您的 QQ 对话框。

---

## 第四步：如何修改后台推送的关注关键词（零基础操作）

您完全不需要手写代码！直接用手机就能改：

1. 在 iPhone 打开您的应用网页，切到底部 **`マイ推し`** 标签页。
2. 添加您想追的动画名、漫画名、声优、歌手（以及可选的常去地区）。
3. **自动同步（推荐）**：在「通知設定（ワンタップ同期）」中填入 GitHub Token（仅存于本机浏览器），开启自动同步后，每次修改推し关键词、爱心收藏或興味なし都会自动同步到云端 `config/watchlist.json`。
4. **手动同步（备用）**：展开手动同步区域，点击 **`GitHub通知用 watchlist.json をコピー`**，打开 GitHub 仓库的 `config/watchlist.json` 粘贴并提交即可。

> **想手动添加某场重点演唱会的精确先行时间？**  
> 同样在 GitHub 网页编辑 **`config/manual_events.json`** 即可，自动采集的数据会和您的手动活动完美合并。

---

## 第五步：iPhone 添加到主屏幕 & 订阅原生日历

### 1. 像原生 App 一样使用（添加到主屏幕）
1. 用 iPhone 自带的 **Safari** 浏览器打开您的 GitHub Pages 网址。
2. 点击底部中间的 **分享按钮（□ 带向上箭头）** → 往下滑选择 **「添加到主屏幕」** → 点击右上角 **「添加」**。
3. 桌面就会出现「アニイベ」图标，打开即为全屏原生体验，地铁断网时也能查看上次加载好的活动列表。
4. **分享给朋友**：直接把网页链接发给朋友即可，每个人的「マイ推し」关注列表和收藏都保存在各自手机本地，完全互不干扰。

### 2. 防止换机或清理缓存丢失本地关注
- 在 **`マイ推し`** 页面点击 **`バックアップコード`** 或 **`復元リンクをコピー`** 存到苹果备忘录里；换新手机时粘贴导入（或直接打开恢复链接）即可一秒还原。

### 3. 一键写入 iPhone 原生日历 & 月历视图查看
- **单个票务阶段注册**：点开任意活动卡片的「受付タイムライン」→ 点击某个阶段下的 **`この段階を登録 (.ics)`**，iPhone 会弹出原生日历导入窗口，默认内置 **受付開始前 1 天、1 小时、15 分钟** 三档提醒。
- **应用内月历视图**：切到底部 **`カレンダー`** 标签页，可按月直观查看当月全部活动、`お気に入り` 收藏与 `マイ推し` 活动的举办日与开票日程。
