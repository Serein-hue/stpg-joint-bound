# 第 6.3 节交接 · 原 288 例根节点精确模型对照

**论文采用此批替换旧 48 例根节点图及其 33/37 表述。** 主表、组件消融、调用方式与求值时点消融各自沿用原批次。[逐例绘图数据](roots.csv) · [服务器原始记录](trials.jsonl) · [方向数据](profiles.tar.gz) · [协议与源码哈希](protocol.json)

## 可以写进正文的结论

在原主测试每个输入的初始搜索节点上，两种模型读取同一份整数方向影响数据。即使把指定成对和模型求到最优，联合模型仍在 253/288 个根节点（87.85%）给出严格更紧的额外下界，其余 35 个同值。全部根节点的增量差中位数为 3.5 个目标时间单位。这个比较排除了贪心匹配近似对本次差异的解释。

|地图|可比|HJ > HP|HJ = HP|HJ < HP|
|---|---:|---:|---:|---:|
|Paris|72|68|4|0|
|lak303d|72|59|13|0|
|Random|72|65|7|0|
|Warehouse|72|61|11|0|
|合计|288|253|35|0|

**英文建议**

We solved the specified pairwise-sum and joint models to optimality on identical integer profiles at the roots of all 288 benchmark inputs. The joint bound was strictly tighter at 253 roots (87.85%) and equal at the remaining 35. Thus, even exact optimization of the pairwise-sum model left a gap on all four maps. Among the 240 roots that passed the online certification check, 209 also exhibited a strict gap in this offline comparison.

## 如何解释与放置

- 第 6.3 节先回答“消除成对求解近似后，模型差异还在吗”。用 roots.csv 中 HP、HJ 画散点并加等值线，重合点可按频数标大小。坐标用额外下界，不加两边相同的基础代价 C0。gap = HJ − HP。图注写清 offline exact root bounds，分地图数字可放补充材料。
- 另一个问题是“搜索是否实际获益”。引用[同代码搜索对照](../unified-20261202/)的 Pair greedy 204/288 与 Joint 210/288。离线精确成对、在线贪心、在线预算强成对是三个不同口径。253 个严格差距不代表新增解出 253 例，也不说明每例均加速。某个界能否改变剪枝还取决于当前可行上界、在线求值和后续搜索。
- Paris 有 68 个严格差距，而同代码两配置各解出 46/72。48 个未通过在线认证的根均在 Paris，key domain 与 edge encoding domain 各 24 个。离线诊断独立采集方向数据，未放宽在线剪枝。未通过的 48 个根中 44 个严格、4 个相等。通过的 240 个中 209 个严格（87.08%）、31 个相等。该分层说明差距在通过检查的子集也存在，不能由此单独判定 Paris 的运行时间成因。
- 理论只比较本文定义的成对和模型与联合模型。普遍支配关系由证明给出。实验提供差距出现频率，不能外推到任意成对表示、所有搜索节点或未见地图。

## 复核与来源

[主清单](../../benchmarks/main-288/manifest.json)每个输入取一个根，含旧 48 例开发子集。先复现[旧批](../historical-supplement/root-profiles/summary.json)的 37 对可比值，全部一致后采集余下 251 例。旧批未取得的 11 个根此次全部取得。不合并分母。采集在进入 OPEN 前完成，限时 16 秒；两模型分别给 HiGHS 2 秒求解时限，全部报告最优。这个时限独立于完整搜索墙时和在线强成对预算。

在本目录运行以下命令。第一条仅依赖 Python 标准库，核对清单、逐例输入哈希字段、方向文件 SHA-256、模型状态、旧值与汇总，并导出 roots.csv。第二条另需 NumPy、SciPy（本次本地复核使用 SciPy 1.10.1），从归档方向数据重新求解 576 个模型并逐值比较。本地复算全部一致。

```sh
python recompute.py
python recompute.py --solve
```

[服务器采集程序](capture_root.h)、[批处理源码](run_roots.py)和[求解器](strong_pair.py)保留原版本。重新采集需要原服务器的作者代码构建目录和输入目录。复算已归档模型值无需这些目录。模型求解状态与时间详见 trials.jsonl，model_seconds 包含两模型处理时间，不与成对子计时相加。
