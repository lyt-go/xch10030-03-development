# 文物修复保护档案系统

文物修复师、检测分析师和保护规划师共同管理可移动文物的检测评估、修复方案和预防性保护记录，核验修复效果后按年度汇总保护成果报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 文物登记 | `artifact_register` | 藏品档案 | 藏品编号、藏品名称、年代 |
| 病害评估 | `damage_assess` | 评估记录 | 关联藏品、病害类型、病害程度 |
| 材料分析 | `material_analysis` | 分析报告 | 分析样品、分析方法、成分结果 |
| 修复方案 | `restore_plan` | 方案文档 | 关联藏品、修复目标、修复工艺 |
| 修复实施 | `restore_process` | 实施记录 | 关联方案、操作步骤、使用材料 |
| 修复验收 | `restore_accept` | 验收记录 | 关联方案、验收项目、验收标准 |
| 环境监控 | `env_monitor` | 环境记录 | 监测区域、温度、湿度 |
| 虫霉防治 | `pest_control` | 防治记录 | 监测区域、虫害种类、霉变程度 |
| 展览筹划 | `exhibit_plan` | 展览项目 | 展览名称、展览主题、借展文物 |
| 外借管理 | `loan_out` | 借展档案 | 藏品编号、借用单位、借展项目 |
| 运输记录 | `transport_record` | 运输档案 | 运输任务、文物清单、运输方式 |
| 保险管理 | `insurance_policy` | 保单档案 | 关联文物、保险公司、保险金额 |
| 数字化项目 | `digitize_project` | 采集任务 | 关联藏品、采集方式、分辨率 |
| 图版采集版本 | `plate_capture` | 采集版本 | 采集编号、版本类型(原采集/补拍)、馆内母版路径、对外交付件 |
| 投稿图版清单 | `submission_plate` | 投稿图版 | 清单编号、图号、采集编号、裁切范围、试印出处、制版回执编号 |
| 技艺培训 | `skill_training` | 培训记录 | 培训主题、培训对象、培训讲师 |
| 学术成果 | `research_pub` | 研究成果 | 成果标题、研究领域、作者 |
| 年度报告 | `annual_report` | 保护年报 | 报告年份、保护项目、完成数量 |
| 设备校准 | `equipment_calib` | 计量档案 | 设备名称、设备型号、校准参数 |
| 标准管理 | `standard_reg` | 标准文献 | 标准编号、标准名称、发布机构 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 图版比对与制版回签

前端「图版比对视图」（`/plate-workbench`）与后端 `/api/plate/...` 专门处理投稿用图的
采集签出、图版比对和制版手续，解决「补拍后仍按原稿调阅」的可回查问题。

- **采集版本并存**：同一藏品的原采集与补拍各登记一条 `plate_capture`，母版路径仅馆内调阅。
- **签出固定采集＋裁切**：一张投稿图版必须同时有实际使用的采集编号和裁切范围才能签出，
  签出即锁定原裁切；图号在同一清单内唯一，试印出处随签出自动登记。
- **用图选择不随补拍改变**：编辑审批固定「原裁切」，补拍版本在比对视图中标注「仅校样对照」。
- **母版隔离**：馆内比对视图（`/api/plate/compare`）可见母版路径并标注「仅馆内调阅」；
  下载给刊物的凭据（`/api/plate/credentials`）走字段白名单，服务层二次扫描拦截母版路径，
  前端下载前再断言一次，凭据只含对外交付件。
- **制版按页回执、缺件补齐**：已取得正式制版回执的页面版面锁定；印厂按旧清单回签导致
  缺回执的图版标记「待补齐」。原图回签与补拍同时提交后调用重开工作台接口，
  仅重投缺件图版，已签过的其他页继续有效、不重做；缺件凭印厂原回签「补齐制版」后确认。
- **发表后按原稿调阅**：已发表图版归档后仍指向原采集编号＋原裁切范围，补拍不影响历史凭据。
