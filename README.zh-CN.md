# tool-receipts

用 SQLite 记录 LangGraph 的工具调用回执。打印服务接到了订单，进程却在存下结果前退出。重启后，同一张面单会打几次？

[四种恢复方式](https://sensmon3.github.io/tool-receipts/?lang=zh) · [原始记录](examples/runs.json) · [English](README.md)

这次用独立的 SQLite 表模拟打印服务。每写入一条记录算一张面单。

| 恢复方式 | 请求次数 | 面单数 | 重启后发生了什么 |
| --- | ---: | ---: | --- |
| 只靠图检查点 | 2 | 2 | 打印服务把重试当成了新任务。 |
| 接收端去重 | 2 | 1 | 同一个幂等键，返回原来的面单。 |
| 人工核实 | 1 | 1 | 暂停重试，单独查询订单并补记结果。 |
| 读取本地回执 | 1 | 1 | 节点直接返回已保存的结果。 |

## 跑一次故障实验

使用 Python 3.10 及以上版本，输出目录选一个还没用过的新路径。

~~~sh
python -m pip install -e ".[graph,test]"
python -m tool_receipts.demo trial.local
~~~

[实验](tool_receipts/demo.py)会先后启动九个短时进程。只在本机运行，无需真实打印机、模型或密钥。

前三组都在打印服务提交后以状态码 86 退出。第四组会先保存本地回执，再以状态码 87 退出。父进程检查退出码、请求与面单数量以及日志状态。可以把 `trial.local/runs.json` 和[已保存的结果](examples/runs.json)对比，或者打开 `trial.local/index.html`。

第一组省去了审批节点，单看重复投递的影响。其余三组使用 LangGraph 的中断机制，示例脚本会自动批准这笔订单。

## 自己审批一次

~~~sh
python -m tool_receipts start desk.local
python -m tool_receipts status desk.local --events
~~~

核对订单后，把提示中的 `review_id` 填到下一条命令中。

~~~sh
python -m tool_receipts allow desk.local --review-id YOUR_REVIEW_ID
python -m tool_receipts resume desk.local --events
~~~

要拒绝待审请求，用 `deny`。修改过默认值时，每条命令都要带上相同的 `--task` 和 `--order`。任务 ID 相同但参数不同会引发冲突。审批 ID 把决定绑定到当时展示的内容，审批人的身份需要由接入方验证。

## 单独使用回执账本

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

[接收端接口](tool_receipts/runner.py)包含工具名、布尔值 `keyed` 和 `send` 方法。只有当服务能把操作、幂等键和结果一起原子写入，并一直保存到重试窗口结束时，才应该启用 `keyed`。同一笔业务的每次重试都要使用同一个键。

## 面单打出来了，回执却迟到了

在仓库根目录运行 `python -m examples.receipt_race`。模拟打印机接单后暂不返回。两个 SQLite 连接共用一个可控时钟，先把时间拨到第 101 毫秒，让 100 毫秒的租约过期。

- 这时放行回执，账本仍会记为 `done`。
- 如果另一名调用者抢先认领，账本会记为 `uncertain`。原来的进程交回结果时收到 `Stale`。核对打印记录后，示例调用 `reconcile` 补上这张面单的回执。

这台模拟打印机不支持幂等键。[两次实验](examples/receipt-race.json)各打了一张面单，区别在于谁能把结果记到账本里。

## 检查整本账

运行 `python -m tool_receipts.doctor desk.local/receipts.sqlite`。它只读一次 SQLite 快照，输出各项计数，不恢复任务，也不调用打印机。没装 LangGraph 也能用。

退出码 `0` 表示事件与回执状态、尝试次数和接收端的去重规则一致。仍要看 `uncertain` 和 `expired_leases`，这两种情况都可能出现在正常记录里。退出码 `1` 表示记录有矛盾，或有事件找不到对应回执。退出码 `2` 表示文件无法作为账本读取。

账能对上，也不能证明面单已经打印。遇到 `uncertain`，先查打印机的记录。

## 出错后能恢复到哪一步

- [LangGraph](https://docs.langchain.com/oss/python/langgraph/interrupts) 在 `graph.sqlite` 中保存待执行节点。审批和投递分属两个节点，每一步都等检查点同步写完再继续。
- [账本](tool_receipts/ledger.py)领取租约时短暂持有写锁，调用工具时已经释放。旧进程无法覆盖新回执，却仍可能调用外部服务，所以自动重试依赖接收端去重。
- 当接收端不支持幂等键且请求超时，用 `reconcile` 补记核实过的结果。只有独立确认上一次调用没有生效、以后也不会生效，才能用 `clear_for_retry`。单次查不到记录还不够。
- 示例假设每个图线程只有一个协调者，使用本地磁盘，系统时钟稳定。检查点、审批记录和工具回复可能含有私密内容，请放在可信目录。核心库不会自动清理过期数据。

运行 `python -m pytest -q` 执行快速测试。设置 `RUN_CRASH_LAB=1` 后也会测试进程退出。[状态测试](tests/test_audit.py)覆盖 54 种三步操作序列，包括响应丢失和租约到期。

[LangGraph 持久化执行](https://docs.langchain.com/oss/python/langgraph/durable-execution) · [SQLite 检查点](https://pypi.org/project/langgraph-checkpoint-sqlite/)

## 许可

原创代码采用 [PolyForm Noncommercial 1.0.0](LICENSE.md)。协议允许范围以外的商用需另行授权。适用范围和署名见 [NOTICE](NOTICE)。
