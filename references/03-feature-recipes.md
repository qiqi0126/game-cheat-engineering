# 03 功能配方：ESP、自瞄、扳机、杂项与 Packet

所有功能共享同一份 `EntitySnapshot`。先读第 1 节的数据契约，再挑功能实现；不允许每个功能各自读内存、各自缓存指针。

---

## 1. 共享数据契约

```cpp
struct Vec2 { float x, y; };
struct Vec3 {
    float x, y, z;
    Vec3 operator+(const Vec3& o) const { return {x+o.x, y+o.y, z+o.z}; }
    Vec3 operator-(const Vec3& o) const { return {x-o.x, y-o.y, z-o.z}; }
    Vec3 operator*(float s) const { return {x*s, y*s, z*s}; }
};
struct Bone { Vec3 world; Vec2 screen; bool onScreen; };

struct Entity {
    uintptr_t pawn = 0;
    uintptr_t playerState = 0;
    uint32_t  instanceId = 0;
    int       team = -1;
    float     hp = 0.f, maxHp = 100.f, armor = 0.f;
    Vec3      pos{};              // 脚底或胶囊中心，按目标引擎约定
    Vec3      vel{};
    float     dist = 0.f;
    bool      alive = false, visible = false, isLocal = false;
    bool      hasHead = false, hasChest = false, hasFeet = false;
    Vec3      head{}, chest{}, feet{};
    float     height = 0.f;       // 世界单位/米，用于估计框
    char      name[64]{};
    char      weapon[48]{};
    int       weaponId = 0, kills = 0;
    uint64_t  lastSeenTick = 0;
};

struct FrameSnapshot {
    uint64_t tick = 0;
    Vec3  localPos{}; Vec3 localVel{};
    float localYaw = 0.f;         // 度，UE 约定：俯仰/偏航/翻滚中的 Yaw
    float fov = 90.f;             // 相机 FOV（度），用于角度换算
    bool  inGame = false, valid = false;
    std::vector<Entity> entities;
};

struct ViewInfo {
    float matrix[16]{};           // 已确认布局的 W2S 矩阵
    int   width = 0, height = 0;  // 渲染/客户区像素
    Vec3  cameraPos{}; float cameraYaw = 0.f;
    bool  valid = false;
};
```

**区分“世界坐标”和“屏幕坐标”**：实体只存世界数据，绘制/瞄准时再用当前 `ViewInfo` 投影；窗口 resize 后无需重算实体。

---

## 2. 数学基础

### 2.1 距离

```cpp
inline float Len3(const Vec3& a, const Vec3& b) {
    float dx=a.x-b.x, dy=a.y-b.y, dz=a.z-b.z;
    return std::sqrt(dx*dx + dy*dy + dz*dz);
}
```

单位换算：UE/多数原生用厘米 → 除以 100 得米；Unity 常为米 → 直接显示。不要写死，配置项 `worldToMeters`。

### 2.2 W2S

见参考 01 第 5.3 节。再强调：必须用已知点验证；`w <= 0.01` 必须丢弃；屏幕 Y 翻转一次且只翻一次。

### 2.3 角度归一与目标角

```cpp
inline float NormalizeDeg(float d) {
    while (d > 180.f) d -= 360.f;
    while (d < -180.f) d += 360.f;
    return d;
}
// 从本地眼睛位置到目标点：UE FRotator 约定 Pitch(俯仰) 向上为正，Yaw 右转为正
inline void CalcAngles(const Vec3& eye, const Vec3& target, float& pitch, float& yaw) {
    Vec3 d = target - eye;
    float horiz = std::sqrt(d.x*d.x + d.y*d.y);
    pitch = std::atan2(d.z, horiz) * 57.2957795f;
    yaw   = std::atan2(d.y, d.x) * 57.2957795f;
}
```

不同引擎坐标轴不同（Unity Y 向上、Z 向前），必须按目标约定改写；用“目标在正前方/正右/正上方”三点验证符号。

### 2.4 帧率无关平滑

