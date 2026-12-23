# ChemDoc Studio App Store 上架准备清单（批 4）

产品名：ChemDoc Studio — SDS, COA & GHS Labels from Formula
（技术名 `chemdoc_studio`，上架后不可改）。

## 已备

- [x] manifest：name/summary/description/category/author/license
      OPL-1/depends/application/installable；版本 20.0.0.7.0。
- [x] `static/description/index.html` 商店描述页（批 4 扩充功能清单）。
- [x] `static/description/icon.png` 图标（批 4 生成占位版，
      正式上架前建议设计师精修）。
- [x] 双版兼容：只依赖社区版模块，无 Enterprise 专有 API。
- [x] 数据来源标注：物质库/OEL/DNEL/运输 payload 内嵌来源；
      英文 H/P 为 EU CLP（CC BY 4.0，已注明）。

## 待办（上架前必须）

- [ ] **商店重名核查**：Odoo Apps 搜 ChemDoc / chemdoc_studio
      确认无同名应用（竞品为 Chemical & SDS Register 等
      登记册定位，名称不撞，但须上架时实查）。
- [ ] **商标核查**：ChemDoc Studio 在目标市场商标检索
      （含 ChemDoc 既有软件/公司），未查前不得对外宣称品牌。
- [ ] 截图：产品 ChemDoc 页签、BOM CAS 匹配弹窗、MSDS 中英
      PDF、COA、GHS 标签大小两版、设置页、产品明细页
      （须目标实例实机截，沙箱无实例未备）。
- [ ] 商店描述英文定稿 + 价格/试用策略（参考竞品 €199 一次性）。
- [ ] 支持邮箱/网站填入 manifest `website`/`support`
      （现未填，不编造地址，等 Cheng 定）。
- [ ] Odoo 20 实机全验收（`docs/DEPLOYMENT.md` 清单）后
      再提交；商店审核要求可安装可运行。
- [ ] 数据集再分发权利确认：随包数据来自 MSDS-Generator
      自有整理与公开法规源，逐源核再分发条款（尤其
      ACGIH TLV、DGUV 等可能受版权保护的限值表——
      上架销售前必须法务确认，必要时剔除或换源）。
- [ ] 隐私/外部 API 说明：PubChem/EPA/ECHA 调用会把查询词
      发往第三方，商店页与设置页须明示（默认仅 PubChem 开）。
