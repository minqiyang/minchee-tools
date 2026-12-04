# CI 提速：owen 的 "How I made our CI 20x faster" 讲解 + Python 量化仓库迁移指南

- 原文：owen（@owengretzinger，Boardy 的 head of engineering），X Article《How I made our CI 20x faster (steal this)》，2026-10-30。链接：https://x.com/owengretzinger/article/2116291924219060319
- 本文的核对日期：2026-10-31。所有 GitHub / 工具文档的事实都在当天对照官方文档、源码或 release 页核对过（链接见文末“来源”）。
- 标记约定：
  - **【原文】** = owen 文章里明确写的。Boardy 的所有数字都是 **作者自报**，没法独立验证。
  - **【核实】** = 我们对照官方文档 / 源码确认过的事实。
  - **【补充】** = 原文没有，是我们为你的场景加的建议或推断。

---

## 0. 先建立几个概念

- **CI (Continuous Integration)**：每次 push 或开 PR，自动在服务器上跑 lint、type check、test、build，告诉你这次改动有没有把东西弄坏。你用的是 **GitHub Actions**。
- **workflow / job / step**：GitHub Actions 的三层结构。一个 workflow 文件（`.github/workflows/*.yml`）里有多个 job；不同 job 默认 **并行**，各自占一台机器；一个 job 里有多个 step，**顺序** 执行。
- **runner**：执行 job 的那台虚拟机。`runs-on: ubuntu-latest` 就是让 GitHub 给你一台它托管的 Linux 机器（GitHub-hosted runner）。
- **一个 job 的时间 = 等待 (queue/wait) + 准备 (setup) + 真正运行 (run)**。
  - wait：从 job 被创建到拿到一台 runner 的时间。
  - setup：checkout 代码、装 Python/依赖、下载数据、起数据库等“开工前”的步骤。
  - run：真正跑 lint / test 的时间。
  - 这个三分法是整篇文章最重要的工具：你必须先知道时间花在哪一段，才知道该用哪种方法。
- **wall-clock time（墙钟时间）**：PR 实际要等多久。并行的 job 里，**最慢的那个** 决定墙钟时间。
- **runner minutes（计费分钟）**：所有 job 用掉的机器时间之和，决定账单。并行能缩短墙钟时间，但通常 **增加** 计费分钟。

### 为什么 agent 时代 CI 更重要（原文开头 + 被引用的推文）

**【原文】** 一年前 Boardy 的 PR 最多要等 40 分钟 CI，现在 2 分钟。他们的每个 PR 都是 coding agent 写的。agent 的循环是：push → 等 CI → 修红色的检查 → 再 push。写代码快了 10 倍，CI 没变快，那瓶颈就是 CI。

原文引用了 Arpit Bhayani 的推文，用 **Amdahl's law** 解释这一点：整体加速比受限于你 **没有** 加速的那部分。设 p = 被加速的那部分工作占总时间的比例，s = 这部分被加速的倍数，则：

整体加速比 = 1 / ((1 − p) + p / s)

例子：写代码占从想法到上线的 30%（p = 0.3），AI 让它快 10 倍（s = 10），整体只快 1 / (0.7 + 0.03) ≈ 1.37 倍。剩下的 70%（其中就包括 CI）没变，所以 CI 变成了主要等待时间。

owen 的做法：把 CI 当成一个产品来做，大部分工作是他用手机在 Slack 里指挥一个内部 agent 完成的。他建议“把这篇文章交给你的 agent，让它对你的 CI 做同样的事”。

### 原文的总表 【原文，作者自报】

| 改动 | 之前 | 之后 |
|---|---|---|
| 换掉 GitHub 默认 runner | 最多等 11 分钟才拿到机器 | 8 秒 |
| Oxlint 替换 ESLint | 2 分钟 | 5 秒 |
| tsc → TypeScript 7 → bun check | 70 秒 | 5 秒以内 |
| 测试文件共享 worker | 每个 shard 100 秒 | 35 秒 |
| 从 main 预热 cache | 一半 PR run 没命中 cache | 1% |

---

## 1. 九个方法逐条讲解

### 方法 1：离开 GitHub 默认 runner

**【原文】**
- 他们的 job 在 GitHub-hosted runner 上，**光等一台机器** 最多要 11 分钟；换成第三方 runner 后 8 秒开始。
- 改法是每个 job 改一行：`runs-on: blacksmith-4vcpu-ubuntu-2204`。他们用 Blacksmith，也提到 Vercel CI、boat.dev 等，说“任何一个都比默认的好”。
- 教训：**所有 job 都要搬，包括很小的**。他们留了两个只跑几秒的小 job 在 GitHub 上，结果这两个成了整条流水线最慢的部分：“一个 5 秒的 job 等 10 分钟机器，就是一个 10 分钟的 job。”
- 只换 runner 这一步，就把 40 分钟降到大约 10 分钟。后面所有方法是剩下的部分。

**为什么能变快**：第三方 runner 排队时间短，CPU 和磁盘通常更快，cache 离机器更近。