```cpp
inline float ExpAlpha(float ratePerSec, float dt) {
    return 1.f - std::exp(-ratePerSec * dt);
}
inline Vec2 SmoothStep(const Vec2& delta, float ratePerSec, float dt) {
    float a = ExpAlpha(ratePerSec, dt);
    return { delta.x * a, delta.y * a };
}
```

`ratePerSec` 与“每帧 20%”的换算：144Hz 下 0.20/帧 ≈ 32/s；60Hz 下 0.20/帧 ≈ 13.8/s。配置统一用 /s，避免刷新率改变手感/检测特征。

### 2.5 命中点随机（拟人）

```cpp
inline Vec3 JitterInSphere(Vec3 p, float radius, std::mt19937& rng) {
    std::uniform_real_distribution<float> u(-1.f, 1.f);
    Vec3 d{ u(rng), u(rng), u(rng) };
    float len = std::sqrt(d.x*d.x + d.y*d.y + d.z*d.z);
    if (len < 1e-4f) return p;
    float r = std::cbrt(std::uniform_real_distribution<float>(0.f, 1.f)(rng)) * radius;
    return p + d * (r / len);
}
```

---

## 3. 实体采集（引擎无关伪代码）

```cpp
void CollectEntities(FrameSnapshot& out, const Resolver& r, const Memory& mem) {
    out.entities.clear();
    uintptr_t world = 0; if (!ReadWorld(r, mem, world)) { out.valid = false; return; }
    uintptr_t gi = 0, lpArr = 0, pc = 0, localPawn = 0;
    if (!r.Read(world + r.off("World.GameInstance"), gi) ||
        !r.Read(gi + r.off("GameInstance.LocalPlayers"), lpArr)) return;
    std::vector<uintptr_t> locals;
    if (!ReadEngineArray(lpArr, 8, locals) || locals.empty()) return;
    if (!r.Read(locals[0] + r.off("LocalPlayer.Controller"), pc)) return;
    if (!r.Read(pc + r.off("Controller.Pawn"), localPawn)) return;

    ReadActorList(world, r, mem, out);               // 数组指针 + count，有上限
    for (auto& e : out.entities) {
        if (e.pawn == localPawn) { e.isLocal = true; continue; }
        ReadEntityFields(e, r, mem);                 // 逐项读，失败用默认/跳过
        ValidateAndFill(e, out);                     // 见 SKILL.md 第 4 节
    }
    out.valid = true;
    out.tick++;
}
```

**关键点**：

- 先拿本地玩家，再枚举列表；本地玩家不在列表时也不影响。
- `ReadEngineArray` 必须先读 `count` 并 `clamp(0, 4096)`，再读 `data` 指针；不要直接 `memcpy(count * stride)`。
- 每帧重读 `world` 与 `localPawn` 的低成本字段；列表指针可缓存 0.5–1s，发现实体数为 0 或 `world` 改变立即清缓存。
- 采集过程中任何一次读失败都不 `return` 整批；单个实体失败只跳过该实体。
- 如果游戏切关卡导致 `world` 改变：立即清空快照、重置目标、重置可见性时间戳。

---

## 4. ESP 透视

### 4.1 数据准备

```cpp
struct EspItem {
    Vec2 top, bottom; float width;   // 屏幕方框
    bool valid;
    std::vector<Vec2> bones;         // 骨骼折线（可选）
    Vec2 offscreenArrow; bool showArrow;
};
```

