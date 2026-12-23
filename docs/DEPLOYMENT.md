# ChemDoc Studio 部署文档（批 4）

适用 Odoo 20 Community/Enterprise 自托管（只依赖社区版模块
mrp/product/stock/mail，双版同一 addon）。

## 安装

1. 服务器装中文字体（Noto Sans CJK）与 wkhtmltopdf（Odoo 官方
   推荐版本），否则中文 PDF 缺字/版式错位。
2. addon 目录 `chemdoc_studio/` 放 addons_path，重启，更新应用列表，
   安装 ChemDoc Studio。`post_init_hook` 分批导入物质库 131,587 行
   与检索数据集（OEL/DNEL-PNEC/运输），PG 上预计数分钟；
   pg_trgm 扩展无权限时自动降级普通索引并在日志明示。
3. Settings > Users 给用户分配 ChemDoc 三组之一
   （Administrator / Technician / Sales）。
4. Settings > ChemDoc Studio（仅管理员）配置外部 API：
   PubChem 默认开；EPA CTX 填 key 后开启；ECHA/chemicals 按需；
   逐源「Test Connection」验证。服务器不出网时关外部源，
   本地库与生成链不受影响。
5. 公司设置填 Logo、签章图、应急电话（MSDS/COA 报表抬头）。

## 升级

- 覆盖 addon 后 `-u chemdoc_studio`；迁移脚本幂等导入数据集，
  人工修正行不被覆盖；物质库按 CAS upsert 不全量重导。
- 升级前备份数据库与 filestore；已发布 MSDS/COA 内容锁定，
  升级不改历史版本。

## 数据更新流程

1. 法规/物质数据更新：源数据在 MSDS-Generator 仓维护，
   `tools/build_retrieval_data.py` 重建随包数据集（来源标注
   内嵌 payload），bump manifest 版本后发新版 addon。
2. 责任边界：数据集更新责任人由部署方指定；自动生成 MSDS
   必须人工审核发布，待确认清单未处置不得发布。
3. 外部检索缓存默认 180 天过期提示复核（设置页可配）。

## 验收清单（批 0–3.5 未验证项汇总，目标实例逐项验）

沙箱无 Odoo 实例，以下均未实机验证，首次部署必须逐项过：

- [ ] 批 0：模块安装成功；物质库行数 131,587；BOM 行输
      乙醇/ethanol/64-17-5 三方式命中回填；多义弹窗可选；
      零命中 PubChem 回写；设置页测连通；Sales 不见设置页。
      视图锚点 `product.product_template_only_form_view`、
      `mrp.mrp_bom_line_form_view`、Settings app 区块语法；
      131k 行导入时长；pg_trgm 权限降级路径。
- [ ] 批 1：两入口改同一配方结果一致；合计≠100%±0.1 拦截；
      改配方后已发布 MSDS 变「需更新」；x2many 保存交互；
      BOM 同步 ORM 行为（变体选择）。
- [ ] 批 2：金标配方分类与桌面版对照；生成→审核→发布→
      改配方→新版全流程；中文 PDF 版式与分页；Sales
      record rule 实际过滤；statusbar/按钮组可见性；chatter。
- [ ] 批 2.5：升级迁移导入时长；金标 MSDS 第 2/8/11/12/14
      部分填充对照；三源设置可配可测可回退（EPA 需真 key、
      ECHA 页面结构、PubChem PUG View 出网）；chemicals
      库未装降级。
- [ ] 批 3：明细页状态列与点击打开；stock.lot 域过滤；
      批次 COA 追溯；中英双版 PDF；签章图渲染；Sales COA 过滤。
- [ ] 批 3.5：大小两套模板打印；象形图/信号词/H-P 与已发布
      MSDS 一致；批次标签带批号；无已发布版拦截；
      wkhtmltopdf 小标签 50x30 清晰度；视图锚点
      `stock.view_production_lot_form`、
      `stock.view_stock_move_line_operation_tree`；QR 路由；
      paperformat_id 注入是否被 Odoo 20 接受。
- [ ] 批 4：三组账号逐项验 `docs/PERMISSIONS_AND_MATCHING.md`
      矩阵（尤其 Sales：只见 published、设置/key 不可见、
      配方不可见、留痕只见自己）；错字「乙享」向导出现
      乙醇候选且不自动回填。
- [ ] Enterprise 安装冒烟（Community 为主验环境）。

## Batch 5 (20.0.0.8.0) additions