**【核实】**
- Blacksmith：先给 **组织 (organization)** 装 GitHub App（文档写的是 organizations only），然后把 `runs-on` 改成 `blacksmith-<N>vcpu-ubuntu-<版本>`。原文的 `ubuntu-2204` 标签仍可用但已 deprecated，推荐 `blacksmith-4vcpu-ubuntu-2404`。x64 价格 $0.004/min（GitHub 2-core 是 $0.006/min），每个计划每月含 3,000 免费分钟。它会透明接管 `actions/cache`，不用改 cache 的写法。
- Vercel CI（2026-10-28 beta）不是 GitHub Actions runner，而是一个独立 CI 系统，基于 Turborepo 的任务图，只跑受影响的任务，适合 JS monorepo，对 Python 仓库意义不大。
- boat.dev：官网只描述“给 AI agent 用的云 VM / sandbox”，**没有** 提到 GitHub Actions runner。原文把它和 CI runner 放在一起，这一点我们没能证实。
- 其他选项（2 vCPU 级别的大致价格）：Depot $0.006/min，Ubicloud $0.00125/min（标签 `ubicloud-standard-2`），RunsOn 是在你自己 AWS 账号里起机器（spot 约 $0.0009/min + 年费 license）。
- GitHub 自己也有 larger runners（更多核），但 **只对 Team / Enterprise Cloud 计划开放**，而且公开仓库也要付费。
- GitHub 文档没有承诺 hosted runner 的排队时间；"等 11 分钟" 是作者自己的经历。

**代价 / 前提**：要花钱，要信任第三方（代码在别人的机器上跑）。Linear 的同类文章还提到：第三方 runner 不在 GitHub 网络里，`actions/checkout` 有时会变慢甚至挂住，他们只好自己写带重试的 checkout。

### 方法 2：用更快的 linter（ESLint → Oxlint）

**【原文】** lint 从 2 分钟降到 5 秒。agent 不会被严格规则烦到，所以“能开的规则全开”，要造一个 agent 逃不出去的 "black hole of success"。

这个说法来自 Matt Pocock 的推文：以前讲 "pit of success"，好的 API、测试、lint 规则把人“拉”向正确写法，但不能太陡，否则人会烦；agent 不会烦，所以可以把压力加到无限大。

**为什么能变快**：Oxlint 是 Rust 写的，ESLint 是 JS 写的，速度差一到两个数量级。

**【补充：Python 对应物】** **Ruff**（Astral 出品，Rust 写的）一个工具同时做 lint 和 format，可替换 Flake8 + 各种插件 + Black + isort。【核实】官方称比 Flake8 / Black 快 10–100 倍（厂商自报），formatter 在 Django / Zulip 上与 Black 输出 99.9% 以上一致，当前版本 0.17.3。

### 方法 3：有更快的 type checker 就换

**【原文】** 一个月内换了三次 type checker。服务端冷启动 type check：tsc 70 秒 → TypeScript 7 用 13 秒 → `bun check` 5 秒以内（CI 用这个）；本地用 tsrs 只要 0.6 秒。他在饭局上看到 Jarred Sumner（Bun 作者）发帖说 `bun check` 快了最多 7 倍，就把帖子贴给 Slack 里的 agent；6 分钟后 agent 给出了在他们仓库上的 benchmark，又过 20 分钟 PR 合并了。

**要点**：工具换代很快，让 agent 在 **你自己的仓库** 上跑 benchmark，再决定换不换。

**【补充：Python 对应物，核实于 2026-10-31】**
- **Pyrefly**（Meta）：2026-05-12 发布稳定版 1.0，现在是 1.4.0。官方称在 PyTorch 上比 mypy / Pyright 快 15 倍（厂商自报）。
- **ty**（Astral）：仍是 **beta**（0.0.95），API 不稳定，任何版本都可能改诊断结果，CI 里必须 **锁死版本号**。官方称比 mypy / Pyright 快 10–100 倍（厂商自报）。
- 如果暂时留在 **mypy**：它默认是 incremental，结果存在 `.mypy_cache`。官方文档建议在 CI 里缓存这个目录，大型代码库可快约 10 倍。
- 代价：换 checker 会出现一批新的 / 不同的报错，需要一次迁移。

### 方法 4：把测试分片 (sharding) 到更大的机器上

**【原文】** 把一个 8 分钟的测试目标拆成 6 个 shard，每个跑在 8 vCPU 机器上，每个 shard 有自己的数据库。关键发现：**更大的机器比更多的 shard 更重要**。每个 shard 的 CPU 大部分花在加载模块上，真正跑测试的时间很少，所以“买的是核，不是 shard”。

- **sharding（分片）**：把测试集切成 N 份，放到 N 个并行 job 里各跑一份，墙钟时间约降为 1/N（再加上每个 shard 都要重复的 setup）。

**【核实 / 补充】**
- Linear 的文章给出了 sharding 的代价：shard 数翻倍，setup 时间也翻倍。他们每个 shard setup 曾要 110–140 秒，8 个 shard 光 setup 就花 15–19 分钟 runner 时间，比测试本身还多。所以 **先把 setup 压下来，再加 shard**。
- GitHub 按 job **向上取整到整分钟** 计费：分成 N 个 job，至少按 N 分钟计费。私有仓库要注意。
- Python 工具：**pytest-split**（0.11.0）根据记录的每个测试耗时，把测试切成耗时相近的 N 组：先 `pytest --store-durations` 生成 `.test_durations` 并提交，CI 里跑 `pytest --splits N --group i`。配合 GitHub 的 `strategy.matrix`；记得设 `fail-fast: false`（默认 true，会因为一个 shard 失败取消其他 shard）。

