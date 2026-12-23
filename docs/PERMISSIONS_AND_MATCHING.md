# ChemDoc Studio 批 4：权限矩阵核查与匹配增强评估

静态核查范围：`security/` 三文件、全部 views 的 `groups=`、模型方法组校验、
`sudo()` 调用点。沙箱无 Odoo 实例，矩阵为静态结论，实机逐项验见
`docs/DEPLOYMENT.md` 验收清单。

## 权限矩阵（批 4 修复后）

| 对象 | 管理员 admin | 技术 technician | Sales |
|---|---|---|---|
| 物质库 chemical.substance | 全权（含删除） | 读/写/建 | 只读 |
| 配方行 msds.formula.line | 全权 | 全权 | **无权限**（批 4 收回） |
| MSDS msds.document | 全权 | 全权+生成/审核/发布 | 只读，record rule 仅 published |
| COA coa.document / coa.line | 全权 | 全权+录入/发布 | 只读，record rule 仅 published（line 批 4 补） |
| COA 模板 coa.template.line | 全权 | 全权 | **无权限**（批 4 收回） |
| OEL/DNEL/运输参考表 | 全权 | 读/写/建 | **无权限**（批 4 收回） |
| 检索缓存 chemical.retrieval.cache | 全权 | 全权 | 无权限 |
| GHS 标签模板 | 全权 | 全权 | 只读 |
| 标签打印向导/留痕 | 全权 | 全权 | 可打印；留痕只见自己（批 4 补 rule） |
| CAS 匹配向导 | 全权 | 全权 | 无权限 |
| 设置页与 API key | 可见可改+测连通 | 不可见 | 不可见 |
| 产品 ChemDoc 页签/配方 | 可见 | 可见可编 | 不可见（批 4 加 groups） |
| 产品明细页状态列 | 全部状态 | 全部状态 | COA 草稿不显形（批 4 修 compute） |

组关系：admin implied technician；三组挂 Settings > Users 的
ChemDoc Studio 分类。BOM 本身权限沿用 mrp 原生组。

## 批 4 修复项（核查发现）

1. **coa.line 无 record rule**：Sales 可读草稿 COA 的指标行 → 补
   `rule_coa_line_sales_published`（随父文档 published）。
2. **配方行/COA 模板/OEL 等 Sales 可读**：与方案 §九「Sales 仅
   published MSDS/COA」冲突，配方属商业机密 → 收回 Sales access，
   Formulas 菜单与产品 ChemDoc 页签限 technician。
3. **管理员无删除权**：admin 仅 implied technician，多模型 unlink=0
   → 14 个模型补 admin 全权 access 行。
4. **设置探针只靠视图 groups**：`action_test_*` 方法层无校验 →
   加 `_chemdoc_check_admin()`；产品生成/同步/CAS 匹配动作加
   `_chemdoc_check_technician()`（不靠按钮隐藏）。
5. **COA 状态泄漏草稿存在**：`coa_status=draft` 对 Sales 显形 →
   compute 对非技术用户忽略草稿。
6. **标签留痕 Sales 可见全部** → record rule 限 `create_uid=user`。
7. **根菜单无 groups** → 限 technician/sales，普通内部用户不见空菜单。

未改（有意保留）：Sales 物质库只读（产品 CAS 展示与标签同源需要）；
技术组看不到设置页启用状态——方案 §16.3 原定「技术只读看启用状态」，
当前实现为仅管理员，属收紧而非放宽，如需按原案放开另开只读状态视图。

key 安全：EPA CTX key 存 `ir.config_parameter`、设置页 password 掩码、
代码仅 `sudo()` 读取后传请求头，不入日志/chatter/通知；Sales/技术
无设置模型访问路径。`ir.config_parameter` 本身沿用 Odoo 原生
group_system 限制（实机验）。

## 拼音/模糊匹配评估

结论：**模糊兜底已实现，拼音索引暂不做。**

- 已实现（批 4）：零命中时首字域检索 + `matching.fuzzy_score`
  （difflib 比率 + 短中文名共享字加权）排序候选进向导；
  模糊分上限 300，低于一切精确/前缀/子串档（≥450），
  `classify_match` 对模糊档恒判 ambiguous——**永不自动回填**，
  必须人工确认。覆盖「乙享→乙醇」类错字、英文拼写误差。
- 拼音不做理由：131k 行需拼音转写表（多音字、化学名生僻字），
  引入 pypinyin 依赖与构建期生成列，包体积与维护成本高；
  实际输入场景以中文名/CAS/英文名为主，拼音首字母检索价值
  未经用户数据证实。可选实现路径（若后续要做）：构建期用
  pypinyin 生成 `name_pinyin`/`name_initials` 两列随包分发，
  匹配加一档 400 分（低于子串、高于模糊），仍不自动回填；
  估算 1–2 人日含数据重建与回归。
