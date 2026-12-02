# 复算、构建和验图

## 无需运行求解器的复算

```sh
python3 scripts/summarize_unified.py results/unified-20261202
cd code/reproduction-v1
python3 replay.py archive
```

前者重算最新2304次记录的主表、分地图和配对得失；后者核对历史4032次归档及原包哈希。当前结果与历史包分别保留，勿修改原包文件后期待其原哈希通过。

## 历史完整复现

code/reproduction-v1/README.md包含Linux下上游固定提交获取、Boost依赖、输入下载/校验、构建、运行及验图。包内代码、命令和验证为既有实际入口。

## 当前求值实现

scripts/solver.py提供Linux下参数化入口，避免硬编码服务器个人目录。需C++17、固定STPG上游与Boost 1.85.0、带共享开发库的Python；强成对还需与嵌入Python匹配的SciPy/HiGHS。

```sh
python3 scripts/solver.py build --upstream /path/to/STPG --boost /path/to/boost_1_85_0 --python /path/to/python --output build/search
python3 scripts/solver.py run --binary build/search --mode joint --path /path/to/input.path --snapshot /path/to/snapshot.json --cpu 0 --output outputs/example
```

mode为pair/strong/joint。strong另传--python-home与--site，分别指定相同Python前缀及SciPy所在site-packages；20ms只限MILP求解。每次运行默认16秒完整墙时、8GiB；选择实际可用CPU。该参数化包装器为移交新增，当前服务器原始构建已验证，但包装器未在全新机器独立重建验收，应先核对环境再用，不能声称已完整移植验收。

返回图在complete.json。独立验图采用code/reproduction-v1/validate_graph.py，需将其q设为对应references目录，再调用validate(returned_graph, case_id, reported_cost)。references和返回图在Release附件，与各阶段目录对应；验证固定边、合法方向、组一致性、无环和最长路代价。不要用“程序退出0”代替验图。

scripts/original-runtime是原服务器运行脚本的去标识快照，含占位路径，仅作配置追溯；实际测量配置见results各批protocol.json。原输入、程序和分发文件哈希分别保留，机器标识替换会改变字节哈希，但不改变数值、状态或图结构。