### 方法 5：不要为每个测试文件重新加载整个应用

**【原文】** Vitest（JS 测试框架）默认给每个测试文件一个全新的 worker，所以每个文件都从头 import 一遍整个 NestJS 应用。设 `isolate: false` 后，每个 shard 从 100 秒降到 35 秒。Linear 也发现了同样的事。代价：测试之间会互相“泄漏”状态。对策：加一个钩子，每个文件结束后重置状态；并且 **告诉 agent 一个测试必须清理什么**。

**【核实：Linear 的做法】** 他们做了一个 opt-in 的 Vitest project 用 `isolate: false`，每个文件要显式加注释才能进入；用 fake timer 或共享状态、无法安全拆开的文件留在隔离模式。这是他们 **单项最大** 的收益：最慢 shard 从约 300–379 秒降到约 195 秒。他们还更新了 agent 的 skill，让 agent 写的新测试默认遵守这个规则。

**【补充：Python 里这个问题长什么样】**
- pytest 默认 **不会** 为每个文件重新 import 模块：Python 每个进程把 import 过的模块缓存在 `sys.modules` 里。用 pytest-xdist 时，每个 worker 进程自己 collect 一遍，所以重的 import 大约是“每个 worker 一次”。这是根据 xdist 文档和 Python import 文档推出来的，不是哪份文档的原话。
- 所以 Python 里对应的浪费通常在别处：
  - **fixture 的 scope 太小**：比如每个测试（`scope="function"`）都重新读一遍大的 parquet / CSV、重新建一次数据库。可改成 `scope="module"` 或 `scope="session"`，代价和 `isolate: false` 一样：状态会泄漏，所以共享的对象最好是只读的，或者每个测试结束后清理。
  - **用 subprocess / `pytest --forked` 跑测试**，每次都重新启动 Python 解释器。
  - **session fixture 在 xdist 下每个 worker 都会跑一次**，不是整个 run 只跑一次（xdist 文档明确写了这一点）。
- 找慢 import：`python -X importtime -c "import 你的包" 2> import.log`。找慢测试：`pytest --durations=20`。

### 方法 6：修 setup（最容易被忽视的一步）

**【原文】** 上周他们服务端测试 job 要 168 秒，现在 74 秒，测试本身几乎没变，**几乎全是从 setup 省出来的**，这部分“没人看（agent 一开始也漏了）”。

最大的收获来自一次 **审计 (audit)**：他让 agent 拉取最近 150 次 run，把每个 job 拆成 waiting、setup、running 三段。结果发现 **一半的测试 job 没有命中依赖 cache**。原因：GitHub 把 PR 的 cache 限定在它自己的分支里，而没有任何东西从 main 生成一份 cache，所以大多数 PR 都是冷启动。这个 bug 存在了一整年，没人发现，因为没人盯着 CI 看；agent 在盯，但它们只会重试，不会去修根本问题。

另外三条：
- 缓存 `node_modules`：恢复 13 秒，替代了 33 秒的安装。
- 用 **blobless clone**（`filter: blob:none`），不要用 shallow clone。shallow 会破坏所有读 git 历史的东西。checkout 从 36 秒降到 12 秒。
- **并发数与核数匹配**：一个 4 vCPU 的 job 同时跑 8 个任务，砍半后一样快，还消灭了一个 flaky test。

他也试过删测试：让 agent 审计服务端全部 20,000 个测试用例，几乎没找到值得删的，“时间本来就不在测试里”。（原文引用的 OpenClaw test-audit skill：它是一个“质量过滤器”，删掉不保护任何独立行为的测试，例如重言式断言、只断言 mock 调用形状的测试、重复覆盖同一契约的测试；每删一个都要记录“还有哪个更强的测试覆盖它”，并明确说 **不要追求删除数量**。）

**【核实：GitHub cache 的规则，这是全文最值得搬走的 bug】**
- **cache**：把上次装好的东西（依赖包、下载的数据）打包存起来，下次用一个 key 取回，跳过重新安装 / 下载。用 `actions/cache` 或 `setup-uv` / `setup-python` 自带的 cache。
- 一个 PR 的 run 可以恢复的 cache：它自己 PR 的、**base 分支**的、**默认分支 (main)** 的。
- PR 的 run **保存** 的 cache 属于 `refs/pull/N/merge`，只有这个 PR 的重跑能用；其他 PR 和 main 都看不见。
- 所以如果 **main 上从来没有 run 保存过 cache**，每个新 PR 都从零开始。“从 main 预热 (seed)”= 有一个在 `push` 到 main 时运行、并 **保存** cache 的 workflow。从 2026-06-26 起，只有 push、schedule、workflow_dispatch 等可信触发器能写 main 的 cache；`pull_request` 只能写它自己的 PR 范围。
- cache 超过 7 天没被访问会被删除；每个仓库默认 10 GB，满了按“最久没访问”先删。PR 每次都存一份新 cache 会把 10 GB 挤满，把 main 的 cache 挤掉。所以 **PR 最好只恢复、不保存**（`actions/cache/restore`、`setup-uv` 的 `save-cache: false`，或 2026-09 新增的 job 级 `cache-mode: read`）。
- 细节：`setup-uv` 只用精确 key 恢复，**没有** `restore-keys` 前缀回退，所以一个改了 `uv.lock` 的 PR 会完全 miss；`actions/cache` 和 `setup-python` 有前缀回退。
- 有意思的对比：owen 说缓存 `node_modules` 有用（13 秒 vs 33 秒），Linear 说 **不要** 缓存 `node_modules`（恢复要 28 秒，按需安装只要 7.5 秒）。结论：cache 不是越多越好，**要测**。

