# 

# 背景

![Image](https://internal-api-drive-stream.feishu.cn/space/api/box/stream/download/authcode/?code=MjgwNjZkNjQ3ZDU1ZTQ1OWY3ZmI5MDBhMTQyMjE0ZmJfZmZlNmI3ODE4ZWYwZWE3YTg1ZTFkNzQ3MTkxNzc3YzhfSUQ6NzcxOTA4NTQyMTc3ODk2MzY1NF8xNzk3MzAyNTk3OjE3OTczODg5OTdfVjM)

- Most work only share a 'technical' perspective\.

- Some work do share a partial financial perspective \(usually a cost saving perspective\), such as:

    - AgentDiet \| SUPERVISOR AGENT \| MAESTRO \| ILWS \| Wink \| AgentEval

- No existing work share a complete financial perspective \(can be translated into business impact or monetary ROI\)

# 投资回报率定义

对投资回报率（$\text{ROI}$）的评价应围绕一笔特定的投资（Investment），并在其支出与收益所覆盖的完整生命周期 $[0, T]$ 内进行核算。在已发生历史数据口径下，各期现金流按时间跨度 $\Delta t_t$ 与对齐利率 $r$ 换算至当前统一基准时点后，区间 $\text{ROI}$ 定义为：

$\text{ROI}_{[0,T]} = \frac{\sum_{t=0}^{T} \text{Effective Gain}_t - \sum_{t=0}^{T} \text{Effective Cost}_t}{\sum_{t=0}^{T} \text{Effective Cost}_t}$

## 有效回报（$\text{Effective Gain}_t$）

$\text{Effective Gain}_t$ 表示第 $t$ 期经利率与时间跨度换算后的有效回报，由增量营收与增量成本节约两部分加权归因后折算得到：

$\text{Effective Gain}_t = (1 + r)^{\Delta t_t} \Big( \alpha_{\text{rev},t}\,\Delta R_t + \alpha_{\text{save},t}\,\Delta S_t \Big)$

- $\Delta R_t$：第 $t$ 期已发生的增量营收。

- $\Delta S_t$：第 $t$ 期已发生的增量成本节约。

- $\alpha_{\text{rev},t}, \alpha_{\text{save},t}$：第 $t$ 期增量营收与增量成本节约的归因系数，取值范围为 $[0, 1]$。当期对应收益完全由该笔投资带来时取 $1$，无贡献时取 $0$。

## 有效成本（$\text{Effective Cost}_t$）

$\text{Effective Cost}_t$ 表示第 $t$ 期经利率与时间跨度换算后的有效总成本，基于当期总拥有成本（$\text{TCO}_t$）进行时间换算：

$\text{Effective Cost}_t = (1 + r)^{\Delta t_t}\,\text{TCO}_t$

$\text{TCO}_t = O_t + D_t$

- $\text{TCO}_t$：第 $t$ 期未做时间/利率换算的总拥有成本，由当期直接与摩擦成本和当期折旧与摊销成本构成。

- $O_t$：第 $t$ 期当期直接与摩擦成本，指随当期运行、调用、重试/回退/拦截或人工兜底/治理直接发生的成本。

- $D_t$：第 $t$ 期当期折旧与摊销成本，指前期或跨期资产/建设投入按规则分摊到第 $t$ 期的金额；若无额外跨期分摊，则设 $D_t = 0$。

## 时间与利率参数

- $t \in \{0, 1, \dots, T\}$：历史核算周期索引。

- $\Delta t_t$：第 $t$ 期距离当前统一结算时点的时间跨度（以周期为单位）。

- $r$：与时间步长 $t$ 单位对齐的利率参数；不启用利率时间换算时设 $r = 0$。

# 企业工作流

## 定义

我们的分析对象是可能被 AI 转型加速的特定企业工作流，因此我们定义如下四层正交抽象（`Workflow` / `Stage` / `Run` / `Footprint`），以隔离静态结构与动态执行记录，并对齐成本汇总与 E2E 归因：

- **工作流（Workflow, **$w$**）—— 有向无环图（DAG）** 将企业 AI 工作流建模为一个 DAG，用于表达端到端（E2E）业务流转及其中的分支、并行、条件流转与跨部门交接结构。DAG 负责定义合法的执行路径与依赖关系，而不直接承载单次运行的动态状态或执行记录。

- **环节（Stage, **$s$**）—— Workflow 中的静态执行单元**`Workflow` 中具备独立结构定义与权责归属的环节（$s \in \mathcal{S}$），既可以是 AI 主导环节（如模型推理、检索、工具/API 调用、自动校验），也可以是人工/跨部门环节（如人工审核、跨部门交接确认、异常处理/兜底）。`Stage` 仅定义静态能力、接口与部门/系统归属，不直接承载单次运行的动态状态、耗时或执行性质。

- **运行实例（Run, **$\tau$**）—— Workflow 上的一次完整 E2E 执行** 某项具体业务任务或单据在 `Workflow` 上从触发到结束/退出的一次完整 E2E 执行实例（$\tau \in \mathcal{T}_t$）。同一工作流在核算周期 $t$ 内会产生多条 `Run`；`Run` 汇总其下属全部 `Footprint` 的执行成本（$O_{t,\tau} = \sum_{f \in \mathcal{F}_{t,\tau}} o_{t,f}$），并承接该次 E2E 执行对应的增量营收（$\Delta R_{t,\tau}$）、成本节约（$\Delta S_{t,\tau}$）与归因系数（$\alpha_{\text{rev},t,\tau}, \alpha_{\text{save},t,\tau}$）。

- **足迹（Footprint, **$f$**）—— Run 经过 Stage 的单次执行记录** 某条 `Run`（$\tau$）在流转过程中经过某一个 `Stage`（$s$）时生成的单次执行记录（$f \in \mathcal{F}_{t,\tau}$；若同一 `Run` 多次进入或重试经过同一 `Stage`，每次经过均生成对应 `Footprint`）。每条 `Footprint` 记录当期直接与摩擦成本 $o_{t,f}$、耗时、执行性质分类（`productive` / `friction` / `fallback`）及责任部门/系统归属。

## 层级职责与决策分工

为避免把“单次执行成本”误算为“单环节 ROI”，或把局部调优、排序筛选与全局投资准入混为一谈，各层级与优化动作按如下职责分工：

- **周期层 **$\text{ROI}_{[0,T]}$**（投资评价与替换准入）** 汇总周期 $[0, T]$ 内的 $\text{Effective Gain}_t$ 与 $\text{Effective Cost}_t$，回答整笔投入在核算期与折算口径下是否划算，支撑扩量、维持、调整或止损等宏观投资决策。替换准入以 `Run` 的 E2E 净贡献及周期层 $\text{ROI}_{[0,T]}$ 的净收益与约束为依据，而不直接以局部单步表现拍板。

- **运行实例层 ****`Run`****（**$\tau$**）（E2E 表现与跨部门链路评估）** 通过汇总单条 `Run` 的 `Footprint` 成本 $O_{t,\tau}$ 与 E2E 收益归因，对比不同业务路径或跨部门链路的 E2E 完成率、摩擦负担与净贡献，指导优先打通哪条跨部门链路、优化或淘汰哪类分支。

- **足迹层 ****`Footprint`****（**$f$**）（成本拆解、替换展开与摩擦诊断）** 作为动态执行与替换/展开的落点，将单次经过 `Stage` 的成本 $o_{t,f}$ 按执行性质划分为三类：

    - `productive`（正常推进）：完成有效推理、检索、工具调用或状态流转的步骤。

    - `friction`（过程摩擦）：因重试（Retry）、回退（Rollback）、校验失败重跑、超时或循环产生的额外消耗。

    - `fallback`（兜底治理）：因规则拦截、权限/安全限制、人工接管或降级处理产生的消耗。

- **环节层 ****`Stage`****（**$s$**）与排序分工（结构归属与候选排序）**`Stage` 结合责任部门/系统与是否跨部门交接，用于定位摩擦与返工集中在哪一环节或哪道交接点；基于 `Footprint` 摩擦/兜底表现或环节特征形成的优先级排序，用于筛选候选 `Stage` 与确定排查/展开顺序，与最终的替换准入决策分离。



