# technews

每天北京时间 **11:00**，通过 GitHub Actions 抓取最近 26 小时的科技新闻，并由 Server酱推送到企业微信。

## 推送内容

每类最多 5 条，共 25 条；按发布时间、关键词重要度和信源多样性排序：

- AI 新模型与研究：OpenAI、Google DeepMind、Google AI、Qwen、Hugging Face、Mistral、TechCrunch
- 算力与硬件：NVIDIA、TechCrunch、Tom's Hardware、CNBC、Ars Technica
- 全球科技政策：欧盟、美国贸易代表办公室、英国政府、美国联邦公报，以及美、中、欧、英、日、印分地区新闻检索；硬件和 AI 新闻中的明显政策事件也会交叉收录
- 科技公司股价：Nasdaq 行情与新闻；最近收盘价涨跌幅绝对值达到 **3%** 时列入异动
- 前沿科学：Nature、Science、ScienceDaily、Phys.org、arXiv（明确标注预印本）

## 配置

1. 将本项目的 `.github/workflows/daily-tech-news.yml`、`.github/scripts/` 和 `.gitignore` 提交到 GitHub 仓库。
2. 在仓库 **Settings → Secrets and variables → Actions → New repository secret** 添加：
   - Name：`SERVERCHAN_SENDKEY`
   - Secret：你的 [Server酱 SendKey](https://sct.ftqq.com/sendkey/)
3. 在 Server酱控制台添加并启用**企业微信应用消息**通道，确认企业微信应用的可见范围包含你。
4. 在仓库 **Actions** 中手动运行一次工作流验证。建议首次勾选“只生成报告，不发送消息”，确认内容后再正式发送。

SendKey 只从 GitHub Secret 读取，不写入源码和日志。免费版每天最多 5 条消息；本工作流每次运行只合并发送 1 条。

## 本地预览

```bash
python -m pip install -r .github/scripts/requirements.txt
python .github/scripts/daily_tech_news.py --dry-run --hours 26 --limit 5
```

报告输出到 `technews-report.md`，不会调用 Server酱。也可调整 `--hours`（1–168）和每类条数 `--limit`（1–10）。

## 可靠性说明

- GitHub 定时任务使用 UTC，`0 3 * * *` 对应北京时间 11:00；高峰期可能延迟数分钟。
- 单个信源或股票接口失败会自动跳过，不阻断其他内容；所有新闻源失败时任务报错，不发送空晨报。
- 无新增符合条件的条目时仍发送摘要，方便确认任务正常运行。
- 内容为原始标题与 RSS 摘要，不做 AI 改写；政策与股价判断请以原文和交易所信息为准。
- 每天运行会生成一份保留 7 天的 Actions Artifact，便于排查漏报。
