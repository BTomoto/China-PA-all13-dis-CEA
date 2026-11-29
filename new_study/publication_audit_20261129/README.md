# 中国成年人身体活动不足与13种疾病的负担和政策收益

## 审核入口

本次提交归档截至2026年11月29日给合作者的版本。中国大陆20岁及以上人群，2025—2030年，使用更新的高血压与抑郁风险参数。请从 [独立审核提示词](review/AUDIT_PROMPT_ZH.md) 和 [原始评审意见](review/JSHS_decision_2026-11-11.txt) 开始。审稿信是作者提供的英文文本。前次归档位于同一仓库的 [review_audit_20261126](../review_audit_20261126/)，父提交 a9bfd46a3650fe31eaa4f4ae246717c3480b3aeb。

| 目录 | 内容与用途 |
|---|---|
| [results](results/) | 合作者收到的三份原版Word（综合结果、解释、方法）及29张表的综合Excel。主结果、方法和附表以这里的版本为准。 |
| [replication](replication/) | 建立当前负担比较底稿、Santos全病风险对照、两病风险更新、13病综合分析的原始Python脚本，运行依赖、独立目录复算入口和校验记录。 |
| [replication/inputs.zip](replication/inputs.zip) | 可直接驱动复算的分层输入、中间系数、情景路径、费用、劳动和风险替换交接材料。 |
| [provenance/upstream.zip](provenance/upstream.zip) | 分阶段分析源代码、工作簿、上游派生数据、分层人口与监测输入、替换前后风险表。历史工作簿用于追溯，旧表中未经新版RR更新的数字不进入新结果。 |
| [provenance/inventory.tsv](provenance/inventory.tsv) | 两个ZIP中各文件的相对路径、大小与SHA256。 |
| [review](review/) | 原评审意见与面向新Work的完整投稿前审核任务。 |

## 复现

在本目录下，先运行 `sha256sum -c SHA256SUMS`。已验证 Linux、Python 3.12.14，使用Noto Sans CJK字体（原脚本读取 `/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc`）。安装相应字体及依赖后执行：

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -r replication/requirements.txt
python replication/reproduce.py rerun
```

目标目录须为新目录。程序按顺序读取冻结的聚合数据，重建工作簿、RR替换与图，再重建3份Word和29表Excel。它逐表按形状、文字及数值比较Excel，并比较Word正文、页眉和页脚的XML及嵌入图像。原交付文件位于results/，运行输出位于rerun/。Excel数字比较容差为相对1e-10、绝对1e-8。图像字节对字体与绘图库版本敏感。

复算从阶段性分层数据及预后、费用、就业等派生输入开始。provenance保存各阶段追溯材料，但没有宣称从原始全国调查个体数据或全部GBD原始导出重新建立所有系数。未经转存的原始GBD ZIP、第三方论文全文及附录分别沿用原数据路径、论文DOI和出版物；出处见综合表和方法稿。当前版本以21.9661%作为2025年建模起点。23.6441%与三病种2050年数出自另一版本。痴呆RR 1.40与长期对照1.01、疾病死亡差重叠、费用覆盖、劳动估值与GDP指标的差异，均请独立评价。