**【核实：blobless vs shallow】**
- **shallow clone**：只下载最近 N 个 commit（`actions/checkout` 默认 `fetch-depth: 1`），最快拿到最新代码，但 `git log`、`merge-base`、基于 git 的版本号（setuptools-scm）会出错。
- **blobless clone**（`--filter=blob:none`）：下载全部 commit 和目录结构，但文件内容 (blob) 按需下载。历史命令能正常用。
- **重要坑**：在 `actions/checkout` 里，`filter` 和 `fetch-depth` 是 **独立** 的。只写 `filter: blob:none` 时 `fetch-depth` 仍是默认的 1，结果是 **既 shallow 又 blobless**。要得到“有完整历史的 blobless clone”，必须同时写 `fetch-depth: 0` 和 `filter: blob:none`。原文没给出他们完整的 YAML。
- 什么时候有用：你本来就设了 `fetch-depth: 0`（因为需要历史）而且 checkout 慢。如果不需要历史，默认 `fetch-depth: 1` 已经是最快的。

### 方法 7：所有东西并行跑

**【原文】** lint、typecheck、build、test 同时跑，PR 的时间 = 最慢那个 job 的时间。然后看最慢的 job 还在干什么：他们的第一个测试 shard 还顺便跑 migration 检查和其他应用的测试，所以它永远最后完成；把这些挪到单独的 job 后省了 2 分钟。

**为什么**：墙钟时间由 **关键路径 (critical path)** 决定，也就是最慢的那条依赖链。缩短非关键路径上的 job 没用。

**【核实：Linear 的补充】** 他们把 7 个小检查（每个都要单独启动 runner、checkout、装依赖）合并成 2 个 job，在 job 内部并发跑，每月省约 87,000 runner 分钟（总用量的 11.8%）。也就是说：**拆分缩短墙钟时间，合并节省计费分钟**，两者要权衡。

### 方法 8：只跑 PR 改到的部分（并且测试“跳过逻辑”本身）

**【原文】** 他们用 `nx affected`（Nx 是 JS monorepo 工具，能算出一次改动影响了哪些项目）让 PR 只测改到的项目，每晚在 main 上跑一次完整测试。然后 **测试跳过逻辑本身**：他们故意对 Nx 隐藏一处服务端改动，结果 6 个 shard 全部跳过测试并报告绿色。现在这种情况会让 run 失败。

原文引用的 Kun Chen 推文还给了三条思路：
1. 平衡 CI 和 CD：CI 保护 main 分支，CD 保护生产环境。能容忍一点延迟的检查可以挪到 CD（他让 CI 跳过大部分 mac / windows 测试，因为 linux 已经覆盖了，CI 快了 15 倍）。
2. 代码模块化，让改动隔离，CI 只跑被改模块的 build / lint / test。
3. 大模块做 **test selection（测试选择）**：只跑覆盖了改动区域的测试。他有一个每晚运行的循环，审计历史测试结果来调准选择规则，CI 快了 20 倍，几乎不漏真问题。

**【核实：GitHub 里“跳过”的两种语义，这里有个大坑】**
- 整个 workflow 因 `on.pull_request.paths` 过滤而 **没启动**：如果它是 required check，会一直 Pending，**阻塞合并**。安全，但烦人。
- workflow 启动了，但某个 job 被 `if:` 跳过（`dorny/paths-filter` 这类做法就是这样）：GitHub 把 skipped 当作 **Success**，**不阻塞合并**。这正是原文“6 个 shard 都跳过、都报绿”的机制。
- 常见对策：只把一个 **gate job** 设为 required check，它 `if: always()` 并检查所有 `needs` 的结果。自己写的 `contains(needs.*.result, 'failure')` **在全部跳过时会放行**；`re-actors/alls-green` 会让任何不在 `allowed-skips` 列表里的跳过都失败（已读源码确认）。
- pytest 自带一个兜底信号：**exit code 5 = 没有收集到任何测试**，step 会失败。不要用 `|| true` 把它吞掉。

**【补充：Python 对应物】**
- 仓库内的路径过滤：`dorny/paths-filter@v4`。
- 测试级选择：`pytest-testmon`（根据 coverage 记录的依赖关系只跑受影响的测试）。【核实】它标为 Beta；在 coverage 下运行时不收集数据；不跟踪静态文件和外部服务的变化；维护者没有官方 CI 指南。对“改了数据文件就要重跑”的量化研究不太可靠，建议只在本地用。