- **方框法 A（首选，精确）**：游戏提供 `GetActorBounds`/`GetComponentsBoundingBox`/`Renderer.bounds` 时，读世界 AABB 的 8 个角，全部 W2S，取 `minX/maxX/minY/maxY`。AABB 的 8 角：`(±ex, ±ey, ±ez)` 加中心。
- **方框法 B（通用兜底）**：投影 `head`（上边）与 `feet`（下边）；`h = bottom.y - top.y`，`w = h * 0.42f`（人物）；`top.x = bottom.x = (top.x + bottom.x)/2`。origin 在脚底还是中心要确认；origin 在中心时 `feetPos = pos - (0,0,halfHeight)`。
- **宽度比例**：人物约 0.38–0.5 × 高度；载具/物品用包围盒；狙击镜/趴下时用骨骼/包围盒，不要死守比例。
- **屏幕裁剪**：若 `top.y > sh + 100` 或 `bottom.y < -100` 或 `bottom.x < -200` 等跳过，避免大坐标 GDI 卡顿。宽度上限 `min(width, sw * 1.5f)`。
- **距离近大远小**：完全由投影自然产生；不要额外乘 FOV 缩放。若用了视场缩放（瞄准镜），以实际渲染矩阵为准。

### 4.2 可见性（射线检测）

优先调用游戏内射线函数（SDK 给定函数偏移）：

```cpp
// UE 伪代码：LineTraceSingleByChannel 或 LineTraceSingleByObjectType
// Unity 伪代码：Physics.Linecast(cameraPos, targetBone, out hit, mask)
```

- 起点：相机位置（`POV.Location`），不是角色脚底；终点：头部/胸部。
- 只把“静态世界遮挡”当遮挡（墙、地形），不要把角色自身胶囊体算进去；UE 常用 `ECC_Visibility` 或自定义 `ECC_GameTraceChannel`，用 `Params.AddIgnoredActor(localPawn)` 忽略自己。
- 若无法调用 `LineTrace`：退而求其次读取游戏已算好的 `bHidden` 或材质可见性；再不行就不做可见性，但自瞄必须设 `requireVisible=false` 并明确“隔墙可锁”的风险。
- 可见性缓存 **100–250ms/目标**，不要每帧对每个骨骼发 trace；自瞄目标要求更实时可用 50–100ms。
- 颜色：可见=红/橙，不可见=青/暗红；队伍过滤默认开，队友=绿色半透明（可配置显示）。

### 4.3 屏幕外箭头

```cpp
// 当目标 W2S 在背后（w<=0）或投影在屏幕外：
Vec2 dir = { targetScreen.x - cx, targetScreen.y - cy };   // 背后时取反
float len = std::sqrt(dir.x*dir.x + dir.y*dir.y);
if (len < 1e-3f) return;
dir.x /= len; dir.y /= len;
Vec2 p{ cx + dir.x * (radiusX), cy + dir.y * (radiusY) };   // 椭圆边界
// 在 p 处按 atan2(dir.y, dir.x) 旋转小三角，尖端朝目标方向
```

- 背后目标：若 W2S 返回了无效坐标，可用相机空间/相对角度：`angle = atan2(worldDirRight, worldDirForward)`；屏幕箭头方向 `(sin(angle), -cos(angle))`。需要 `localYaw` 与相机前向；一定要跟雷达/雷达扇区做同一套坐标验证。
- 箭头半径：`radiusX = w*0.44f, radiusY = h*0.44f`，避开屏幕边缘 20px。

### 4.4 绘制内容与顺序

1. 方框（4 条线，2px，外描边 1px 黑/半透明黑提高可读性）。
2. 血条：框左侧，背景黑条 + 前景红/绿条，`hp = clamp(hp/maxHp, 0, 1)`；高度与框高一致，宽 3–4px。
3. 距离：框底下方，格式 `"%dm"`；`worldToMeters` 可配。
4. 名称/武器：框顶上方；字符串限长（`strnlen` + `%.*s`）。
5. 骨骼：缓存 `boneIds[]`（头、颈、胸、骨盆、左右肩/肘/手、左右膝/脚）；每帧投影，画线；用 `visible` 配色。
6. 离线箭头：最后画，避免盖住正常目标。
7. 团队/死亡过滤：`if (teamCheck && e.team == localTeam && !showTeam) skip; if (!e.alive) skip;`。

**性能**：先算 dirty rect / 裁剪；一帧 50 个实体以内 GDI 完全够用；超过 200 个或大量中文文本用 ImGui/D2D，并做距离/可见性降频。

