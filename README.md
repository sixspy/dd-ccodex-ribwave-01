# 江岸发射台（RibWave）· ribwave-01

**所属领域**：系统与存储  
**子方向**：畸形字节流 · RDS/UECP 广播分组块  
**任务编号**：ribwave-01（切口 1：块校验失败禁入正式播出册，捆绑切口 7/12 争用、14 功率假绿、15 废组混读）

值机登录后，在 RDS 组投喂里推进四块分组，到分组预览核对校验，再看正式播出册、废组匣和发射功率板。

## 既定路线（乙路径，确立后不改口）

**块校验失败禁入正式播出册；失配分组精准剥进废组匣单独持久化计数，同批四块校验全过的合规分组照常写入正式播出册——废组与在播双账分明，不连坐。**

- 裁决只有一个事实源：`PreviewGroup.run()` 产出的 `airable` 与 `reasons`，
  块校验面（`blocks[].ok` / `CRC_FAIL` 判语）、推送回包、正式播出册写入、废组匣退票、
  作曲台「可播/禁播裁决针」全部同源，任一处假绿即验收不过。
- 复现带号 `RW-CRC-01`：28 位自带校验报文任一块校验字节失配（如 A 块校验 `26D→26C`，
  综合征 `0x0FD` ≠ 预期偏移 `0x0FC`），推送后 `on_air=null`、
  `scrap.reason_code="CRC_FAIL"`，`GET /api/studio/on-air` 条数前后零增，
  `GET /api/studio/scrap` 与 `GET /api/studio/stats` 可见持久化退票计数。
- 左右两路编码器（rib01 主编码 / rib02 备编码）并发推同一坏块：
  进程内按库路径的推进锁 + SQLite WAL + `busy_timeout` + 单事务提交保证
  零在播双写、零 `database is locked`、废组票逐张不丢。

## 一键起

```bash
docker compose up -d --build
```

浏览器打开 http://127.0.0.1:15211  
工号 `rib01`，口令 `rib01`（备值 `rib02/rib02`）

收工可见页面（单屏三栏 + 路线横幅）涵盖：**登录条、组块作曲台、带轴时间线、正式播出册、废组匣、发射功率针**；
作曲台顶部有与裁决同源的红/绿「可播裁决针」，两本账标题带持久化计数徽章。

本机不打包镜像时：

```bash
pip install -r requirements.txt
export PYTHONPATH=backend
uvicorn ribwave.app:app --host 127.0.0.1 --port 15211
```

库文件默认在 `data/ribwave.sqlite`（WAL 模式）。容器里用 `RIBWAVE_DB=/data/ribwave.sqlite`。

## 接口

- `POST /api/studio/login` 工号和口令
- `GET /api/studio/me`
- `GET /api/studio/reels?limit=80`
- `POST /api/studio/push` 带号、十六进制、备注（裁决分流：好块入册 / 坏块入废组匣）
- `POST /api/studio/decode` 只预览不写账
- `GET /api/studio/on-air?limit=120`
- `GET /api/studio/scrap?limit=80`
- `GET /api/studio/power`
- `GET /api/studio/stats` 两本账持久计数：`reels_total / on_air_total / scrap_total / crc_fail_total / reject_reasons / route / policy`

所有响应带 `X-RibWave-Ms` 服务端处理耗时头（纯 ASGI 计时中间件）。

## 真实验收（禁止只靠静态读源码）

```bash
# 全量 pytest：18 个用例（含 tests/test_ribwave01.py 的 RW-CRC-01 三面同源、
# 四块逐红、乙路径整批 1 坏 3 好、16 路双编码器争用、stats 计数）
python -m pytest -q

# 一键：pytest + 临时库起真实 uvicorn + 34 项 HTTP 现场验收 + 1000 组拒播压测
PYTHON=python3 scripts/ribwave01_check.sh

# 或先起服务，再分别跑：
python scripts/ribwave01_accept.py            # 34/34：功能、三面同源、争用、持久化
python scripts/ribwave01_pressure.py --total 1000 --workers 16
```

本机 2026-12-12 实测（Python 3.11 / 12 核容器 / 临时 SQLite，PBKDF2 轮次调低不影响拒播路径）：

- `pytest`：**18 passed**。
- `ribwave01_accept.py` 对真实 uvicorn：**34/34 通过**；`RW-CRC-01` 单组拒播客户端耗时中位约 **2.8–5.5 ms**；
  16 路并发同一坏块全部 200、正式册零增、16 张 CRC 废票逐张落库，并发中位约 **66 ms**，压后看板 2–7 ms。
- `ribwave01_pressure.py` 1000 组：顺序高频单组拒播 **p50 ≈ 3.2–6.1 ms**（预算 50 ms 内），
  16 路并发 p50 ≈ **73 ms**、零 5xx/锁错误；后台探针轮询功率板零失败、p95 ≈ 21–48 ms，进程全程可响应；
  进程内 `SubmitReel.push` 裁决+落库 p50 ≈ **0.4–0.7 ms**。
- 跨进程重启同一库后 `stats` 计数与 `RW-CRC-01` / 16 张争用票完整保留，重启后再拒一组口径不变。
- 前端另用 jsdom 加载仓库真实 Vue 构建与四个脚本、桥接真实后端做点击冒烟：**22/22 通过**
  （登录、五面渲染、UI 推坏块红灯+废组计数+正式册零增、UI 推好块绿灯入册、前后端计数一致）。

性能要点：SQLite 开 WAL + `busy_timeout=10s` + `synchronous=NORMAL`；建表 DDL 只在库版本升级时执行；
`DeskConnection` 按线程复用长连接（避免每笔关闭触发 WAL 检查点刷盘，单笔 push 中位从约 18 ms 降到亚毫秒）；
鉴权会话解析改为只读 SQL 带过期判定，不在高频路径做 purge 写事务；推进临界区按库路径进程内串行。

## 目录约定

切口正文在 `backend/ribwave/rds/cuts/`。`backend/ribwave/cuts/` 里的同名文件只转给目录扫描，
方便 `catalog.py` 按文件名发现，不另写一份写死的清单。15 个切口元数据保持 `wired() is False`
（架构测试锁定）；ribwave-01 的实际接线在 `usecases/preview_group.py` + `usecases/submit_reel.py`
+ `repos/*` 的主链路里，不依赖切口桩模块。