### 方法 9：每次 push 之前在本地跑检查（用 hook，不用文档）

**【原文】** 他们的 **pre-push hook** 对改动的文件跑 format、lint、typecheck，不到 9 秒。agent 在本地遇到类型错误几秒就修好，而不是等 CI。要写成 hook，**不要只在 AGENTS.md 里写一行**，因为 agent 会跳步骤（他引用的推文说：长会话里 agent 大多数时候会忽略 CLAUDE.md / AGENTS.md）。

- **git hook**：git 在特定动作（commit、push）前自动执行的脚本。pre-push hook 失败时 push 会被拒绝，agent 绕不过去（除非它用 `--no-verify`）。

**【补充：Python 对应物】** `pre-commit` 或它的 Rust 重写版 **prek**（兼容同一个 `.pre-commit-config.yaml`，官方称快数倍，CPython、FastAPI、Ruff 等在用）。在 hook 里放 `ruff check`、`ruff format --check` 和 type checker。

### 代价与下一步

**【原文】** CI 账单从每月 $230 涨到 $4,300（约 19 倍），但他认为这是“让 agent 变快最便宜的钱”。现在 CI 只要 2 分钟，最慢的环节变成了 **他自己点 merge**，所以下一个要解决的瓶颈是“我自己”。

**【补充：对学生的意义】** 这个 19 倍主要来自付费 runner 和更多 / 更大的机器。下面的清单会把 **免费** 的方法放在前面。

---

## 2. 迁移到你的场景：Python 量化 / 数据研究仓库

### 2.1 先了解你的“预算”【核实】

- GitHub 标准 `ubuntu-latest` runner：
  - **公开仓库**：4 vCPU / 16 GB 内存，**免费、不限分钟**。
  - **私有仓库**：2 vCPU / 8 GB 内存，消耗每月的免费额度，超出按分钟收费。
- GitHub 现在用美元表示免费额度：Free 计划 $12/月，Pro $18/月。如果你领了 Student Developer Pack（它送 GitHub Pro），个人仓库就有 $18/月；按 Linux 2-core $0.006/min 折算约 3,000 分钟（这是折算出来的，不是 GitHub 原话）。如果仓库在课程或团队的 organization 下，用的是那个 organization 的额度。
- 粗算：私有仓库里一次 50 分钟的 CI，约 60 次就用完一个月的额度。
- Blacksmith 要求组织账号才能安装；它每个计划含 3,000 免费分钟。

### 2.2 你的 40–60 分钟大概花在哪（先猜，再测）

【补充】Python 量化研究仓库常见的大块时间：
1. **下载数据**：每次 CI 都从 API / 网络拉价格、基本面数据。
2. **装依赖**：pip 从头装 pandas / numpy / scipy / statsmodels / 可能还有 torch，不命中 cache。
3. **慢测试**：完整回测、全样本因子计算、每个测试重新读大文件。
4. **串行**：lint、type check、test 全在一个 job 里顺序跑。
5. 私有仓库的 runner 只有 2 核，`pytest -n auto` 并发开得过多反而更慢 / 更 flaky。

但 owen 的经验是：**不要猜，先测**。他的 bug 藏了一年。

### 2.3 优先级清单（按“收益 / 成本”排序）

| 优先级 | 做什么 | 来源 | 成本 | 预期收益（经验估计，以测量为准） |
|---|---|---|---|---|
| **P0** | 审计最近 50–150 次 run，把每个 job 拆成 wait / setup / run，再把 setup 拆到每个 step | 原文方法 6 | 免费，半小时 | 决定后面做什么，最重要 |
| **P1** | 依赖 cache：换成 `uv` + `setup-uv` cache；**main 上 push 时保存，PR 只恢复** | 原文方法 6 + 核实 | 免费 | 装依赖从几分钟降到十几秒 |
| **P1** | 数据不要在 CI 里实时下载：测试用小的固定样本数据（fixture）提交进仓库；网络调用用录制回放（`pytest-recording`）；用 `pytest-socket` 禁止测试联网；真的需要大数据时用带日期的 cache key | 【补充】原文没有 | 免费 | 量化仓库里往往是最大的一块 |
| **P1** | `concurrency` + `cancel-in-progress: true`：同一个 PR 新 push 时取消旧 run | 【补充】原文没有 | 免费 | agent 频繁 push 时省大量排队和额度 |
| **P1** | 如果研究仓库可以公开：公开仓库的 runner 是 4 核且不限分钟 | 【补充】 | 免费，但要考虑数据授权和研究成果是否能公开 | 核数翻倍、不再担心额度 |
| **P2** | 拆成并行 job：lint、type check、test 各一个；把附带的杂事移出最慢的 job | 原文方法 7 | 免费（公开仓库）/ 略增分钟（私有） | 墙钟时间 = 最慢 job |
| **P2** | 快工具：Ruff 替代 flake8/black/isort；type checker 换 Pyrefly（稳定）或 ty（beta，锁版本），或至少缓存 `.mypy_cache` | 原文方法 2、3 的对应 | 免费，需一次迁移 | lint/type 从分钟级降到秒级 |
| **P2** | 慢测试治理：`pytest --durations=20` 找最慢的；扩大昂贵 fixture 的 scope（注意清理）；把完整回测类测试标成 `@pytest.mark.slow`，PR 上跑 `-m "not slow"`，每晚在 main 上跑全部 | 原文方法 5、8 的思路 +【补充】 | 免费 | 常见是最大收益之一 |
| **P2** | `pytest-xdist`：`-n` 设成机器核数（私有 2、公开 4），不要超过 | 原文方法 6（并发匹配核数） | 免费 | 测试阶段接近按核数缩短 |
| **P3** | pre-push hook（prek / pre-commit）：ruff + type check，只查改动文件 | 原文方法 9 | 免费 | 减少“push → 红 → 再 push”的轮数 |
| **P3** | 路径过滤：只改 docs / notebook 的 PR 跳过测试；用 gate job + `alls-green`；规则要 **保守**（改了 `src/`、`tests/`、`pyproject.toml`、`uv.lock`、`conftest.py`、`.github/` 一律全跑）；每晚全量 | 原文方法 8 | 免费，但有“假绿”风险 | 视仓库而定 |
| **P4** | 换更快的 runner（Blacksmith 等）或 GitHub larger runner | 原文方法 1 | **付费** / 需组织账号 | 主要省排队时间和 CPU 时间 |
| **P4** | 跨 job 分片（`pytest-split` + matrix），优先用更大的机器而不是更多 shard | 原文方法 4 | 私有仓库按 job 向上取整计费，**费钱** | 测试很长且 setup 已经很短时才值得 |
| **P5** | 让 agent 审计测试质量（参考 OpenClaw test-audit 的原则） | 原文方法 6 末尾 | 免费 | owen 实测几乎没收益，最后再做 |

