# 迁移参考包

这里保存从旧运行代码提取的原始片段和隔离诊断，供正式 cleanup 后迁移时使用。它不是新的 Python 包，也不是已经通过新产品验收的实现。

- [reference-pack.json](reference-pack.json)：14 个原始片段，带 source commit、路径、行号、原文件／片段 hash、复用等级和需要修正的内容。
- [diagnostics.json](diagnostics.json)：隔离执行既有函数得到的四项诊断及课程 CSV 的结构／hash 检查。没有启动应用、请求网络或读取供应商凭据。
- [架构与迁移讨论稿](../architecture-and-migration.md)：目标职责、部署边界、逐类迁移和最终 cleanup 顺序。

`adapt` 表示需要参数化、解耦并验证；`pattern_only` 表示仅沿用思路；`historical_experiment` 表示保留研究参考，不自动选为新模型。没有 `copy_to_production_unchanged` 类别。

源片段有旧框架依赖、闭包变量或待修正的假设，不能直接 `exec` 整包。实现时按明确输入／输出重建纯函数，使用边界样例验证，再接入服务层。原始代码版权以仓库根 LICENSE 为准；课程数据和外部资料的来源应另行保留。
