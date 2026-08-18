# AuditTrace Agent：内容安全审核链路诊断与督导归因 Skill

一个面向 Agent 的领域 Skill 参考实现：识别用户的单条或批量督导分析意图，调用统一入口查询机审、策略和人审数据，按 Session 还原审核链路，再聚合为 DataId 级唯一结论。

> 这是公开安全版。生产环境的审核日志、内部接口、数据表、存储服务、凭证、业务映射和真实样本均未发布。

## 为什么它是 Agent Skill，而不只是脚本

项目显式实现了 Agent Skill 的三个核心层次：

1. **注册与发现**：`SKILL.md` 使用稳定名称和面向用户意图的 `description` 声明能力；
2. **路由与约束**：定义正向触发词、反向边界、参数追问规则和唯一脚本入口；
3. **确定性执行**：Agent 只做意图理解、参数抽取和结果总结，业务归因由代码执行并返回结构化 JSON。

```mermaid
flowchart LR
    A[用户自然语言或文件 URL] --> B[Agent Skill 路由]
    B --> C[参数抽取与缺失项追问]
    C --> D[supervision_upload.py]
    D --> E[ReviewProvider]
    E --> F[机审 / 策略 / 人审数据]
    F --> G[Session 独立归因]
    G --> H[DataId 优先级聚合]
    H --> I[JSON 摘要 + Excel 结果]
    I --> J[Agent 面向用户总结]
```

## Skill 目录

```text
.
├── SKILL.md                         # Skill 注册、触发、参数和输出契约
├── references/
│   ├── process_mapping.example.json # 脱敏处理方式映射
│   └── skill_routing.example.md     # Agent 全局路由规则示例
├── scripts/
│   ├── providers.py                 # 外部审核系统适配协议
│   ├── supervision_engine.py        # Session 分析与 DataId 聚合
│   ├── supervision_upload.py        # Agent 唯一调用入口
│   └── validate_skill.py            # Skill 静态校验
├── examples/fixture.json            # 合成查询数据
└── tests/test_skill.py
```

## Skill 注册与识别

安装时将仓库放入 Agent 的 Skills 搜索目录，并保持目录名与 `name` 一致：

```bash
git clone https://github.com/lwh37/supervisory-analysis-skill.git \
  skills/supervisory-analysis-skill
```

推荐同时在 Agent 的全局路由 Prompt 中加入 [`references/skill_routing.example.md`](references/skill_routing.example.md)。`SKILL.md` 负责语义发现，全局规则负责在关键业务场景下强制优先选择，二者共同降低误路由。

完整的输入规范、查询范围、Session 判断链路、DataId 聚合、Excel 字段及异常处理说明见：[督导分析 Skill 使用说明](docs/%E7%9D%A3%E5%AF%BC%E5%88%86%E6%9E%90%20Skill%20%E4%BD%BF%E7%94%A8%E8%AF%B4%E6%98%8E.md)。

### 应当触发

- “帮我分析这个信息 ID 为什么漏召”；
- “根据场景、风险等级和巡检时间做督导分析”；
- “批量分析这个审核结果 Excel”；
- “还原机审、人审和策略命中的审核链路”。

### 不应触发

- 只解释某个审核术语；
- 只查询一条日志但不要求归因；
- 修改审核策略或直接执行线上处置；
- 用户缺少必要参数且拒绝补充。

## Skill 编写要点

- `description` 写用户会说的话，不写内部模块名堆砌；
- 只暴露一个稳定入口，避免 Agent 自己组合多个底层脚本；
- 缺少业务参数时只追问，不根据经验补造；
- 把优先级、时间比较和一对多展开规则固化到代码；
- stdout 只输出一个 JSON 对象，便于 Agent 稳定解析；
- 外部系统通过 Provider 注入，Skill 不保存凭证或生产地址；
- 返回数量、分类分布、预览、耗时和失败原因，让 Agent 有足够信息总结；
- 真实日志和完整结果放在交付文件中，不塞进模型上下文。

## 快速演示

演示 Provider 只读取合成 fixture：

```bash
python3 scripts/supervision_upload.py single \
  --data-id demo-data-1 \
  --scene-id demo-scene \
  --risk-level L2 \
  --inspection-date 2026-08-05 \
  --inspection-process-time 16:20:00 \
  --updated-at '2026-07-31 06:29:00' \
  --fixture examples/fixture.json \
  --output outputs/demo.xlsx
```

示例 stdout：

```json
{
  "ok": true,
  "analysis_status": "success",
  "result_rows": 1,
  "failure_rows": 0,
  "statistics": {"input_count": 1, "session_count": 1},
  "examples": [],
  "timings_seconds": {"total": 0.02},
  "local_path": "outputs/demo.xlsx"
}
```

## 接入生产 Provider

公开版通过 `ReviewProvider` 隔离外部依赖。生产适配器只需实现：

```python
class ReviewProvider:
    def machine_logs(self, scene_id, data_id, end_date): ...
    def manual_logs(self, scene_id, data_id, end_date): ...
    def strategy_risk_type(self, scene_id, strategy_id): ...
```

通过 `--provider package.module:create_provider` 注入。Provider 应从环境或密钥服务读取配置，禁止将端点和凭证写入 Skill。

## 测试

```bash
python3 scripts/validate_skill.py
python3 -m unittest discover -s tests -v
```

## 公开边界

- 包含：Skill 契约、路由示例、Provider 协议、核心归因框架、合成数据和测试；
- 不包含：真实审核文本、内部场景/策略映射、内网 IP、数据库表名、WOS 实现、密钥和模型文件；
- 示例用于架构说明和回归测试，不代表生产分类口径或业务效果。