关于 checkout：只有当你 **需要 git 历史**（比如 setuptools-scm 版本号）而设了 `fetch-depth: 0` 时，才加 `filter: blob:none`。否则默认的 shallow clone 已经最快。

**数据安全提醒【核实 + 补充】**：Actions cache 能被任何能开 PR 的人读到（包括公开仓库的 fork PR）。**不要把有授权限制的付费行情数据放进公开仓库的 cache**，也不要把 API key 放进被缓存的路径或录制文件里（vcrpy 用 `filter_headers` / `filter_query_parameters` 过滤）。

---

## 3. 可复用的“CI 提速检查清单”（可以直接交给 agent）

> 把下面整段交给 agent。要求它 **先只读、先测量、先汇报**，得到你同意后再改。

```text
目标：把这个仓库的 GitHub Actions CI 墙钟时间降到最低，同时不降低检查的可靠性。
规则：先测量，再改；每一步改完都重新测量并报告前后对比；不要删除检查或测试来“变快”；
不要使用 `|| true` 或 continue-on-error 掩盖失败；不要 push 或合并，先给我看 diff。

阶段 A：测量（只读）
[ ] A1 用 gh 拉取最近 50–150 次 workflow run，对每个 job 计算 wait（started_at − created_at）、
       总时长，并对每个 step 计算中位数和 p90 时长。按 job 和 step 输出排序表。
[ ] A2 标出：排队时间 > 30 秒的 job；setup 类 step（checkout、setup-python/uv、install、
       下载数据、起数据库）占 job 时长的比例；关键路径上最慢的 job。
[ ] A3 检查 cache 命中率：对每个 cache step 统计 cache-hit=true 的比例，分别看 push 到 main
       和 pull_request 的 run。确认 main 上是否有 run 在保存 cache。
[ ] A4 本地跑 `pytest --durations=30` 和 `python -X importtime -c "import <包>"`，列出最慢的
       测试和 import。
[ ] A5 列出测试里所有联网 / 下载数据的位置。
[ ] A6 汇报：时间分布、前 3 个瓶颈、建议的改动顺序、每项预估节省时间。等我确认。

阶段 B：免费的改动（逐项做，逐项测）
[ ] B1 依赖：用 uv + uv.lock；setup-uv 锁到完整版本或 SHA；push 到 main 时保存 cache，
       pull_request 只恢复（save-cache: false）。
[ ] B2 加 concurrency 分组，cancel-in-progress: true（只对 PR，不对 main 的 push）。
[ ] B3 数据：测试改用仓库内的小 fixture 数据；网络调用改为录制回放；加 pytest-socket 禁止
       测试联网；确实需要的大数据用带日期的 cache key，只在 schedule / push 到 main 时保存。
[ ] B4 拆 job：lint、typecheck、test 并行；把与测试无关的杂事移出最慢的 job。
[ ] B5 工具：ruff check + ruff format --check；type checker 用 Pyrefly 或锁版本的 ty，
       或缓存 .mypy_cache（key 不要包含 github.sha）。
[ ] B6 pytest-xdist，-n 等于 runner 的核数；如出现 flaky，先降并发数再查原因。
[ ] B7 昂贵 fixture 改为 module/session scope，并保证只读或测试后清理；把最慢的端到端 /
       完整回测测试标为 slow，PR 只跑 not slow，nightly（schedule）在 main 上跑全部。
[ ] B8 pre-push hook（prek 或 pre-commit）：ruff + type check，只查改动文件，目标 < 10 秒。
[ ] B9 只有在需要 git 历史时才用 fetch-depth: 0，并加 filter: blob:none。

阶段 C：有风险或付费的改动（单独征求同意）
[ ] C1 路径过滤 + 单一 required gate job（re-actors/alls-green，明确 allowed-skips）；
       故意构造一个“应该触发测试但被过滤掉”的改动，确认 gate 会失败；保留 nightly 全量。
[ ] C2 第三方 runner 或 larger runner：先在一个 job 上试，比较时长和每月费用。
[ ] C3 pytest-split + matrix 分片：先确认 setup 已经很短；fail-fast: false；定期刷新
       .test_durations；比较“更大机器 + 少 shard”和“小机器 + 多 shard”。

完成标准：给出改动前后（至少 10 次 run）的 PR 墙钟时间中位数和 p90、每月 runner 分钟估计、
cache 命中率，以及仍未解决的瓶颈。
```

