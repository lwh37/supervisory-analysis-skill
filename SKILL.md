---
name: supervisory-analysis-skill
description: Use when users request 督导分析、审核链路排查、漏召或误判归因、按信息ID分析机审与人审结果、汇总DataId最终督导分类，或提供Excel/WOS URL要求批量分析。Do not use for simple log lookup, policy editing, or production enforcement actions.
---

# 督导分析

## 执行原则

- 始终运行 `scripts/supervision_upload.py`，不要在 Agent 中重写归因逻辑。
- Agent 只负责选择模式、抽取参数、追问缺失项、执行脚本和总结 stdout JSON。
- 不展示完整审核日志、凭证、内部响应或临时数据。
- 外部审核系统必须通过 Provider 注入，不在 Skill 中保存生产地址或密钥。

## 输入分流

### 批量模式

用户提供 Excel/WOS URL 并要求批量督导分析时使用批量模式。生产环境应配置 Storage Provider 完成下载和上传；公开版只演示本地文件模式。

```bash
python3 skills/supervisory-analysis-skill/scripts/supervision_upload.py batch \
  --input "<input.xlsx>" \
  --output "<result.xlsx>" \
  --provider "<package.module:create_provider>"
```

输入表需要包含：`等级`、`巡检日期`、`巡检处理时间`、`场景ID`、`信息ID`、`最后更新时间`。

### 单条模式

```bash
python3 skills/supervisory-analysis-skill/scripts/supervision_upload.py single \
  --data-id "<信息ID>" \
  --scene-id "<场景ID>" \
  --risk-level "<风险等级>" \
  --inspection-date "<YYYY-MM-DD>" \
  --inspection-process-time "<HH:MM:SS>" \
  --updated-at "<YYYY-MM-DD HH:MM:SS>" \
  --output "<result.xlsx>" \
  --provider "<package.module:create_provider>"
```

六个业务参数全部必需。缺少参数时只追问缺失项，不推断场景、日期、时间或风险等级。

## 参数映射

| 用户表述 | 参数 |
| --- | --- |
| 信息ID、dataId | `--data-id` |
| 场景ID、sceneId | `--scene-id` |
| 风险等级、等级 | `--risk-level` |
| 巡检日期 | `--inspection-date` |
| 巡检处理时间 | `--inspection-process-time` |
| 更新时间、最后更新时间 | `--updated-at` |

“在某时间内”不是完整参数；必须要求用户分别给出巡检日期和巡检处理时间。

## 结果处理

脚本 stdout 是单个 JSON 对象。Agent 应总结：

- `analysis_status`；
- 输入、成功和失败数量；
- Session 数量和最终分类分布；
- 少量 `examples`；
- `timings_seconds`；
- `failure_summary`；
- `wos_url` 或 `local_path`。

`partial_failure` 表示部分输入失败，但有效结果仍已生成。必须提醒用户查看失败明细。

## 环境适配

- 部署到具体审核系统时，按 [`references/process_mapping.example.json`](references/process_mapping.example.json) 的结构提供场景处理方式映射；不要把生产映射提交到 Skill。
- Agent 全局路由配置可参考 [`references/skill_routing.example.md`](references/skill_routing.example.md)，但应根据宿主 Agent 的路由机制放置，不能由 Skill 自行修改全局 Prompt。
- 生产 Provider 负责查询和鉴权；Skill 只依赖其稳定方法契约。

## 禁止事项

- 不直接调用内部查询脚本拼装流程；
- 不根据模型常识修改分类优先级；
- 不伪造缺失参数、日志、结果或文件链接；
- 不把本 Skill 用于修改审核策略、删除内容或执行线上处置；
- 脚本返回 `ok=false` 时不得声称分析完成。
