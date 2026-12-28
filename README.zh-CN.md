# Tool Receipts

Tool Receipts 用 SQLite 保存 Python 工具调用的审批记录和执行结果。进程重启后，已经有回执的操作可以直接读出结果，省去一次重复调用。

[English](README.md) · [故障恢复演示](https://sensmon3.github.io/tool-receipts/?lang=zh) · [LangGraph 示例](tool_receipts/demo.py)

## 读回上一次的结果

需要 Python 3.10 或更高版本。在仓库根目录执行 `python -m pip install .`，然后切到一个空目录运行下面的代码。[LabelDesk](tool_receipts/printer.py) 用另一个 SQLite 文件模拟面单打印服务。

```python
from tool_receipts import Action, Ledger, execute
from tool_receipts.printer import LabelDesk

job = Action("west", "shipment-12", "label", {"order": "A104"})
ledger = Ledger("receipts.sqlite")
printer = LabelDesk("labels.sqlite")

ledger.propose(job, keyed=printer.keyed)
ledger.decide(job, approve=True)

first = execute(ledger, job, printer)
again = execute(Ledger("receipts.sqlite"), job, printer)
assert first.result == again.result == {"label": 1}
assert len(printer.requests()) == 1
```

第二次执行时重新打开了回执库，拿到的仍然是 1 号面单。最后一行检查打印服务只收到过一次请求。

`("west", "shipment-12")` 标识这次操作。沿用这组标识却换了工具或参数，会抛出 `Conflict`。示例直接批准了请求。接到业务里时，等审核人确认后再调 `decide`。

## 工具执行完，回执还没保存

进程在这时退出，能否重试取决于对方服务提供什么保证。

- **支持幂等键**。每次重试都传同一个键。只有当接收方能把操作、键和结果一起提交，并且保留到重试期结束，才设置 `keyed=True`。
- **不支持幂等键**。状态为 `uncertain` 时先查对方记录。确认已执行，用 `reconcile` 补记结果。只有确定上次操作没生效、以后也不会再生效，才能用 `clear_for_retry` 放行重试。一次没查到记录还不够。

[回执库](tool_receipts/ledger.py) 在调用外部服务前会释放写锁。即使租约过期，旧进程的请求也可能送达。运行 `python -m examples.receipt_race` 可以比较[两种先后顺序](examples/receipt-race.json)。新进程先来认领时，回执会标成 `uncertain`，需要人工核对面单。

## 在 LangGraph 里复现

回到仓库根目录，指定一个还不存在的输出目录。不用配置模型或密钥。

```sh
python -m pip install ".[graph,test]"
python -m tool_receipts.demo trial.local
```

打开 `trial.local/index.html` 查看结果。前三组在打印服务写入记录后中止进程。最后一组等本地回执也写完才中止。

| 恢复方式 | 打印请求 | 实际面单数 |
| --- | ---: | ---: |
| 仅从 LangGraph 检查点继续 | 2 | 2 |
| 用相同的幂等键重试 | 2 | 1 |
| 人工查打印记录 | 1 | 1 |
| 读本地回执 | 1 | 1 |

[实验记录](examples/runs.json) · [LangGraph 中断](https://docs.langchain.com/oss/python/langgraph/interrupts) · [持久化执行](https://docs.langchain.com/oss/python/langgraph/durable-execution)

### 手动审批订单

```sh
python -m tool_receipts start desk.local
python -m tool_receipts status desk.local --events
```

先核对订单，再把输出里的 `review_id` 填到下面的 `YOUR_REVIEW_ID`。拒绝订单时用 `deny` 替换 `allow`。

```sh
python -m tool_receipts allow desk.local --review-id YOUR_REVIEW_ID
python -m tool_receipts resume desk.local --events
python -m tool_receipts.doctor desk.local/receipts.sqlite
```

审批编号只用来确认审核人看到的是哪一笔订单，身份验证由接入方负责。指定过 `--order` 或 `--task` 的话，后续命令也要带上相同的值。

`doctor` 只读数据库快照。退出码 `0` 表示事件和回执对得上，仍要单独看 `uncertain` 和 `expired_leases` 的数量。`1` 表示记录不一致，`2` 表示无法读取回执库。

SQLite 文件放在限制访问的本地磁盘上。检查点、审批记录和回复都不会自动过期。同一个图线程只用一个协调进程，并保持系统时钟稳定。

## 测试

执行 `python -m pytest -q`。设置 `RUN_CRASH_LAB=1` 后会加跑中止子进程的用例。单项测试见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 许可

原创代码采用 [PolyForm Noncommercial 1.0.0](LICENSE.md)。协议允许范围以外的商用需另行授权。适用范围和署名见 [NOTICE](NOTICE)。
