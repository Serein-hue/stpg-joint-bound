# 论文主稿与协作约定

写作大纲、阅读资料和补充材料入口集中在[论文写作区](writing/)。

2026-12-02，家腾确认以现有12月1日稿为论文起始主稿。接手同学尚未另起写作版本，后续共同在此稿上修改。

- `main.tex` / `main.pdf`：正文与当前可读PDF。
- `appendix.tex` / `appendix.pdf`：证明、模型边界及实验协议的附录。
- `references.bib`：双方共同维护的文献库。
- `figures/`：本稿使用的三个图及预览。
- `data/toy.path`：合法小例路径文件。
- `aaai2027.sty`、`aaai2027.bst`：沿用现有稿模板文件，保留其原声明。

起始文件逐字复制自`research/icaps-2027/submission-20261201/`，旧审阅版本保留供追溯。新仓库启用后，以此paper目录的主分支为准；日常修改可用分支/PR合并。Overleaf作为同一主稿的同步副本，注明来源提交号，不独立维护另一份主版本。

当前正文包含12月1日及之前已归档实验。12月2日统一四配置及补实验尚需取回、独立复算并与图表对齐后更新，不能把服务器初步汇总直接覆盖正文历史批次。

在此目录编译：

```sh
pdflatex -interaction=nonstopmode -halt-on-error main.tex
bibtex main
pdflatex -interaction=nonstopmode -halt-on-error main.tex
pdflatex -interaction=nonstopmode -halt-on-error main.tex
pdflatex -interaction=nonstopmode -halt-on-error appendix.tex
```

需安装含算法、数学、natbib等现有稿所用宏包的LaTeX环境。正文、附录与图表修改后刷新相应PDF再共享；引用已有实验时保留对应批次和配置。新稿仍为研究工作稿，投稿前需导师和作者共同审阅。