- TDS documents (version/review/publish, Sales published-only),
  delivery-package wizard (published MSDS/COA/TDS/label zip +
  MANIFEST.txt listing missing items), supplier SDS import
  (text-layer PDF via server `pypdf` package or pasted text; no OCR;
  confirm backfills empty substance GHS data only), SDS consistency
  check as a pre-publish gate, MSDS review-due reminder (Settings:
  review interval years, default 5; daily cron creates activities),
  measured product data (flash point/pH/viscosity/... on the product
  ChemDoc page) feeding the classification engine.
- Acceptance additions: TDS publish gate; package zip contents match
  MANIFEST and contain no drafts (test as Sales); supplier SDS zh/en
  sample parse + confirm backfill; inconsistent MSDS blocked at
  publish; cron activity created once for a due MSDS; measured flash
  point changes Flam. Liq. category on regeneration.
- Remaining optional enhancements (not in batch 5): OWL drag-and-drop
  label designer (+8-12 d), pinyin matching index (1-2 d), Word
  export (2 d, phase 2), dataset version/hash manifest (0.5 d).

## Odoo 20 实机验证（2026-12-23，Cheng 测试库 odoo_test）

> ⚠️ 重要：以下兼容修复在 Cheng 的测试环境完成并通过测试，
> 但截至 2026-12-23 晚 git pull，远端 master 仍为 `af30909`，
> **修复已入仓**（2026-12-24 合并 origin/master：dfdc828 兼容修复 + b4e7556 中文界面/自动检索，merge 80cf8aa）。

Cheng 报告的 7 类兼容修复：①用户组改 `res.groups.privilege`
+ `privilege_id`，管理员加入 ChemDoc Administrator 组、补
`base.group_user` 隐含；②ACL 改 `security/ir.access.csv`
新列格式（operation/domain），Sales 只看已发布合并进 domain 行；
③移除 `ir.rule`，限制改由 ir.access domain 实现；④报表删
`report_file`；⑤视图锚点 `mrp.mrp_bom_line_view_form`、批次
表单按钮改挂 `//sheet`；⑥菜单加载顺序调整；⑦API 变化
`get_str()`、Binary base64/BinaryBytes、上传读取 `.content`。

测试结果（模块 20.0.0.8.0）：自带单元测试 28/28 通过；安装约
33 秒；物质 131,587 / OEL 2,576 / DNEL·PNEC 14,074 / 运输
11,558 条导入成功；主要视图可编译；配方合计拦截、BOM 自动
生成、改配方 MSDS 失效正常；中英 MSDS 16 节、实测闪点分类
Flam. Liq. 2/H225/GHS02/危险、审核发布与旧版取代正常；COA
模板带入/自动判定/发布锁定/PDF、TDS 全流程、GHS 标签 4 模板
打印留痕 PDF、交付包 zip、供应商 SDS 导入解析回填均正常；
Sales 只见已发布 MSDS，访问 OEL/配方被拒绝。

权限静态复核（2026-12-23，基于入仓代码 af30909）：三组矩阵
与 `docs/PERMISSIONS_AND_MATCHING.md` 一致——Sales 对配方行/
COA 模板/OEL/DNEL/运输/检索缓存/CAS 向导/供应商 SDS 无
access 行；MSDS/COA/TDS 及行级 published 限制、标签留痕
本人限制由 6 条 record rule 实现；设置页与探针仅管理员
（视图 groups + 方法层 `_chemdoc_check_admin`），生成/发布等
动作有方法层 technician 校验。注意：入仓代码三组均未 implied
`base.group_user`、admin 仅 implied technician——与 Cheng
修复①的差异须在修复入仓后对照确认；ir.access domain 形态
下 6 条 rule 的等价性（尤其行级 `document_id.state` 与留痕
`create_uid`）须逐条核对，不能只看 MSDS 一条。


权限复核（2026-12-24，基于合并后代码）：7 类修复全部入仓核实——
privilege 体系（technician/sales 直接 implied base.group_user，
admin implied technician 故传递含 group_user，root/admin 已加入
Administrator 组）；ir.access.csv 新格式 48 行；record_rules.xml
已删，6 条限制等价迁移为 Sales domain 行（MSDS/COA/TDS
state='published'、COA 行/TDS 规格行 document_id.state、
标签留痕 create_uid=user.id）；报表无 report_file；锚点
mrp.mrp_bom_line_view_form、批次按钮挂 //sheet；菜单顺序调整；
get_str()/Binary base64/.content 均已替换。Sales 对配方/OEL/
DNEL/运输/检索缓存/CAS 向导/供应商 SDS/COA 模板仍无 access 行；
设置页与探针仅管理员。standalone 回归 28/28。