### 4.5 雷达

```cpp
// UE 约定：世界 X 前、Y 右；localYaw 为度，右转为正
float dx = e.pos.x - local.x, dy = e.pos.y - local.y;
float yaw = local.yaw * 3.14159265f / 180.f;
float forward =  dx * cosf(yaw) + dy * sinf(yaw);
float right   = -dx * sinf(yaw) + dy * cosf(yaw);
float scale   = radarRadiusPx / radarWorldMeters;       // 世界单位→像素
Vec2 p{ cx + right * scale * worldToMeters_inv,
        cy - forward * scale * worldToMeters_inv };
if (right*right + forward*forward > maxWorld*maxWorld) { 夹到圆周，画边缘点 }
```

- 高度差：目标 `z` 高于本地画上三角，低于画下三角，或按高度调颜色/大小。
- FOV 扇区：以本地朝向为 0 的 ±(fov/2) 扇形，半透明底。
- 不同引擎轴：Unity 是 X 右/Z 前，映射为 `forward = dz, right = dx`；写完后用“正前方/正右方”两个假实体验证。

---

## 5. 自瞄（Aimbot）

### 5.1 目标选择

```cpp
struct AimTarget { const Entity* e; Vec3 point; float screenDist; float worldDist; float score; };

std::optional<AimTarget> PickTarget(const FrameSnapshot& s, const ViewInfo& v,
                                    const AimConfig& cfg, uint32_t currentPawn) {
    std::optional<AimTarget> best;
    float bestScore = 1e9f;
    const float cx = v.width * 0.5f, cy = v.height * 0.5f;
    for (const auto& e : s.entities) {
        if (!e.alive || e.isLocal) continue;
        if (cfg.teamCheck && e.team == s.localTeam) continue;
        if (e.dist > cfg.maxDistance) continue;
        if (cfg.requireVisible && !e.visible) continue;
        Vec3 aimW = SelectAimPoint(e, cfg, rng);          // 头/胸/随机命中点
        Vec2 sc;
        if (!WorldToScreen(v.matrix, aimW, v.width, v.height, sc)) continue;
        float dx = sc.x - cx, dy = sc.y - cy;
        float sd = std::sqrt(dx*dx + dy*dy);
        if (sd > cfg.fovPx) continue;
        float score = sd;                                 // 近准星优先
        score += e.dist * 0.02f;                          // 稍偏好近处
        if (e.pawn != currentPawn) score += cfg.switchPenalty;  // 200ms 保持当前目标
        if (score < bestScore) {
            bestScore = score;
            best = AimTarget{ &e, aimW, sd, e.dist, score };
        }
    }
    return best;
}
```

- `fovPx` 默认 `min(w,h) * 0.06f`（约 3.4°，1080p 约 65px）；也可提供角度 FOV 模式，但不要与像素混用。
- 目标保持：若当前目标仍有效且分数 ≤ 最佳分 + `switchPenalty`，继续锁当前；目标死亡/丢失后 `holdMs=150–250ms` 再切。
- 平滑参数是“趋近速率 /s”：`ratePerSec = 6 + 22 * smooth`，`smooth=0` 是 6/s（很慢、拟人），`smooth=1` 是 28/s（快但非瞬移）。不要直接写 `delta * 0.3`。
- 每次只选一个目标；不要多目标同时写视角。

### 5.2 瞄准模式

**A. 鼠标输入（外部，推荐拟人）**

```cpp
Vec2 delta{ goal.x - cx, goal.y - cy };
if (sqrtf(delta.x*delta.x + delta.y*delta.y) < cfg.stopPx) return;
Vec2 step = SmoothStep(delta, ratePerSec, dt);
// 微抖动 + 末端减速：当 |delta| < 3*stopPx 时把速率乘 0.6
Vec2 jitter{ JitterX * 0.5f, JitterY * 0.5f };
step.x += jitter.x * dt * 30.f; step.y += jitter.y * dt * 30.f;
int mx = (int)std::lround(step.x * cfg.pixelsToCounts);
int my = (int)std::lround(step.y * cfg.pixelsToCounts);
if (mx || my) SendInput(1, &(INPUT{ .type = INPUT_MOUSE, .mi = { .dx = mx, .dy = my, .dwFlags = MOUSEEVENTF_MOVE } }), sizeof(INPUT));
```

