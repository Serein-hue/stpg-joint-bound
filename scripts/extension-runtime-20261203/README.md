# 新增地图运行脚本快照

two-map与room各保留run_extension.py、fetch_assets.py、协议与选图依据.md。它们是本次实际服务器队列的源码快照，分别产生576和272条正式记录。原脚本的依赖入口位于历史实验目录，使用Path.home()/icaps-research定位。用户机器需要按已有环境映射依赖，不自动创建这些目录或重新运行实验。

生成使用固定作者1-robust PBS、--kRobust 1 --sipp 0，沿用固定seeded-generate。原二进制哈希和配置以results/extensions-20261203各批search/protocol.json为准，PBS及生成器哈希见selection.json。

运行调用复用scripts/audit-runtime-20261202/campaign_revision2.py及其依赖unified.py、auto_supplement.py。历史脚本的绝对路径/占位符需据实际环境映射。求解器、强成对求值实现与干净构建说明见docs/reproduction.md。完整归档同时保留实际执行文件。

SSH部署、密码读取及个人环境连接助手不在研究交接中发布，仓库与附件不含密码或令牌。只复算结果请用scripts/recompute_extensions.py，无需服务器。
