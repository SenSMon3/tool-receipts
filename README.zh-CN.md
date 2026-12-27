# tool-receipts

用 SQLite 保存 LangGraph 工具调用的审批记录和回执。进程重启后，能查到回执就直接用上次的结果。遇到无法确认的调用，先核实再重试。

[故障回放](https://sensmon3.github.io/tool-receipts/?lang=zh) · [运行记录](examples/runs.json) · [English](README.md)

示例里，打印服务接到订单后，调用它的进程突然退出。这里用独立的 SQLite 数据库模拟打印机，写入一行算打印一张面单。

| 恢复方式 | 打印请求 | 面单数 | 重启后的操作 |
| --- | ---: | ---: | --- |
| 只用 LangGraph 检查点 | 2 | 2 | 打印服务把重试当成了新订单。 |
| 打印服务按幂等键去重 | 2 | 1 | 再请求一次，拿到原来的面单。 |
| 人工核实 | 1 | 1 | 先查打印记录，再补记结果。 |
| 本地已有回执 | 1 | 1 | 节点直接读 SQLite 里的结果。 |

## 复现实验

需要 Python 3.10 或更新版本。输出目录 `trial.local` 必须是新目录。实验不需要打印机、模型或密钥。

~~~sh
python -m pip install -e ".[graph,test]"
python -m tool_receipts.demo trial.local
~~~

打开 `trial.local/index.html` 看结果，也可以把 `trial.local/runs.json` 和[仓库里的记录](examples/runs.json)对照。

[实验脚本](tool_receipts/demo.py)会先后启动九个短时进程。前三组在打印服务写入记录后以状态码 86 退出，最后一组先存好本地回执，再以状态码 87 退出。父进程会核对退出码、请求数、面单数和日志状态。

第一组省去了审批步骤。其余三组都会在 [LangGraph 的中断点](https://docs.langchain.com/oss/python/langgraph/interrupts)暂停，由脚本自动批准示例订单。

## 手动审批

~~~sh
python -m tool_receipts start desk.local
python -m tool_receipts status desk.local --events
~~~

核对订单，把输出里的 `review_id` 填进下一条命令。

~~~sh
python -m tool_receipts allow desk.local --review-id YOUR_REVIEW_ID
python -m tool_receipts resume desk.local --events
~~~

拒绝待审订单用 `deny`。改了 `--task` 或 `--order` 的默认值后，每条命令都要传相同的值。任务 ID 相同但参数不同会报冲突。

审批 ID 保证这次决定对应的是你刚才看到的内容。审批人身份仍需由应用验证。

## 在 LangGraph 之外使用

~~~python
from tool_receipts import Action, Ledger, execute
from tool_receipts.printer import LabelDesk

job = Action("west", "shipment-12", "label", {"order": "A104"})
desk = LabelDesk("labels.sqlite")
ledger = Ledger("receipts.sqlite")
ledger.propose(job, keyed=desk.keyed)
ledger.decide(job, approve=True)  # the caller has approved this exact job
print(execute(ledger, job, desk).result)
~~~

[接收端接口](tool_receipts/runner.py)包含工具名、`keyed` 标记和 `send` 方法。只有接收端能把业务操作、幂等键和结果一起原子提交，并把记录保留到重试窗口结束，才能启用 `keyed`。同一笔业务的每次尝试都得用同一个键。

[回执库](tool_receipts/ledger.py)在调用工具之前就释放了 SQLite 写锁。旧进程没法覆盖新回执，却仍有可能把请求发到打印机。因此要自动重试，还得靠接收端按键去重。

### 接收端不支持幂等键时

请求超时后，先查接收端的记录。确认已经执行过就用 `reconcile` 补记结果。只有另行确认上次调用没有生效、以后也不会生效时，才能用 `clear_for_retry` 允许重试。只查了一次没找到记录，还不能下这个结论。

可以运行 `python -m examples.receipt_race` 复现。模拟打印机接单后先不返回。两个 SQLite 连接共用一个测试时钟，到第 101 毫秒时，100 毫秒的租约已经过期。

- 如果先收到回复，回执状态会变成 `done`。
- 如果另一个进程先来领取任务，回执会变成 `uncertain`。原进程提交结果时收到 `Stale`。脚本查过打印记录后，用 `reconcile` 补记结果。

[两次运行](examples/receipt-race.json)都只打了一张面单。这里的打印机不支持幂等键。

## 检查回执库

`python -m tool_receipts.doctor desk.local/receipts.sqlite` 只读一次数据库快照，输出各项计数。可以不装 LangGraph。检查时不会恢复任务，也不会调用打印机。

| 退出码 | 含义 |
| --- | --- |
| `0` | 日志和回执状态、尝试次数、接收端策略相符。仍需单独查看 `uncertain` 和 `expired_leases`。 |
| `1` | 记录互相矛盾，或有事件找不到对应的回执。 |
| `2` | 无法按回执库格式读取文件。 |

### 存储和测试

LangGraph 用 `graph.sqlite` 保存待执行节点。审批和投递分属两个节点，每一步都等检查点写完再继续。每个图线程由一个进程协调。请用本地磁盘，并保持系统时钟稳定。检查点、审批记录和工具回复可能包含敏感信息，请放在受保护的目录里。程序不会定期清理这些数据。

运行 `python -m pytest -q` 做快速测试。设置 `RUN_CRASH_LAB=1` 后还会测试进程退出。[状态测试](tests/test_audit.py)覆盖 54 种三步操作序列，包括回复丢失和租约到期。

[LangGraph 持久化执行](https://docs.langchain.com/oss/python/langgraph/durable-execution) · [SQLite 检查点](https://pypi.org/project/langgraph-checkpoint-sqlite/) · [测试说明](CONTRIBUTING.md)

## 许可

原创代码采用 [PolyForm Noncommercial 1.0.0](LICENSE.md)。协议允许范围以外的商用需另行授权。适用范围和署名见 [NOTICE](NOTICE)。