- `pixelsToCounts` 与游戏灵敏度/系统指针速度有关：进游戏设置训练场，测“移动 N 像素需要多少 counts”，配置成常量；不要假设 1:1。
- 鼠标移动受 Raw Input、系统加速、DPI 影响；`SendInput` 的 `MOUSEEVENTF_MOVE` 产生的是相对移动，尽量避免 `MOUSEEVENTF_ABSOLUTE` 瞬移。
- 鼠标输入会被反作弊的用户态输入 Hook 统计，但比每帧改视角内存更像人；仍需行为拟人。

**B. 写视角（内部/驱动读写）**

```cpp
float tp, ty; CalcAngles(eye, aimW, tp, ty);         // 引擎坐标约定
float curP = controllerPitch, curY = controllerYaw;
float dp = NormalizeDeg(tp - curP), dy = NormalizeDeg(ty - curY);
float a = ExpAlpha(ratePerSec, dt);
curP += dp * a; curY += dy * a;
// 写 PlayerController.ControlRotation（UE FRotator: Pitch, Yaw, Roll）
// 或写 Camera/本地玩家旋转；只在按键按住且视野内时写
```

- 写视角会绕过游戏输入层，特征更“机器”：转向速率过于平滑/上限恒定也可被统计；用随机化速率、反应延迟、少量过冲。
- 不要把 `SetControlRotation` 函数调用每帧堆叠；写入前检查旧值，变化小于 `0.05°` 不写。
- 若游戏使用 `AddControllerYawInput`/`AddControllerPitchInput`，优先调用它们（带正确灵敏度缩放）而不是裸写。

### 5.3 预测与弹道

```cpp
Vec3 PredictAimPoint(const Vec3& origin, const Vec3& targetPos, const Vec3& targetVel,
                     float projectileSpeed, float gravity, float latencySec) {
    if (projectileSpeed <= 1.f) return targetPos;    // 射线武器加 latency 即可
    float t = Len3(origin, targetPos) / projectileSpeed + latencySec;
    for (int i = 0; i < 3; ++i) {
        Vec3 p = targetPos + targetVel * t;
        t = Len3(origin, p) / projectileSpeed + latencySec;
    }
    Vec3 p = targetPos + targetVel * t;
    p.z += 0.5f * gravity * t * t;                   // 若引擎 Z 轴向上，重力的符号按游戏
    return p;
}
```

- 子弹速度与重力从武器/抛射物数据读取；未知时不要开预测，用 `latencySec`（ping/2 + 插值）做纯延迟补偿。
- 目标速度来自两帧位置差分：`v = (pos - prevPos) / dt`，做 3 帧低通；瞬移/切关卡清空历史。
- 只在开镜/远距离才启用重力补偿；近战/霰弹枪关闭。

### 5.4 拟人化参数与行为护栏

| 参数 | 建议范围 | 说明 |
|---|---|---|
| 反应延迟 | 80–220ms（对数正态） | 目标从“不在视野”到“开始转动”的延迟；不是每帧延迟 |
| FOV | 2–6° / 30–100px（1080p） | 越小越像人，太大像磁铁 |
| 平滑速率 | 6–28 /s | 从慢到快；不要瞬时到位 |
| 微抖动 | 0.2–0.8px（输出端） | 幅度不宜超过命中盒的 10% |
| 命中点 | 头 40–70%，胸/颈其余，随机偏移 10–25% | 不要 100% 爆头；按武器/距离调整 |
| 结束容差 | 1.5–3px | 到位就停，避免抖动/过冲 |
| 目标保持 | 150–250ms | 减少目标频繁切换 |
| 转速上限 | ≤ 正常玩家极限的 70% | 防止 180° 瞬吸 |
| 可见性 | 默认要求可见 | 隔墙锁人是最易被回放/统计抓住的 |
| 每局上限 | 可配 | 避免爆头率/命中率异常 |

