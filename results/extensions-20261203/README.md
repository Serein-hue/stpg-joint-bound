# 12月3日新增地图四配置记录

本目录提供两批完整小文件，原始日志、输入与返回图通过Release附件提供。论文实验安排见[交接入口](../../docs/实验数据交接_20261203.md)和[表图说明](../../docs/实验安排与表图说明_20261203.md)。

| 批次 | 输入 | 配置与重复 | 总运行数 |
|---|---:|---|---:|
| two-map |den520d36＋新Warehouse36|reference/pair/strong/joint各两轮|576|
| room |room-64-64-8共34|同上|272|

每轮16秒完整墙时、8GiB，同输入固定CPU，配置轮换、第二轮反向。成功要求限时最优并验图，解出输入要求两轮均成功。全部均时包含超时，未成功运行按16秒计入。固定1-robust PBS、原求解二进制和认证回退未改变。

## 可直接使用的数据

- [论文三组四配置CSV](paper-main-tables.csv)共12行，保留批次身份。原288的完整分地图表见[原主表](../unified-20261202/table.csv)。
- [two-map整表](two-map/table.csv)同时保留新增Warehouse；[Room整表](room/table.csv)。正文按已确认方案重点展示288、den520d、Room，探索记录仍归档。
- 每个批次的search/trials.jsonl是逐次记录，search/protocol.json是配置与有效输入，search/input-legality.json是统一初始验图。
- data/manifest.json记录输入、路径、种子、来源哈希与准备结果。selection.json固定选例，assets/sources.json固定公开地图包来源。
- [local-verification.json](local-verification.json)保存仓库导出后的独立复算及附件成员核验。文本中的服务器主目录改为占位符，几何、数值和状态保留。导出文件字节哈希与服务器原件可能不同，附件manifest记录导出字节的实际哈希。

## 已得到什么

| 地图 | 原IGSES | Pair | 预算强成对 | 联合 |
|---|---|---|---|---|
| den520d |31/36，3.096秒|33/36，2.598秒|31/36，3.635秒|34/36，1.886秒|
| Room |29/34，2.919秒|30/34，2.372秒|26/34，5.646秒|32/34，1.554秒|
| 新Warehouse |36/36，0.381秒|36/36，0.383秒|36/36，0.810秒|36/36，0.385秒|

相对同代码Pair，den520d多解1例、Room多解2例，无Pair独有成功输入；新增Warehouse四版全解。均时差包含减少超时贡献。两批是在前批反馈后分阶段新增，不能称整个扩展测试为预先完全盲选。选择依据和规模见原始协议。

Room原定36例，场景1、20机器人、概率0.002的生成日志为`no delay happens`，程序返回100。因此该组合两个计划快照未纳入，实际34例，未补换。对应日志在附件room/data中。这是延迟输入准备状态，不能记成某个求解方法失败。

## 无需求解器的复算

在仓库根执行，使用Python标准库。

```sh
python scripts/recompute_extensions.py
python scripts/recompute_extensions.py --archive /path/to/stpg-extension-evidence-20261203.tar.gz
```

第一条核对全部848条记录、运行键、二进制身份、保存的验图标记、成功代价及表格。第二条另外核对完整归档和4,081个成员的SHA256。此入口不运行求解器，也不独立遍历每份返回图。

## 原始附件

[下载Release附件](https://github.com/Serein-hue/stpg-joint-bound/releases/tag/evidence-20261203)

`stpg-extension-evidence-20261203.tar.gz`，118,255,272字节，SHA256为`6a0eeab256255f742eaf11dbf39a591892b36e971beef698d5b187299d0fec78`。元数据见[archive.json](archive.json)。

包含两批的原始执行日志、每次记录、返回图、参考图、地图及场景ZIP、合法路径、延迟输入、准备失败日志、实际运行脚本与协议。目录根为two-map/与room/。服务器主目录在文本中替换为`<SERVER_HOME>`，不是投稿匿名材料的最终审核。

下载后验证哈希，再用常规归档工具解压到独立目录。不要覆盖写作文件。返回图在各批search/trials，参考图在search/references。独立图结构核查可采用code/reproduction-v1/validate_graph.py，将其q设为对应references目录，再调用validate(返回图路径, case_id, cost)。本次提交报告的是服务器验图与本地记录/哈希复算，未声称全部新增图已在本地逐图重验。

## 运行来源与重跑边界

[实际队列脚本快照](../../scripts/extension-runtime-20261203/README.md)保留生成参数、种子、调用入口和配置。原方法构建入口仍见[复现说明](../../docs/reproduction.md)。快照依赖历史服务器目录，移植需映射路径；不把快照当作任意电脑开箱即用的程序。没有必要为读取本次结果重新运行求解器。
