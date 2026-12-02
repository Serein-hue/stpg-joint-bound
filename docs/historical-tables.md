# 实验总表：每一小表分别比较

日期：2026-11-29。各表来自不同批次，不横向拼成同次运行。每次16秒；解出数要求该输入所有重复均最优且验图，未解运行按16秒计入平均墙时。A/B/C各两轮，D两轮，E三轮，F五轮。

**配置关键点：A和F的完整方法为coupling，B/D/E的联合版为eligible。C专门比较调用策略。**

## A. Original complete-system comparison

|配置|全部重复均解出|封顶平均墙时/秒|
|---|---:|---:|
|Reference IGSES|190/288|6.7376|
|Full method (coupling)|215/288|5.2073|

## B. Same-code lower-bound comparison

|配置|全部重复均解出|封顶平均墙时/秒|
|---|---:|---:|
|Same-code pair greedy|208/288|5.7181|
|Joint (eligible)|215/288|5.2108|

## C. Strict invocation-policy ablation

|配置|全部重复均解出|封顶平均墙时/秒|
|---|---:|---:|
|Never invoke|187/288|6.9466|
|Invoke when eligible|211/288|5.3853|
|Invoke every fourth eligible node|204/288|6.0889|
|Invoke by coupling|211/288|5.4063|

## D. Budgeted strong-pair developer comparison

|配置|全部重复均解出|封顶平均墙时/秒|
|---|---:|---:|
|Same-code pair greedy|32/48|6.7365|
|Budgeted pair MILP|27/48|8.7621|
|Joint (eligible)|32/48|6.3665|

## E. New-map validation (42 valid inputs)

|配置|全部重复均解出|封顶平均墙时/秒|
|---|---:|---:|
|Reference IGSES|18/42|9.5640|
|Same-code pair greedy|19/42|9.2026|
|Joint (eligible)|19/42|8.9840|

## F. Cutoff-subset stability

|配置|全部重复均解出|封顶平均墙时/秒|
|---|---:|---:|
|Reference IGSES|1/8|15.8410|
|Original full method (coupling)|4/8|12.2203|

## 必须随表保留的说明

- E原计划48输入，6个原始TPG有环；全48统一核查后按相同规则登记无效，未补换。合法性修订在运行开始后发现，需披露。
- F仅为按原记录12—16秒规则选择的8个临界输入，不代表总体成功率。
- D强成对为通用MILP的预算实现；20ms只限求解器，初始化、建模等计入进程成本，超时回退。
- 主系统A的平均墙时降幅约22.7%，不代表每个输入都快22.7%。B的对应降幅约8.87%。
- 本文件是写作素材，不代表老师已确认最终主配置或重新执行了求解器。