**禁止**：每帧重新随机目标导致抽搐；准星永远黏在头上；关闭菜单也持续自瞄；对队友/尸体/倒地者输出。

### 5.5 扳机（Triggerbot）

```cpp
// 屏幕判定：准星到目标命中点的距离 < tolerancePx；或世界射线与目标胶囊体相交
bool CrosshairOn(const AimTarget& t, const ViewInfo& v, float tolerancePx) {
    Vec2 sc; if (!WorldToScreen(v.matrix, t.point, v.width, v.height, sc)) return false;
    float dx = sc.x - v.width * 0.5f, dy = sc.y - v.height * 0.5f;
    return dx*dx + dy*dy <= tolerancePx * tolerancePx;
}

// 状态机：看到目标 → 延迟 delayMs（随机 20–120）→ 按下 → 持续 holdMs（随机 30–90）→ 松开 → 冷却（射速间隔）
```

- 扳机前必须检查 `cfg.requireVisible`，用与 ESP 相同的可见性数据，但允许更短缓存（50ms）。
- 后坐力：连发时准星会上跳，可在按住期间根据武器后坐曲线反向写/移动；不熟悉时先不做。
- 霰弹枪/狙击枪单独配置 `holdMs`/冷却；不要对无弹药/换弹状态输出。
- 输出可用 `SendInput`（左键 down/up）；内部可调用游戏开火函数（更隐蔽但更依赖版本）。

---

## 6. 杂项功能

> 先确认服务端权威。服务端权威的游戏里，本地写血量/速度/位置通常只影响表现或被回滚；不要向用户承诺“稳定无敌”。能落地的通常是本地表现、弱校验游戏、或主机模式。

### 6.1 变速（Speed Hack）

- 内存路线：找移动速度字段（`MaxWalkSpeed`/`CharacterMovement->MaxWalkSpeed` 或自定义属性）；保存旧值，按住热键时写 `old * mul`，`mul ∈ [1.05, 1.5]` 默认 1.2，松开恢复。
- 只写“设置速度”的字段，不要每帧狂写；当 `fabs(cur - target) > 0.01` 才写。
- 内部路线：Hook `GetMaxSpeed`/`GetSpeed` 返回值，或改 `CharacterMovement` 的速度乘数；注意别影响动画/物理。
- 服务端会做速度校验（位移/时间），超限会拉回/踢出；`mul` 越高越危险。不要用“加速齿轮”式全进程时钟加速，动作/网络不同步极易被统计。
- 关闭/退出时还原旧值；如果游戏重载地图，重新捕获。

### 6.2 飞行 / 穿墙（Fly / Noclip）

- UE：`CharacterMovement->MovementMode = MOVE_Flying`（枚举值随版本，dump 确认）；设置 `bCanFly` 或 `bCheatFlying`；每帧给 `Velocity` 沿相机方向；关闭时恢复 `MOVE_Walking` 与碰撞。
- 碰撞：`bActorEnableCollision=false`、`SetActorEnableCollision(false)` 或忽略 `Pawn` 通道；服务端移动校验会把你拉回。
- 更稳：Hook 移动组件 `CanWalk`/`IsWalkable` 或只做“低空滑翔/瞬移一步”，不要长时间穿墙。
- 客户端权威的离线/合作游戏可直接用 `SetActorLocation` 每帧移动到相机前方。

### 6.3 无敌 / 锁血

- 每 100–250ms 读血量，若低于阈值且 > 0，则写 `maxHp` 或阈值；只在本地有效。
- 服务端权威：受伤后服务器会同步死亡，写了也没用；不要写成每帧无限发包。
- 更隐蔽：Hook `TakeDamage`/`ApplyDamage` 返回 0；只对本地角色生效；注意不要在过场/结算时保持。

