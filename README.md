# 边卷 · 旧地图装袋封页边角挪位试压

桐塘地图保管组的四名志愿者用仿真旧地图练习封存。纸袋边上的常规压痕均匀，偶发错位容易被整边平均。试压后再测若换了边或换了记号，前后失去可比性。本后端对一边的合成记录建局部邻域，留存挪位措施及沿原边的有序复采，交保管员复核。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://127.0.0.1:18510/health
curl -fsS http://127.0.0.1:18510/openapi.json
```

网关、FastAPI、PostgreSQL 使用 18510、19510、18010。Worker 跑 LOF，Redis 留心跳。环境文件配置口令、端口、JWT 和演示开关。backend/domain 保存业务，backend/migrations 保存外键约束。重复 seed 不动已压校资料。宿主运行需设置 DATABASE_URL、REDIS_URL、JWT_SECRET、PROJECT_ID，运行 uvicorn main:app 和 python -m core.queue_worker。许可见 LICENSE。

| 账号 | 演示密码 | 工作 |
|---|---|---|
| admin | admin-hexin-demo | 审签完成的整边复采 |
| operator | operator-hexin-demo | 录边、检测、挪位复压 |
| viewer | viewer-hexin-demo | 核原始压痕、离群分数和复采历史 |

使用 POST /auth/login 获取 Bearer 凭证。角色见 core/access.py，封边方位见 archive.py 与迁移 010，复采阶段见 repress.py 与迁移 030。

## 复压剧本

1. 11:00 查 GET /bags/BAG-M32 和 GET /edges/TRACK-L14/marks，左边有 12 处带编号折线点。42 cm 处移量 5.6 mm。
2. 11:15 POST /edges/TRACK-L14/inspect，读取 GET /jobs/{id}，确认 42 cm 是最异常点。
3. 11:20 向 POST /edges/TRACK-L14/corrections 提交 ref 和 mark_cm。普通折印不能生成异常挪位单。
4. 11:30 通过 POST /corrections/{ref}/retest 提交 side 和有序 points，每项是 mark_cm、shift_mm。原左边、原序和所有原坐标缺一不可。
5. 11:40 第一遍 42 cm 降到 0.29 mm，但 36 cm 处随挪位发生超差，整边退回。第二遍目标保持在 ±0.50 mm 内，其他点均回到原值 ±0.25 mm。
6. 11:55 管理员 POST /corrections/{ref}/sign，可查两次有序记录和批准者。

## 算法

用边坐标除以 25、挪位量除以 1.5、压痕宽度除以 2、暗份额乘以 2 拼接特征。LOF 比较同一边的五个近邻和各自的可达距离密度，负因子不高于 −1.55 标作异常。追踪记录保存原迹摘要和逐点因子。复压是否交接以原边原点的实测而定。

## 多离群点与基准世代

一条封边可有多处离群，修好一处后按当前检测继续对下一处开单；同一开检基准上允许并存多张压校单（迁移 040 放开 `press_corrections.track_ref` 唯一约束）。

- **开单只认当前离群点**：`POST /edges/{ref}/corrections` 只接受当前生效基准中 `flagged=true` 的点，并把开单时的基准世代冻结到 `press_corrections.opened_baseline_id`。
- **复采沿原边原序**：`POST /corrections/{ref}/retest` 仍要求 side 与原边一致、points 与原折点坐标序列逐一对应；目标点移量须在 ±0.50 mm 内，其余点按**开单时基准快照**的移量验偏移（±0.25 mm），而不是按后来的基准。
- **签单一起生效**：`POST /corrections/{ref}/sign` 在同一事务内取该单最新一次有序复采的移量，拼接原压痕宽度与暗份额重跑同一套 LOF，写入新基准世代（`fold_baselines`/`fold_baseline_points`）并镜像刷新 `fold_inspections`/`fold_outliers`，再把单置为 `signed`。检测抛错则整笔回滚，签单不生效、旧基准照用。
- **同基准两单并发签发**：签单按封边行锁串行。先签的单发布新基准；后签的单得到 `409`（`code=sign_bounced_baseline_superseded`，单进入 `returned`），响应与 `GET /corrections/{ref}` 都带 `target_still_outlier`。目标在新基准中仍离群时，须沿原边原序重新复采（同一单可再交一次 attempt），对齐当前基准后再签；已不必须复采则不再要求。
- **超时重试不新增签单**：对已 `signed` 的单重复 `POST /sign` 幂等返回原签单报告（`sign_replay=true`），不新增单、试次或基准，`signed_at` 与批准者不变。
- **签单接口可查当时与新判结果**：`GET /corrections/{ref}` 返回 `baseline`（开单时基准及逐点分数）、`attempts`/`retests`（各次复采与逐点移量）、`signed_baseline`/`new_outliers`（本单签单新判出的基准与离群点）、`current_baseline`/`current_outliers`/`target_still_outlier`。另有 `GET /edges/{ref}/baselines` 列全部基准世代、`GET /corrections/{ref}/baseline` 查开单快照。

