# NOM 知识库入库格式规范（KB-Intake v1）

| 项 | 内容 |
|---|---|
| 适用 | 提供给 AI 知识库（F-KB-01 检索 / F-KB-02 问答）的文档资产 |
| 依据 | ADR-0008 数据分级、ADR-0021 脱敏白名单、C-AI-13 体积约束 |
| 状态 | 待用户按本规范提交 P1 清单 |

---

## 1. 交付物

| 交付物 | 说明 | 建议路径 |
|---|---|---|
| 清单 | 一份 UTF-8 CSV，可用 Excel 另存 | `datasets/kb/manifest.csv` |
| 文档本体 | 按 `doc_id` 分目录存放原始文件 | `datasets/kb/source/<doc_id>/` |

文件名、目录名一律 ASCII；中文只出现在 `title` 等字段内容里。

---

## 2. 清单字段

| # | 字段 | 必填 | 取值 / 说明 |
|---|---|---|---|
| 1 | `doc_id` | ✅ | 主键，`KB-<类型>-<4 位序号>`，如 `KB-OPS-0001` |
| 2 | `title` | ✅ | 文档全称，与封面一致 |
| 3 | `doc_type` | ✅ | `procedure` 运行规程 / `maintenance` 维修规程 / `manual` 设备手册 / `case` 故障案例 / `standard` 标准规范 / `fmea` / `training` / `other` |
| 4 | `category` | 建议 | 运行 / 维修 / 设备 / 安全 / 仪控 / 电气 / 其他 |
| 5 | `equipment_type` | 建议 | 设备类型；多值用 `\|` |
| 6 | `fault_mode_code` | 可选 | 故障模式编码；多值用 `\|`，无则留空 |
| 7 | `version` | ✅ | 如 `2.1` |
| 8 | `effective_date` | ✅ | `YYYY-MM-DD` |
| 9 | `expiry_date` | 可选 | 复审/失效日期 |
| 10 | `classification` | ✅ | **按 ADR-0008 现有枚举填写**，不自造 |
| 11 | `owner_dept` | ✅ | 责任部门 |
| 12 | `view_roles` | 建议 | `admin` / `ops` / `duty` / `all`，多值用 `\|` |
| 13 | `source_path` | ✅ | 相对 `datasets/kb/source/` 的路径 |
| 14 | `file_format` | ✅ | `pdf` / `docx` / `md` / `xlsx` / `scan` |
| 15 | `page_count` | 建议 | 页数 |
| 16 | `has_tables` | 建议 | `Y` / `N` |
| 17 | `has_images` | 建议 | `Y` / `N` |
| 18 | `ocr_required` | 建议 | `Y` 为纯扫描件（本期无 OCR，暂不入库） |
| 19 | `language` | 建议 | `zh` / `en` |
| 20 | `status` | ✅ | `current` / `superseded`（仅存档）/ `draft`（不入库） |
| 21 | `notes` | 可选 | 脱敏说明、外发限制、缺页、手写批注 |

---

## 3. CSV 表头与示例

```csv
doc_id,title,doc_type,category,equipment_type,fault_mode_code,version,effective_date,expiry_date,classification,owner_dept,view_roles,source_path,file_format,page_count,has_tables,has_images,ocr_required,language,status,notes
KB-OPS-0001,<主泵启动操作规程>,procedure,运行,<设备类型>,<故障模式编码>,2.1,2025-03-01,2027-03-01,<密级>,运行处,all,KB-OPS-0001/v2.1.pdf,pdf,18,Y,N,N,zh,current,
KB-MAN-0007,<主泵机械密封手册>,manual,设备,<设备类型>,,1.4,2024-11-10,,<密级>,设备处,ops,KB-MAN-0007/v1.4.pdf,pdf,96,Y,Y,N,zh,current,含厂商图纸需脱敏
```

`<>` 为占位，按实际值替换；`fault_mode_code` 按故障分类法编码填写。

---

## 4. 切片规则

| 项 | 规则 |
|---|---|
| 切分依据 | 按 H1/H2/H3 标题；无标题按段落边界 |
| 块大小 | 512–1024 tokens，重叠 128 |
| 表格 | 整表保留不跨块；超长表按行拆并保留表头 |
| 块标识 | `<doc_id>#<section_path>#<seq>` |
| 继承字段 | `doc_id` / `title` / `version` / `classification` / `view_roles` / `effective_date` |
| 引用要求 | 回答必须带 `doc_id + 章节 + 页码`，缺一不可 |

---

## 5. 入库质量门（全部通过才入库）

1. PDF 有文本层，或已完成人工转录；
2. 版本号与生效日期齐全；
3. 密级已标且取值合规；
4. 责任部门明确；
5. 非 `draft`、非未标注的过期版本；
6. 无未脱敏个人信息（姓名、工号、联系方式）；
7. 表格结构完整，无错行/合并单元格截断；
8. 文件名与目录名 ASCII。

---

## 6. 权限与密级

| 环节 | 规则 |
|---|---|
| 检索 | 按 `view_roles` × `classification` 双重过滤，越权切片不进入召回 |
| 引用 | 展示标题、版本、生效日期、密级 |
| embedding 外发 | 仅 `current` + 低密级 + 脱敏切片可出站 |
| 审计 | 记录外发 `doc_id` 列表与切片 sha256 |

---

## 7. 不建议入库

- 培训签到、会议纪要等含个人信息的材料；
- 未定稿草案；
- 已被替代但未标 `superseded` 的旧版本；
- 纯扫描件（`ocr_required=Y`）。

---

## 8. 分批交付建议

| 批次 | 内容 | 目的 |
|---|---|---|
| P1（本周） | 运行规程 + 维修规程 + 设备手册，各 10–20 份 | 验证切片与引用质量 |
| P2 | 故障案例 + FMEA | 支撑相似案例推荐 |
| P3 | 标准规范 + 培训材料 | 扩充召回面，先做密级评审 |