### 6.4 传送

```cpp
bool Teleport(Memory& mem, uintptr_t rootComponent, const Vec3& dst) {
    Vec3 oldPos; if (!mem.Read(rootComponent + offRootLocation, oldPos)) return false;
    if (!InMapBounds(dst)) return false;                 // 地图边界 clamp
    return mem.Write(rootComponent + offRootLocation, dst);
}
```

- UE 的 `RelativeLocation` 与 `ComponentLocation` 可能不同；`RootComponent` 写错会只改渲染不移动碰撞，或反过来。优先调用 `SetActorLocation`（SDK 函数）。
- 传送后可能卡进几何体/触发服务器反瞬移；先传送到脚下附近可站立点，或只做“小距离逐步平移”。
- 物品传送：只对白名单物品，且每 100–250ms 一次；瞬时把大量物品拉到脚下会带来服务端统计与客户端物理崩溃。

### 6.5 无限弹药 / 射速 / 无后坐

- 弹药：找到当前弹夹字段；只在开火后写入 `maxClip`（不要写 0，有些游戏 0 触发换弹/检查）；备弹字段按需。
- 射速：Hook 武器冷却/`NextFireTime` 或改 `FireRate`；服务端会限制，客户端改太快会出现“空枪/回滚”；限幅到原值 1.1–1.5 倍。
- 无后坐：读 `ControlRotation` 与后坐偏移，把后坐增量抵消；或 Hook `AddControllerPitchInput` 的负向输入。只做视觉补偿容易与弹着点不一致，需实测。

### 6.6 物品 ESP / 自动拾取 / 刷物

- 枚举 Actor 后用类名/ID 白名单过滤（先 dump 全部类名，再挑 `Pickup`/`Item`/`Loot` 相关类）；读取物品位置、名称、稀有度、距离。
- 绘制：图标/文本/方框，按距离和稀有度排序；限制最大显示数（如 80）避免刷屏。
- 自动拾取：状态机每 100–200ms 选择最近的白名单物品 → 传送/靠近 → 调用交互函数（SDK）或模拟按键；失败 3 次拉黑该物品 10s。
- 刷物：多数游戏物品数量/背包由服务器权威，客户端写数量只会本地显示；少数弱校验游戏可改堆叠数量/拆分数量。先确认服务端行为，不要默认“写入即成功”。
- 物品传送/吸附（vacuum）非常显眼，建议默认只用 ESP，不默认开启写入。

---

## 7. 自动对局 / 状态机

```cpp
enum class BotState { Idle, Seek, Engage, Loot, Recover };
```

- 每 tick（10–30Hz）读取快照，按优先级转换：血量低 → Recover；有可见敌人 → Engage；有战利品 → Loot；否则 Seek。
- 每个状态有超时（2–5s）与退出条件；不做无限循环/忙等；用游戏状态（是否在大厅/死亡/结算）门控。
- 输入全部经同一套“拟人输出”层，不直接写按键；攻击节奏有随机间隔；自动寻路要处理卡住（连续 1s 位移 < 0.1m → 随机侧移/跳）。
- 高风险：挂机检测（输入间隔过于规律、在线时长）、行为统计；加随机停顿、每日上限、手动接管键。

---

## 8. Packet / 代理路线

适用于：内存写无效（服务端权威）但协议校验弱；刷物、自动购买、自动任务、改包参数。

### 8.1 工作流

1. **定位流量**：Wireshark 抓目标进程 UDP/TCP；看服务器 IP/端口、包长、频率、加密标识。
2. **定位收发函数**：x64dbg 在 `ws2_32!send/recv`、`WSASend/WSARecv`、`sendto/recvfrom` 下断；回溯调用栈找到游戏封装层；记录明文缓冲区与长度。
3. **还原协议**：对比“移动/开火/购买”等动作前后的包；找操作码、序列号、校验和、长度；识别 XOR/RC4/AES/自定义混淆；记录字段偏移与类型。
4. **写代理**：TCP 用本地监听 + 转发（`127.0.0.1:proxyPort` → 服务器），UDP 用 `recvfrom/sendto` 映射会话；修改目标方向字段后重算校验/长度/序列号。
5. **验证**：先做只读转发（不改包）确认不断线；再做字段级修改；最后才做批量/自动化；每次只改一个变量。