---

## 4. 示例 YAML 片段

> 这些片段按 2026-10-31 核实过的文档写成，但 **没有在真实仓库里跑过**。版本号：`actions/checkout@v7`、`actions/cache@v6`、`actions/setup-python@v7`；`astral-sh/setup-uv` 从 v8 起 **没有** 浮动的 `@v10` 标签，必须写完整版本或 SHA。

### 4.1 主 workflow：并行 job + uv cache（main 保存、PR 只恢复）+ 取消旧 run + gate

```yaml
# .github/workflows/ci.yml
# 前提：dev 依赖里有 ruff、pyrefly（或 mypy/ty）、pytest、pytest-xdist；
# pyproject.toml 里注册了 slow marker（见 4.4），否则 -n 和 -m "not slow" 会报错。
name: ci
on:
  pull_request:
  push:
    branches: [main]

concurrency:
  group: ${{ github.workflow }}-${{ github.head_ref || github.run_id }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@68559e99cc807c1eb7e9238fd43a15bba460eec2 # v10.3.3
        with:
          enable-cache: true
          save-cache: ${{ github.event_name == 'push' }}   # 只有 main 的 push 保存
      - run: uv sync --locked --dev
      - run: uv run ruff check --output-format=github .
      - run: uv run ruff format --check .

  typecheck:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@68559e99cc807c1eb7e9238fd43a15bba460eec2 # v10.3.3
        with:
          enable-cache: true
          save-cache: ${{ github.event_name == 'push' }}
      - run: uv sync --locked --dev
      - run: uv run pyrefly check        # 或: uv run mypy . / 锁版本的 ty

  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@68559e99cc807c1eb7e9238fd43a15bba460eec2 # v10.3.3
        with:
          enable-cache: true
          save-cache: ${{ github.event_name == 'push' }}
      - run: uv sync --locked --dev
      # 私有仓库 runner 是 2 核，公开仓库是 4 核；-n 不要超过核数
      - run: uv run pytest -n 2 -m "not slow" --durations=20

  gate:                     # 只把这个 job 设为 branch protection 的 required check
    if: always()
    needs: [lint, typecheck, test]
    runs-on: ubuntu-latest
    steps:
      - uses: re-actors/alls-green@release/v1
        with:
          jobs: ${{ toJSON(needs) }}   # 任何 job 失败、取消或意外跳过，gate 都失败
```

### 4.2 每晚在 main 上跑全部测试（包括 slow）

```yaml
# .github/workflows/nightly.yml
name: nightly
on:
  schedule:
    - cron: "0 9 * * *"     # UTC 时间
  workflow_dispatch:
jobs:
  full-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@68559e99cc807c1eb7e9238fd43a15bba460eec2 # v10.3.3
        with:
          enable-cache: true
      - run: uv sync --locked --dev
      - run: uv run pytest -n 2 --durations=30
```

### 4.3 市场数据 cache：按日期命名，只在可信触发器上保存

```yaml
      - id: date
        run: echo "today=$(date -u +%F)" >> "$GITHUB_OUTPUT"
      - uses: actions/cache/restore@v6
        id: mkt
        with:
          path: data/cache
          key: mkt-prices-${{ steps.date.outputs.today }}
          restore-keys: |
            mkt-prices-
      - run: uv run python scripts/fetch_data.py --only-missing   # 你自己的增量下载脚本
      - if: github.event_name != 'pull_request' && steps.mkt.outputs.cache-hit != 'true'
        uses: actions/cache/save@v6
        with:
          path: data/cache
          key: mkt-prices-${{ steps.date.outputs.today }}
```

注意：cache 7 天不用就会被删，所以要有 schedule 或 main 上的 push 定期刷新；公开仓库不要缓存有授权限制的数据。

### 4.4 测试离线运行（pyproject.toml）

```toml
[tool.pytest.ini_options]
addopts = "--disable-socket --allow-hosts=127.0.0.1"   # 需要 pytest-socket
markers = ["slow: 完整回测等慢测试，PR 上默认不跑"]
# 用 pytest-recording 录制网络请求：本地 pytest --record-mode=once 录制，
# CI 默认 record mode 是 none，不会发真实请求。
```

