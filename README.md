# 化工-农药全产业链投研跟踪系统 · V3（全自动采集版）

本工程采用 **纯静态前端 + 独立 JSON 数据库 + GitHub Actions 定时爬虫 + Vercel 自动托管** 架构，零服务器运维成本，所有数据均严格遵循“公开可溯源、缺口如实留白、严禁插值估算”的审计规则。

## 目录结构
- `index.html`：全产业链投研看板前端（支持产业链传导高亮、EPS弹性测算、最新公告追踪、手动增补报价与备份）
- `agrochem_chain_data.json`：全产业链图谱、产能参数、价格序列与公告数据库
- `scripts/fetch_prices.py`：免费公开数据源采集脚本（巨潮资讯 CNINFO 公告 + 中农立华公开快讯）
- `requirements.txt`：Python 运行依赖
- `.github/workflows/update_data.yml`：每日定时采集与自动提交工作流

## 3 步免费上线部署指南
1. **上传至 GitHub**：在你的 GitHub 新建一个仓库（如 `agrochem-tracker`），将本压缩包解压后的全部文件（包含 `.github` 文件夹）上传至仓库根目录。
2. **开启写入权限**：进入仓库 `Settings` → `Actions` → `General` → `Workflow permissions`，勾选 **Read and write permissions** 并点击 Save。
3. **关联 Vercel 发布**：用 GitHub 账号登录 [Vercel](https://vercel.com)，导入该仓库并点击 Deploy 即可获得公网网址。

## 日常使用说明
- **全自动更新**：每天北京时间 18:30 自动采集最新公开公告与快讯并推送至仓库，Vercel 会自动同步更新网页；你也可以随时在 GitHub 仓库的 `Actions` 页面点击 `Run workflow` 立即执行一次。
- **手动增补数据**：对于百川盈孚等付费订阅源或券商研报数据，可直接在网页底部的「手动增补报价」表单中录入（来源必填），点击“导出最新 agrochem_chain_data.json”覆盖仓库文件即可。
# agrochem-tracker
