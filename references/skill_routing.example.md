# Agent Skill Routing 示例

当用户请求督导分析、审核链路排查、漏召/误判/人工审核问题归因、按信息 ID 汇总最终督导分类，或提供 Excel/WOS URL 要求批量检测时，必须优先使用 `supervisory-analysis-skill`。

严格只执行该 Skill 的 `scripts/supervision_upload.py` 统一入口。日志查询、Session 分析、DataId 聚合、结果文件生成和上传均由脚本或其 Provider 完成；Agent 只负责：

1. 判断单条或批量模式；
2. 抽取用户明确提供的参数；
3. 只追问缺失的必需参数；
4. 调用统一入口；
5. 根据脚本返回的状态、统计、预览、耗时和失败原因自行总结。

如果用户只是查询原始日志、解释术语、修改规则或执行线上处置，不要选择该 Skill。