### 4.5 pre-push hook（.pre-commit-config.yaml，prek 和 pre-commit 都读这个文件）

```yaml
default_install_hook_types: [pre-push]
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.17.3
    hooks:
      - id: ruff-check
        stages: [pre-push]
      - id: ruff-format
        stages: [pre-push]
```

安装：`prek install`（或 `pre-commit install`）。`default_install_hook_types` 和 `stages` 是 pre-commit 的配置项；prek 声称兼容同一配置，这一点按兼容性推断，没有单独验证。

### 4.6 测量脚本：把 job 拆成 wait / 各 step 时长（阶段 A1）

```bash
gh run list --workflow ci.yml --limit 100 --json databaseId --jq '.[].databaseId' > runs.txt
```

```python
# ci_timing.py —— 在仓库目录下运行：python ci_timing.py
import json, subprocess, statistics
from collections import defaultdict
from datetime import datetime

def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None

wait, total, steps = defaultdict(list), defaultdict(list), defaultdict(list)
for rid in open("runs.txt").read().split():
    out = subprocess.check_output(
        ["gh", "api", f"repos/{{owner}}/{{repo}}/actions/runs/{rid}/jobs?per_page=100"])
    for j in json.loads(out)["jobs"]:
        c, s, e = ts(j["created_at"]), ts(j["started_at"]), ts(j["completed_at"])
        if not (c and s and e):
            continue
        wait[j["name"]].append((s - c).total_seconds())
        total[j["name"]].append((e - s).total_seconds())
        for st in j.get("steps", []):
            a, b = ts(st.get("started_at")), ts(st.get("completed_at"))
            if a and b:
                steps[(j["name"], st["name"])].append((b - a).total_seconds())

med = statistics.median
for name in sorted(total, key=lambda n: -med(total[n])):
    print(f"{name}: wait {med(wait[name]):.0f}s, run {med(total[name]):.0f}s (n={len(total[name])})")
for (job, step), v in sorted(steps.items(), key=lambda kv: -med(kv[1]))[:25]:
    print(f"  {med(v):6.0f}s  {job} / {step}")
```

（`gh api` 会把 `{owner}/{repo}` 自动替换成当前仓库；脚本没有在真实仓库上跑过。）

---

## 5. 一句话总结

先 **测量**（wait / setup / run），再按“免费且收益大”的顺序做：**cache 从 main 预热 + 数据不在 CI 里下载 + 取消旧 run + 并行 job + 快工具 + 慢测试分层**；最后才考虑付费 runner 和分片。每次只跳过测试都要有 gate 和 nightly 全量兜底，防止“全绿但什么都没测”。

---

## 来源

- owen 原文：https://x.com/owengretzinger/article/2116291924219060319
- Linear《AI coding has made CI a bottleneck, so we reworked ours to keep up》：https://linear.app/now/ci-bottleneck-reworked
- OpenClaw test-audit skill：https://github.com/openclaw/openclaw/blob/main/.agents/skills/test-audit/SKILL.md
- GitHub cache 访问规则：https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching
- 只读 cache（2026-06-26）：https://github.blog/changelog/2026-06-26-read-only-actions-cache-for-untrusted-triggers/
- cache-mode（2026-09-10）：https://github.blog/changelog/2026-09-10-control-github-actions-cache-access-with-cache-mode
- actions/checkout：https://github.com/actions/checkout
- partial / shallow clone：https://github.blog/open-source/git/get-up-to-speed-with-partial-clone-and-shallow-clone/
- 跳过的 required check：https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/collaborating-on-repositories-with-code-quality-features/troubleshooting-required-status-checks
- re-actors/alls-green：https://github.com/re-actors/alls-green
- dorny/paths-filter：https://github.com/dorny/paths-filter
- concurrency：https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency
- setup-uv：https://github.com/astral-sh/setup-uv （v8 起无浮动标签：https://github.com/astral-sh/setup-uv/releases/tag/v8.0.0）
- uv cache：https://docs.astral.sh/uv/concepts/cache/
- Ruff：https://docs.astral.sh/ruff/
- ty：https://github.com/astral-sh/ty
- Pyrefly 1.0：https://pyrefly.org/blog/v1.0/
- mypy 远程 cache：https://mypy.readthedocs.io/en/stable/additional_features.html
- prek：https://github.com/j178/prek
- pytest-xdist：https://pytest-xdist.readthedocs.io/en/stable/
- pytest-split：https://github.com/jerry-git/pytest-split
- pytest-testmon：https://testmon.org/
- pytest exit codes：https://docs.pytest.org/en/stable/reference/exit-codes.html
- pytest-recording：https://github.com/kiwicom/pytest-recording
- pytest-socket：https://pypi.org/project/pytest-socket/
- GitHub-hosted runner 规格：https://docs.github.com/en/actions/reference/runners/github-hosted-runners
- GitHub Actions 计费：https://docs.github.com/en/billing/concepts/product-billing/github-actions 和 https://docs.github.com/en/billing/reference/actions-runner-pricing
- Blacksmith：https://docs.blacksmith.sh/introduction/quickstart 和 https://www.blacksmith.sh/pricing
- Vercel CI：https://vercel.com/blog/introducing-vercel-ci
