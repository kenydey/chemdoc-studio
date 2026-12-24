/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { browser } from "@web/core/browser/browser";
import { Component, onMounted, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const ROLE_LABELS = {
  product_name: "产品名称", signal_word: "信号词", h_statement: "危险性说明(H)",
  p_statement: "防范说明(P)", storage: "储存", disposal: "废弃处置",
  supplier_info: "供应商信息", ingredient_info: "成分信息",
  net_weight: "净重", gross_weight: "毛重", production_date: "生产日期",
  production_batch: "生产批号", shelf_life: "保质期",
  net_content: "净含量", free_text: "自由文本",
};
const ROLE_OPTIONS = [
  ["product_name", "产品名称"], ["signal_word", "信号词"],
  ["h_statement", "危险性说明(H)"], ["p_statement", "防范说明(P)"],
  ["storage", "储存"], ["disposal", "废弃处置"],
  ["supplier_info", "供应商信息"], ["ingredient_info", "成分信息"],
  ["net_weight", "净重"], ["gross_weight", "毛重"],
  ["production_date", "生产日期"], ["production_batch", "生产批号"],
  ["shelf_life", "保质期"], ["net_content", "净含量"],
  ["free_text", "自由文本"],
];
const TOOLS = [
  { type: "text", role: "product_name", label: "产品名称", w: 80, h: 8 },
  { type: "text", role: "signal_word", label: "信号词", w: 60, h: 8 },
  { type: "text", role: "h_statement", label: "危险说明(H)", w: 80, h: 26 },
  { type: "text", role: "p_statement", label: "防范说明(P)", w: 80, h: 38 },
  { type: "text", role: "storage", label: "储存", w: 80, h: 18 },
  { type: "text", role: "disposal", label: "废弃处置", w: 80, h: 18 },
  { type: "text", role: "supplier_info", label: "供应商信息", w: 78, h: 16 },
  { type: "text", role: "ingredient_info", label: "成分信息", w: 80, h: 14 },
  { type: "text", role: "net_weight", label: "净重", w: 36, h: 5 },
  { type: "text", role: "gross_weight", label: "毛重", w: 36, h: 5 },
  { type: "text", role: "production_date", label: "生产日期", w: 44, h: 5 },
  { type: "text", role: "production_batch", label: "生产批号", w: 44, h: 5 },
  { type: "text", role: "shelf_life", label: "保质期", w: 36, h: 5 },
  { type: "text", role: "net_content", label: "净含量", w: 44, h: 5 },
  { type: "pictogram", label: "象形图", w: 60, h: 24 },
  { type: "logo", label: "公司 Logo", w: 22, h: 12 },
  { type: "qr", label: "二维码", w: 16, h: 16 },
  { type: "border", label: "边框", w: 0, h: 0 },
  { type: "divider", label: "分割线", w: 80, h: 2 },
  { type: "text", role: "free_text", label: "自由文本框", w: 50, h: 8, text: "自由文本" },
];

export class LabelDesigner extends Component {
  static template = "chemdoc_studio.LabelDesigner";
  props = useProps(standardActionServiceProps);

  setup() {
    this.orm = useService("orm");
    this.notification = useService("notification");
    const params = this.props.action.params || {};
    this.state = proxy({
      loading: true,
      saving: false,
      templateId: params.template_id || false,
      productId: params.product_id || false,
      recordId: params.record_id || false,
      msdsId: false,
      templates: [],
      products: [],
      msdsOptions: [],
      scene: { canvas: { width_mm: 100, height_mm: 150 }, items: [] },
      roles: {},
      manual: {
        net_weight: "", gross_weight: "", production_date: "",
        production_batch: "", shelf_life: "", net_content: "",
      },
      selectedId: null,
      zoom: 0.65,
      logoUrl: "",
      allowEdit: false,
      isDraft: true,
      msdsState: "",
      showGrid: true,
      guides: { v: null, h: null },
      error: "",
    });
    this._drag = null;
    this._onMouseMove = (ev) => this.onWindowMouseMove(ev);
    this._onMouseUp = () => this.onWindowMouseUp();
    onWillUnmount(() => {
      document.removeEventListener("mousemove", this._onMouseMove);
      document.removeEventListener("mouseup", this._onMouseUp);
    });
    this.loadData();
  }

  get roleOptions() {
    return ROLE_OPTIONS;
  }

  get toolItems() {
    return TOOLS;
  }

  canvasOuterStyle() {
    const canvas = this.state.scene.canvas || { width_mm: 100, height_mm: 150 };
    const zoom = this.state.zoom || 0.65;
    const px = 3.7795 * zoom;
    return "width:" + ((canvas.width_mm || 100) * px)
      + "px;height:" + ((canvas.height_mm || 150) * px)
      + "px;position:relative;flex:none;";
  }

  canvasStyle() {
    const canvas = this.state.scene.canvas || { width_mm: 100, height_mm: 150 };
    const zoom = this.state.zoom || 0.65;
    return "width:" + (canvas.width_mm || 100) + "mm;height:"
      + (canvas.height_mm || 150) + "mm;transform:scale(" + zoom
      + ");transform-origin:top left;";
  }

  onShowGrid(ev) {
    this.state.showGrid = Boolean(ev.target.checked);
  }

  get selected() {
    return (this.state.scene.items || []).find(
      (it) => it.id === this.state.selectedId
    );
  }

  async loadData(extra = {}) {
    this.state.loading = true;
    this.state.error = "";
    try {
      const data = await this.orm.call(
        "ghs.label.template",
        "get_designer_data",
        [],
        {
          product_id: this.state.productId || false,
          template_id: this.state.templateId || false,
          record_id: this.state.recordId || false,
          msds_id: extra.msds_id || false,
          manual_json: JSON.stringify(this.state.manual || {}),
        }
      );
      this.applyData(data);
    } catch (err) {
      this.state.error = String(err.message || err);
    } finally {
      this.state.loading = false;
    }
  }

  applyData(data) {
    this.state.templateId = data.template_id;
    this.state.productId = data.product_id || false;
    this.state.templates = data.templates || [];
    this.state.products = data.products || [];
    this.state.msdsOptions = data.msds_options || [];
    this.state.msdsId = data.msds_id || false;
    this.state.msdsState = data.msds_state || "";
    this.state.scene = data.scene;
    this.state.roles = data.roles || {};
    this.state.logoUrl = data.logo_url || "";
    this.state.allowEdit = Boolean(data.allow_edit);
    this.state.isDraft = Boolean(data.is_draft);
    const manual = data.manual || {};
    for (const key of Object.keys(this.state.manual)) {
      this.state.manual[key] = manual[key] || this.state.roles[key] || "";
    }
    if (!this.state.selectedId || !this.state.scene.items.some(
        (it) => it.id === this.state.selectedId)) {
      this.state.selectedId = null;
    }
  }

  async onProductChange(ev) {
    this.state.productId = parseInt(ev.target.value, 10) || false;
    this.state.recordId = false;
    this.state.msdsId = false;
    await this.loadData();
  }

  async onTemplateChange(ev) {
    this.state.templateId = parseInt(ev.target.value, 10) || false;
    this.state.recordId = false;
    await this.loadData();
  }

  async onMsdsChange(ev) {
    this.state.msdsId = parseInt(ev.target.value, 10) || false;
    await this.loadData({ msds_id: this.state.msdsId });
  }

  async refreshFromMsds() {
    await this.loadData({ msds_id: this.state.msdsId || false });
  }

  get pictogramCodeOptions() {
    return [
      { value: "", label: "动态（显示全部象形图）" },
      { value: "GHS01", label: "GHS01 爆炸物" },
      { value: "GHS02", label: "GHS02 易燃" },
      { value: "GHS03", label: "GHS03 氧化" },
      { value: "GHS04", label: "GHS04 加压气体" },
      { value: "GHS05", label: "GHS05 腐蚀" },
      { value: "GHS06", label: "GHS06 急性毒性" },
      { value: "GHS07", label: "GHS07 感叹号" },
      { value: "GHS08", label: "GHS08 健康危害" },
      { value: "GHS09", label: "GHS09 环境" },
    ];
  }

  async openAutoLayout() {
    try {
      const res = await this.orm.call(
        "ghs.label.template", "auto_layout_designer", [], {
          scene_json: this.scenePayload(),
          template_id: this.state.templateId,
          product_id: this.state.productId || false,
          msds_id: this.state.msdsId || false,
          manual_json: JSON.stringify(this.state.manual || {}),
        }
      );
      this.state.scene = res.scene;
      this.state.selectedId = null;
      this.notification.add("已按 GB 15258 顺序智能排版，可继续微调", { type: "success" });
    } catch (err) {
      this.notification.add(String(err.message || err), { type: "danger" });
    }
  }

  onPictogramCodeChange(ev) {
    const item = this.selected;
    if (!item) {
      return;
    }
    item.pictogram_code = ev.target.value || "";
  }

  splitPictograms() {
    const item = this.selected;
    if (!item || item.type !== "pictogram" || item.pictogram_code) {
      return;
    }
    const codes = (this.state.roles.pictograms || []).slice();
    if (!codes.length) {
      this.notification.add("当前产品没有象形图数据，无法拆分", { type: "warning" });
      return;
    }
    const gap = item.gap_mm || 1.5;
    const avail = Math.max(4, (item.width_mm || 20) - gap * codes.length);
    const size = Math.min(item.height_mm || 20, avail / codes.length);
    const baseX = item.x_mm || 0;
    const baseY = item.y_mm || 0;
    const z = item.z || 10;
    const newItems = codes.map((code, idx) => ({
      id: this.nextId(),
      type: "pictogram",
      role: "pictograms",
      pictogram_code: code,
      x_mm: Math.round((baseX + idx * (size + gap)) * 2) / 2,
      y_mm: baseY,
      width_mm: Math.round(size * 2) / 2,
      height_mm: Math.round(size * 2) / 2,
      gap_mm: gap,
      visible: true,
      z: z,
    }));
    this.state.scene.items = this.state.scene.items.filter(
      (it) => it.id !== item.id);
    for (const it of newItems) {
      this.state.scene.items.push(it);
    }
    this.state.selectedId = newItems[0].id;
    this.notification.add(
      "已拆分为 " + codes.length + " 个独立象形图，可单独移动和调整",
      { type: "success" }
    );
  }

  // -- item display helpers --------------------------------------------
  itemText(item) {
    const role = item.role || "";
    let value = "";
    if (item.custom_content !== null && item.custom_content !== undefined
        && item.custom_content !== "") {
      value = String(item.custom_content);
    } else if (role === "free_text") {
      value = String(item.text || "");
    } else {
      value = String(this.state.roles[role] || "");
    }
    if (item.show_role_label && role && role !== "free_text") {
      const label = ROLE_LABELS[role] || role;
      value = "【" + label + "】" + value;
    }
    return value;
  }

  pictogramCodes(item) {
    if (item.pictogram_code) {
      return [item.pictogram_code];
    }
    return this.state.roles.pictograms || [];
  }

  pictogramUrl(code) {
    return "/chemdoc_studio/static/src/img/pictograms/" + code + ".png";
  }

  qrSrc(item) {
    let text = item.qr_text || this.state.roles.qr_content || "chemdoc";
    return "/chemdoc_studio/label/qr?text=" + encodeURIComponent(text);
  }

  itemWrapperStyle(item) {
    const parts = [
      "left:" + (item.x_mm || 0) + "mm",
      "top:" + (item.y_mm || 0) + "mm",
      "width:" + (item.width_mm || 10) + "mm",
      "height:" + (item.height_mm || 10) + "mm",
      "z-index:" + (item.z || 10),
    ];
    if (item.type === "border") {
      parts.push("border:" + (item.border_width_mm || 0.8) + "mm "
        + (item.line_style || "solid") + " " + (item.color || "#000000"));
      parts.push("box-sizing:border-box");
    }
    if (!item.visible && item.visible !== undefined) {
      parts.push("opacity:0.25");
    }
    return parts.join(";");
  }

  textStyle(item) {
    return [
      "font-family:" + (item.font_family || "Noto Sans CJK SC"),
      "font-size:" + (item.font_size_pt || 9) + "pt",
      "font-weight:" + (item.bold ? "700" : "400"),
      "color:" + (item.color || "#000000"),
      "text-align:" + (item.align || "left"),
      "line-height:1.22",
      "white-space:pre-wrap",
      "overflow:hidden",
    ].join(";");
  }

  pictogramSize(item) {
    if (item.pictogram_code) {
      return Math.min(item.width_mm || 20, item.height_mm || 20);
    }
    const codes = this.pictogramCodes(item);
    const n = Math.max(1, codes.length);
    const gap = item.gap_mm || 1.5;
    const avail = Math.max(2, (item.width_mm || 20) - gap * n);
    return Math.min(item.height_mm || 20, avail / n);
  }

  pictogramStyle(item) {
    const size = this.pictogramSize(item);
    return "height:" + size + "mm;width:" + size
      + "mm;margin-right:" + (item.gap_mm || 1.5) + "mm;";
  }

  dividerStyle(item) {
    if ((item.orientation || "horizontal") === "horizontal") {
      return "border-top:" + (item.thickness_mm || 0.4) + "mm solid "
        + (item.color || "#000000") + ";width:100%;";
    }
    return "border-left:" + (item.thickness_mm || 0.4) + "mm solid "
      + (item.color || "#000000") + ";height:100%;";
  }

  itemClass(item) {
    return "o_label_item o_type_" + item.type
      + (item.id === this.state.selectedId ? " o_selected" : "")
      + (item.visible === false ? " o_item_hidden" : "");
  }

  // -- selection & mouse ------------------------------------------------
  selectItem(item) {
    this.state.selectedId = item ? item.id : null;
  }

  clearGuides() {
    this.state.guides.v = null;
    this.state.guides.h = null;
  }

  onCanvasClick(ev) {
    if (ev.target === ev.currentTarget) {
      this.selectItem(null);
    }
  }

  onItemMouseDown(ev, item) {
    if (ev.button !== 0) {
      return;
    }
    ev.stopPropagation();
    ev.preventDefault();
    this.selectItem(item);
    if (ev.target.classList.contains("o_label_resize")) {
      return;
    }
    const canvasRect = this.canvasElement().getBoundingClientRect();
    this._drag = {
      mode: "move", id: item.id, startX: ev.clientX, startY: ev.clientY,
      origX: item.x_mm || 0, origY: item.y_mm || 0,
      scale: (this.state.scene.canvas.width_mm || 100) / canvasRect.width,
    };
    this.clearGuides();
    document.addEventListener("mousemove", this._onMouseMove);
    document.addEventListener("mouseup", this._onMouseUp);
  }

  startResize(ev, item) {
    ev.stopPropagation();
    ev.preventDefault();
    this._drag = {
      mode: "resize", id: item.id, startX: ev.clientX, startY: ev.clientY,
      origW: item.width_mm || 10, origH: item.height_mm || 10,
      scale: (this.state.scene.canvas.width_mm || 100)
        / this.canvasElement().getBoundingClientRect().width,
    };
    document.addEventListener("mousemove", this._onMouseMove);
    document.addEventListener("mouseup", this._onMouseUp);
  }

  onWindowMouseMove(ev) {
    const drag = this._drag;
    if (!drag) {
      return;
    }
    const item = this.state.scene.items.find((it) => it.id === drag.id);
    if (!item) {
      return;
    }
    const dx = (ev.clientX - drag.startX) * drag.scale;
    const dy = (ev.clientY - drag.startY) * drag.scale;
    const canvas = this.state.scene.canvas;
    const cw = canvas.width_mm || 100;
    const ch = canvas.height_mm || 150;
    if (drag.mode === "move") {
      const iw = item.width_mm || 10;
      const ih = item.height_mm || 10;
      let nx = Math.max(0, Math.min(cw - 1, drag.origX + dx));
      let ny = Math.max(0, Math.min(ch - 1, drag.origY + dy));
      // alignment guides / snapping
      const threshold = 1.2;
      let bestV = null;
      let bestVd = threshold;
      let bestH = null;
      let bestHd = threshold;
      const vTargets = [4, cw / 2, cw - 4];
      const hTargets = [4, ch / 2, ch - 4];
      for (const other of this.state.scene.items || []) {
        if (other.id === item.id || other.visible === false) {
          continue;
        }
        if (other.type === "border") {
          continue;
        }
        const ox = other.x_mm || 0;
        const oy = other.y_mm || 0;
        const ow = other.width_mm || 0;
        const oh = other.height_mm || 0;
        vTargets.push(ox, ox + ow / 2, ox + ow);
        hTargets.push(oy, oy + oh / 2, oy + oh);
      }
      const vEdges = [0, iw / 2, iw];
      const hEdges = [0, ih / 2, ih];
      for (const target of vTargets) {
        for (const edge of vEdges) {
          const delta = target - (nx + edge);
          if (Math.abs(delta) <= bestVd) {
            bestVd = Math.abs(delta);
            bestV = target;
            nx += delta;
          }
        }
      }
      for (const target of hTargets) {
        for (const edge of hEdges) {
          const delta = target - (ny + edge);
          if (Math.abs(delta) <= bestHd) {
            bestHd = Math.abs(delta);
            bestH = target;
            ny += delta;
          }
        }
      }
      item.x_mm = Math.round(Math.max(0, Math.min(cw - 1, nx)) * 2) / 2;
      item.y_mm = Math.round(Math.max(0, Math.min(ch - 1, ny)) * 2) / 2;
      this.state.guides.v = bestV === null ? null : Math.round(bestV * 2) / 2;
      this.state.guides.h = bestH === null ? null : Math.round(bestH * 2) / 2;
    } else {
      item.width_mm = Math.round(Math.max(2, Math.min(
        cw - (item.x_mm || 0), drag.origW + dx)) * 2) / 2;
      item.height_mm = Math.round(Math.max(2, Math.min(
        ch - (item.y_mm || 0), drag.origH + dy)) * 2) / 2;
    }
  }

  onWindowMouseUp() {
    this._drag = null;
    this.clearGuides();
    document.removeEventListener("mousemove", this._onMouseMove);
    document.removeEventListener("mouseup", this._onMouseUp);
  }

  onItemDblClick(ev, item) {
    ev.stopPropagation();
    if (item.type !== "text") {
      return;
    }
    const current = item.custom_content !== null
      && item.custom_content !== undefined
      ? item.custom_content
      : (item.role === "free_text" ? item.text : (this.state.roles[item.role] || ""));
    const value = window.prompt(
      "编辑该文本显示内容（留空恢复绑定数据）", current || "");
    if (value === null) {
      return;
    }
    if (item.role === "free_text" && (item.custom_content === null
        || item.custom_content === undefined)) {
      item.text = value;
    } else {
      item.custom_content = value.trim() === "" ? null : value;
    }
  }

  canvasElement() {
    return document.querySelector(".o_label_canvas");
  }

  // -- adding items ------------------------------------------------------
  nextId() {
    let max = 0;
    for (const it of this.state.scene.items || []) {
      const m = String(it.id || "").match(/(\d+)$/);
      if (m) {
        max = Math.max(max, parseInt(m[1], 10));
      }
    }
    return "item_" + (max + 1);
  }

  addTool(tool) {
    const canvas = this.state.scene.canvas;
    const id = this.nextId();
    const item = {
      id, type: tool.type, x_mm: 5, y_mm: 5,
      width_mm: tool.w || 40, height_mm: tool.h || 10,
      visible: true, z: 10,
    };
    if (tool.type === "text") {
      Object.assign(item, {
        role: tool.role || "free_text", text: tool.text || "",
        custom_content: null, font_family: "Noto Sans CJK SC",
        font_size_pt: 9, bold: false, color: "#000000", align: "left",
        show_role_label: false,
      });
    } else if (tool.type === "pictogram") {
      Object.assign(item, { role: "pictograms", gap_mm: 1.5 });
    } else if (tool.type === "qr") {
      Object.assign(item, { qr_text: "", role: "qr_content" });
    } else if (tool.type === "logo") {
      Object.assign(item, { role: "logo" });
    } else if (tool.type === "border") {
      Object.assign(item, {
        x_mm: 0, y_mm: 0, width_mm: canvas.width_mm || 100,
        height_mm: canvas.height_mm || 150, z: 0,
        border_width_mm: 0.8, color: "#000000", line_style: "solid",
      });
    } else if (tool.type === "divider") {
      Object.assign(item, {
        orientation: "horizontal", thickness_mm: 0.4, color: "#000000",
        width_mm: Math.max(10, (canvas.width_mm || 100) - 10),
        height_mm: 2,
      });
    } else if (tool.type === "image") {
      Object.assign(item, { src: "" });
    }
    this.state.scene.items.push(item);
    this.state.selectedId = id;
  }

  onToolDragStart(ev, tool) {
    ev.dataTransfer.setData("text/chemdoc-label-tool", JSON.stringify(tool));
    ev.dataTransfer.effectAllowed = "copy";
  }

  onCanvasDragOver(ev) {
    ev.preventDefault();
    ev.dataTransfer.dropEffect = "copy";
  }

  onCanvasDrop(ev) {
    ev.preventDefault();
    const raw = ev.dataTransfer.getData("text/chemdoc-label-tool");
    if (!raw) {
      return;
    }
    try {
      const tool = JSON.parse(raw);
      this.addTool(tool);
      const item = this.selected;
      if (item) {
        const rect = this.canvasElement().getBoundingClientRect();
        const scale = (this.state.scene.canvas.width_mm || 100) / rect.width;
        item.x_mm = Math.max(0, Math.round(
          (ev.clientX - rect.left) * scale * 2) / 2);
        item.y_mm = Math.max(0, Math.round(
          (ev.clientY - rect.top) * scale * 2) / 2);
      }
    } catch (err) {
      // ignore malformed drag
    }
  }

  onImageFile(ev) {
    const file = ev.target.files && ev.target.files[0];
    if (!file) {
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      this.addTool({ type: "image", w: 30, h: 20 });
      const item = this.selected;
      if (item) {
        item.src = String(reader.result || "");
      }
    };
    reader.readAsDataURL(file);
    ev.target.value = "";
  }

  removeSelected() {
    if (!this.state.selectedId) {
      return;
    }
    this.state.scene.items = this.state.scene.items.filter(
      (it) => it.id !== this.state.selectedId);
    this.state.selectedId = null;
  }

  // -- property edits ----------------------------------------------------
  setSelected(field, value) {
    const item = this.selected;
    if (!item) {
      return;
    }
    item[field] = value;
  }

  setSelectedNumber(field, value) {
    const item = this.selected;
    if (!item) {
      return;
    }
    item[field] = parseFloat(value) || 0;
  }

  setSelectedInt(field, value) {
    const item = this.selected;
    if (!item) {
      return;
    }
    item[field] = parseInt(value, 10) || 0;
  }

  setSelectedBool(field, ev) {
    this.setSelected(field, Boolean(ev.target.checked));
  }

  onCustomContentInput(ev) {
    const value = ev.target.value;
    this.setSelected("custom_content", value === "" ? null : value);
  }

  onRoleChange(ev) {
    this.setSelected("role", ev.target.value);
  }

  onFontFamilyChange(ev) {
    this.setSelected("font_family", ev.target.value);
  }

  onColorChange(ev) {
    this.setSelected("color", ev.target.value);
  }

  onAlignChange(ev) {
    this.setSelected("align", ev.target.value);
  }

  onLineStyleChange(ev) {
    this.setSelected("line_style", ev.target.value);
  }

  onOrientationChange(ev) {
    this.setSelected("orientation", ev.target.value);
  }

  onQrTextInput(ev) {
    this.setSelected("qr_text", ev.target.value);
  }

  onImageSrcInput(ev) {
    this.setSelected("src", ev.target.value);
  }

  updateManual(key, ev) {
    const value = ev.target.value;
    this.state.manual[key] = value;
    this.state.roles[key] = value;
  }

  async onCanvasSize(field, ev) {
    const value = parseFloat(ev.target.value) || 0;
    if (value <= 0) {
      return;
    }
    this.state.scene.canvas[field] = value;
    const border = this.state.scene.items.find((it) => it.type === "border");
    if (border) {
      if (field === "width_mm") {
        border.width_mm = value;
      } else {
        border.height_mm = value;
      }
    }
  }

  onZoom(ev) {
    this.state.zoom = parseInt(ev.target.value, 10) / 100;
  }

  fitView() {
    this.state.zoom = 0.65;
  }

  // -- persistence -------------------------------------------------------
  scenePayload() {
    return JSON.stringify(this.state.scene);
  }

  async saveTemplate() {
    if (!this.state.allowEdit) {
      this.notification.add("当前账号没有编辑标签模板权限", { type: "warning" });
      return;
    }
    this.state.saving = true;
    try {
      await this.orm.call("ghs.label.template", "save_designer_template", [], {
        template_id: this.state.templateId,
        scene_json: this.scenePayload(),
        width_mm: this.state.scene.canvas.width_mm,
        height_mm: this.state.scene.canvas.height_mm,
      });
      this.notification.add("标签模板已保存", { type: "success" });
    } catch (err) {
      this.notification.add(String(err.message || err), { type: "danger" });
    } finally {
      this.state.saving = false;
    }
  }

  async saveToLibrary() {
    if (!this.state.productId) {
      this.notification.add("请先选择产品", { type: "warning" });
      return;
    }
    this.state.saving = true;
    try {
      const res = await this.orm.call(
        "ghs.label.record", "save_designer_record", [], {
          template_id: this.state.templateId,
          product_id: this.state.productId,
          msds_id: this.state.msdsId || false,
          scene_json: this.scenePayload(),
          manual_json: JSON.stringify(this.state.manual || {}),
        }
      );
      this.state.recordId = res.record_id;
      this.notification.add(
        "已保存到标签库：" + res.name + "（版本 " + res.version + "）",
        { type: "success" }
      );
    } catch (err) {
      this.notification.add(String(err.message || err), { type: "danger" });
    } finally {
      this.state.saving = false;
    }
  }

  async openPreview() {
    if (!this.state.productId) {
      this.notification.add("请先选择产品", { type: "warning" });
      return;
    }
    try {
      const res = await this.orm.call(
        "ghs.label.template", "create_label_preview", [], {
          product_id: this.state.productId,
          template_id: this.state.templateId,
          scene_json: this.scenePayload(),
          manual_json: JSON.stringify(this.state.manual || {}),
          msds_id: this.state.msdsId || false,
        }
      );
      browser.open(res.url, "_blank");
    } catch (err) {
      this.notification.add(String(err.message || err), { type: "danger" });
    }
  }

  async openPreviewPng() {
    if (!this.state.productId) {
      this.notification.add("请先选择产品", { type: "warning" });
      return;
    }
    try {
      const res = await this.orm.call(
        "ghs.label.template", "create_label_preview", [], {
          product_id: this.state.productId,
          template_id: this.state.templateId,
          scene_json: this.scenePayload(),
          manual_json: JSON.stringify(this.state.manual || {}),
          msds_id: this.state.msdsId || false,
        }
      );
      const url = res.png_url || ("/chemdoc_studio/label/png/" + res.wizard_id);
      browser.open(url, "_blank");
    } catch (err) {
      this.notification.add(String(err.message || err), { type: "danger" });
    }
  }

  async saveAsNewTemplate() {
    if (!this.state.allowEdit) {
      this.notification.add("当前账号没有编辑标签模板权限", { type: "warning" });
      return;
    }
    const current = this.state.templates.find(
      (t) => t.id === this.state.templateId);
    const name = window.prompt(
      "新模板名称", (current ? current.name : "GHS Label") + " 副本");
    if (!name || !name.trim()) {
      return;
    }
    this.state.saving = true;
    try {
      const res = await this.orm.call(
        "ghs.label.template", "save_designer_template_as", [], {
          template_id: this.state.templateId,
          name: name.trim(),
          scene_json: this.scenePayload(),
          width_mm: this.state.scene.canvas.width_mm,
          height_mm: this.state.scene.canvas.height_mm,
        }
      );
      this.state.templateId = res.template_id;
      this.notification.add("已另存为新模板：" + res.name, { type: "success" });
      await this.loadData();
    } catch (err) {
      this.notification.add(String(err.message || err), { type: "danger" });
    } finally {
      this.state.saving = false;
    }
  }

  exportJsonFile() {
    const current = this.state.templates.find(
      (t) => t.id === this.state.templateId);
    const payload = {
      format: "chemdoc-ghs-label-v1",
      name: (current ? current.name : "GHS Label") + " - " + (this.state.productId || ""),
      template: current ? current.name : "",
      template_id: this.state.templateId,
      product_id: this.state.productId,
      scene: this.state.scene,
      manual: this.state.manual || {},
      exported_at: new Date().toISOString(),
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "chemdoc_label_" + this.state.templateId + ".json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async onImportJson(ev) {
    const file = ev.target.files && ev.target.files[0];
    if (!file) {
      return;
    }
    try {
      const text = await file.text();
      const data = await this.orm.call(
        "ghs.label.template", "parse_designer_json", [], {
          payload: text,
          template_id: this.state.templateId,
        }
      );
      this.state.scene = data.scene;
      this.state.selectedId = null;
      const manual = data.manual || {};
      for (const key of Object.keys(this.state.manual)) {
        if (manual[key] !== undefined && manual[key] !== null) {
          this.state.manual[key] = manual[key];
          this.state.roles[key] = manual[key];
        }
      }
      this.notification.add(
        "已导入标签 JSON（画布 %s × %s mm），请检查后保存模板或标签库"
          .replace("%s", this.state.scene.canvas.width_mm)
          .replace("%s", this.state.scene.canvas.height_mm),
        { type: "success" }
      );
    } catch (err) {
      this.notification.add(String(err.message || err), { type: "danger" });
    } finally {
      ev.target.value = "";
    }
  }

  async resetToDefault() {
    this.state.selectedId = null;
    await this.loadData({ msds_id: this.state.msdsId || false });
  }
}

registry.category("actions").add("chemdoc_label_designer", LabelDesigner);
