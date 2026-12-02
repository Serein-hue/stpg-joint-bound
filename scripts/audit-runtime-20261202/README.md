# 本轮实际服务器执行脚本

此目录是脱敏后的运行来源记录，保留真实脚本及GSES runner，供核对配置和执行顺序。`<RESEARCH_ROOT>`等是路径占位符；这些脚本依赖历史服务器目录结构，不是克隆后直接执行的通用入口。

- `campaign.py`：首版队列，包含临界重复及外部GSES比较。首轮PBS默认SIPP不支持kRobust=1，准备失败，日志仍保留。
- `campaign_revision2.py`：将路径生成改为作者支持的 `--kRobust 1 --sipp 0`。
- `finish_queue.py`：已有外部对照继续运行，同时准备修正路径，然后运行newmaps-r2并归档。没有重跑已成功的外部批次。
- `collect.py`：服务器计数、代价、保存验图状态及脱敏归档。
- `gses-build/gses_runner.cpp`：作者GBS配置的runner。确切构建命令及源版本见results/audit-20261202/gses-build/metadata.json。

只复算结果不需要服务器：下载Release附件后，运行 `python scripts/import_audit_package.py /path/to/experiment-audit-20261202.tar.gz`，核查归档SHA256及4309个成员分发哈希，导入小文件并重新计算三批表格。脚本仅写results/audit-20261202与本目录，不改paper。

原始日志、输入、完整返回图及路径检查记录均在附件中。完整源依赖还需结合code/reproduction-v1及其上游固定提交；不能把本目录单独说成完整独立构建包。
