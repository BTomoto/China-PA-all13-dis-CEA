# 中国成年人身体活动不足研究的结果、评审来信与审计

2026年11月26日归档。最近一次计算为中国20岁及以上人群2025—2030年的静态比较风险评估。仓内完整保存作者本轮上传的P15工作簿和提供的英文决定信文本。文件名采用英文便于跨系统读取，Word、Excel和阶段结果原内容均保留。

| 用途 | 文件 |
|---|---|
| 最新13病种工作簿，含高血压发病、逐年路径、等人数策略及图 | [P15_13_diseases.xlsx](current/P15_13_diseases.xlsx) |
| 编辑决定、审稿人1与审稿人2英文原文（作者本轮粘贴，未取得邮件头或EML） | [JSHS_decision_2026-11-11.txt](review/JSHS_decision_2026-11-11.txt) |
| 本次审计与投稿建议 | [JSHS_review_audit_zh.md](audit/JSHS_review_audit_zh.md) |
| 冻结结果、费用一致性诊断 | [result_register.csv](audit/result_register.csv) · [medical_coherence.csv](audit/medical_coherence.csv) |
| 前一轮分析清单、标杆论文与图表对照，采用调查暴露，早于高血压发病补算 | [analysis_benchmark_crosswalk_before_HTN.docx](reports/analysis_benchmark_crosswalk_before_HTN.docx) |
| 原样保留的论文正文、技术附录、综合报告、投入上限报告与各阶段结果 | [reports/history](reports/history) |
| 年度病种基础明细，包含两版暴露；高血压发病追加列以最新工作簿为准 | [disease_year_strategy.csv](current/disease_year_strategy.csv) |
| 最新工作簿的运行脚本、所需派生输入和比对表 | [current_calculation.zip](replication/current_calculation.zip) |

## 如何读取不同报告

本轮主表使用公开调查分层暴露和新增的高血压新发近似。P15普遍渐进六年避免发病184.08万起，其中其余12病种161.06万起。部分历史正文和技术附录采用旧22层暴露，报告12病种172.55万起。三者在暴露或病种数量上不同，历史文件用于对照。原审稿信中的十年CEA数值仅在相应历史背景下解释。投稿前从当前统一结果登记另行生成文章各部分。

## 恢复与复算

1. 取得本目录后，使用Python 3、pandas、numpy、openpyxl和XlsxWriter。将复算包解压到一个空目录，在该目录运行 `python verify_policy_nov.py` 即可重建8页工作簿。归档时已从空目录执行，975行逐单元格对照原附件，数值按浮点容差核对。XLSX容器生成时间可引起整文件字节差异。
2. 在本归档目录运行 `python audit/check_review.py` 可从原工作簿与年度明细再生成两张审计CSV。此程序对13病种合计、年度及策略人数、七癌计价和高血压空值作一致性核验。
3. 在本归档目录运行 `sha256sum -c SHA256SUMS` 验证内容文件。清单不列入自身。此存档基于Round 8提交 `cfdffbbf15b2efac090efdff121a67536f2b1f23` 建立独立分支。