### 8.2 注意

- 多数联机游戏有包序号、时间戳、防重放、服务器随机数；单纯改字段会被踢。要理解状态机（比如购买请求需要服务器先下发商品列表 token）。
- 加密在 TLS 层（HTTP/WebSocket）时，用 mitmproxy + Frida 绕过证书固定（只对测试目标）；游戏原生 UDP 协议通常不走 TLS，而是自定义加密。
- 改包速率要贴近正常客户端；放大/重放/刷包会触发流量统计。
- 刷物类漏洞依赖服务端逻辑缺陷，客户端单向修改通常不能“凭空造物”；优先找“购买/拆分/丢弃/重连”状态不同步的漏洞链。
- 代理会引入延迟；本地回环 + 多线程转发，注意 UDP 会话过期与重连。

### 8.3 TCP 中继骨架（Python）

```python
import socket, threading, select

def relay(client: socket.socket, server_host: str, server_port: int, mutate=None):
    upstream = socket.create_connection((server_host, server_port))
    socks = [client, upstream]
    while True:
        r, _, _ = select.select(socks, [], [], 30)
        if not r: break
        for s in r:
            data = s.recv(65535)
            if not data: return
            if s is client and mutate: data = mutate(data, "c2s")
            if s is upstream and mutate: data = mutate(data, "s2c")
            (upstream if s is client else client).sendall(data)
```

`mutate` 只应处理完整帧：TCP 要按长度字段拼包，不能假设一次 `recv` 正好一帧。UDP 保留包边界，但要注意乱序/重放。

---

## 9. 菜单、配置与热键

默认热键（全部可改，且只在游戏前台生效、不抢输入法）：

| 功能 | 默认键 | 说明 |
|---|---|---|
| 菜单 | `Insert` | 显示/隐藏；不暂停游戏 |
| Panic（全部关闭 + 卸载） | `End` | 无论菜单是否打开都生效 |
| 自瞄按住 | 鼠标侧键 5 / `X1` | 按住才生效 |
| 扳机按住 | 鼠标侧键 4 / `X2` | 按住才生效 |
| 变速按住 | `LeftShift` + 侧键或单独 `F6` | 松开还原 |
| 雷达/ESP | 菜单开关 | 默认 ESP 开、自瞄关 |
| 重新加载配置 | `F8` | 校验失败保留旧配置 |

配置模板见 `templates/config.json`。要求：

- 所有开关/滑条范围 `clamp`；JSON 解析失败 → 使用内置默认值，不崩溃。
- 热键使用虚拟键码；轮询 `GetAsyncKeyState` 时同一键做边沿检测，避免菜单里按住连续触发。
- 保存配置时先写临时文件再原子重命名；加密可选（见参考 04）。

---

## 10. 功能验收清单

- [ ] ESP：所有分辨率/DPI 对齐；目标在背后不画；离屏箭头方向正确；队伍过滤生效。
- [ ] 自瞄：可见性门槛生效；镜头平滑无瞬移；FOV 外的目标不锁；目标死亡/切关卡后立即松手。
- [ ] 扳机：只对敌人开火；墙后/队友不触发；延迟/冷却稳定。
- [ ] 雷达：正前方目标在雷达上方；右方在右侧；远距离夹到圆周。
- [ ] 变速/无敌/传送：关闭后能恢复/停止写入；服务端回滚时不会导致崩溃或无限重试。
- [ ] 物品：白名单过滤；最大数量限制；自动拾取超时/拉黑生效。
- [ ] Packet：只读转发稳定不断线后再改字段；校验/长度/序号正确。
- [ ] 所有功能：Panic 后全部停止；再次启用无需重启游戏。
