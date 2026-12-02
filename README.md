# 野生动物追踪与研究系统

生态学家、野外考察队员和数据分析师共同追踪野生动物活动轨迹，记录行为观测数据，分析种群迁徙规律后按研究周期汇总报告。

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
│   ├── app/routers/evidence.py  佐证册/发表凭据/引用请求接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/evidence.py 原片授权、佐证核对、凭据与引用规则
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
| 物种登记 | `species_register` | 物种档案 | 物种名称、保护等级、分布区域 |
| 追踪设备 | `tracking_device` | 设备档案 | 设备编号、设备类型、佩戴对象 |
| 位置记录 | `location_record` | 位置数据 | 设备编号、经纬度、海拔高度 |
| 行为观测 | `behavior_observe` | 观测记录 | 观测对象、行为类型、起止时间 |
| 栖息地调查 | `habitat_survey` | 调查数据 | 调查区域、植被类型、水源距离 |
| 种群普查 | `population_census` | 普查记录 | 普查区域、目标物种、调查方法 |
| 迁徙路线 | `migration_track` | 迁徙路径 | 追踪个体、起点区域、途经区域 |
| 救护记录 | `rescue_record` | 救护档案 | 救护对象、发现地点、伤病情況 |
| 遗传样本 | `genetic_sample` | 样本档案 | 样本编号、来源个体、样本类型 |
| 巡护记录 | `patrol_record` | 巡护日志 | 巡护路线、巡护人员、发现情况 |
| 影像档案 | `photo_archive` | 影像记录 | 拍摄对象、拍摄地点、影像类型 |
| 研究成果 | `research_output` | 研究产出 | 成果标题、研究主题、作者团队 |
| 威胁评估 | `threat_assessment` | 评估报告 | 评估对象、威胁类别、威胁程度 |
| 装备管理 | `equipment_mgmt` | 装备档案 | 装备名称、装备类型、购入日期 |
| 公众宣教 | `public_education` | 宣教资料 | 资料名称、宣教主题、目标受众 |
| 合作项目 | `cooperation_project` | 项目档案 | 项目名称、合作机构、项目周期 |
| 数据分析 | `data_analysis` | 分析记录 | 分析主题、数据来源、分析方法 |
| 年度总结 | `annual_summary` | 总结报告 | 报告年份、覆盖物种、主要发现 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 佐证册、发表凭据与引用（影像→研究成果）

研究成果的原片佐证不走通用资源表，而由 `app/services/evidence.py` 统一管理三张证据域聚合表
（`photo_grant` 授权、`publication_request` 发表请求/凭据、`citation_request` 引用请求），
它们不出现在运营概览与工作台中，只能通过 `/api/evidence/*` 接口访问。

- 摄影组把影像归档后，用 `POST /api/evidence/grants` 对指定研究稿开放引用；未归档或缺少授权出处会被拒绝。
- 成果编辑在研究成果行点击「佐证册」（`/research_output/:id/evidence`）核对原片及授权出处；
  只有「已归档 + 对本稿授权 + 已核对」的原片才能进入发表凭据。
- 标记发表（`POST .../publication`）时若存在未核对补片，默认保留原申请为「待核」，
  不返回有效凭据；核对后用 `.../publication/continue` 续办原请求。
  也可以 `mode=publish_verified` 只按已核对原片立即发表，未核对补片不会被悄悄计入。
- 发表凭据是发表时刻的不可变快照（片号、授权出处固化）；原片重新归档更换片号
  （`POST /api/evidence/photos/{id}/rearchive`）不影响旧凭据与旧引用。
- 引用端（`POST .../citation`）必须核对发表凭据：已发表可登记，待核则提示等待且不记为已引用；
  发表完成后引用人可对原引用请求 `POST /api/evidence/citation/{id}/continue` 续登记。
- 升级前没有原片凭据的引用仍可打开，片号与授权出处显示「未登记」。
- 工作台研究成果上的通用「标记发表 / 记录引用」动作也委托同一套佐证规则，不能绕过凭据。

后端测试：`python -m unittest tests.test_evidence_flow`（领域流程）与
`python -I tests/http_acceptance.py`（需先启动服务，HTTP 端到端验收）。
