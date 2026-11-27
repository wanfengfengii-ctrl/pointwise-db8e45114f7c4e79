# 社区修复画室 · 格网校样服务

馆员登记纸本原图和标定，裁出当班要做的校样。临摹员在单台逐格补色、擦色，馆员收单后查样。下一班凭固定册核对实际用色、纸面位置和当班实做顺序。

## 运行

使用 Python 3.11 标准库。在项目根目录执行。

```text
python3 -B -m intake.http --db studio.sqlite3 --port 8765
python3 -B check_project.py
python3 -B -m samples.demo
```

服务只监听 `127.0.0.1`。重启同一个数据库会继续原工作。服务初始化只补建表。演示在独立临时库内通过环回 HTTP 提交 `samples/source.json` 和 `samples/requests.json`，核对 `samples/expected_book.json` 的手算结果。演示故意先留住第三笔，确认缺项后补收并签册，再重开按号读册。

## 请求

POST 请求使用 UTF-8 JSON 对象和 `Content-Type: application/json`。编号和色名是非空字符串。以下各行列出请求对象的全部字段或 GET 参数。正常返回 HTTP 200 和 JSON 结果。

| 方法及路径 | 字段 | 返回 |
| --- | --- | --- |
| `POST /register_art` | `art_id`, `palette`, `rows`, `anchors` | 原图号、尺寸、色表、标定 |
| `POST /release` | `edition_id`, `art_id`, `window` | 冻结稿 |
| `POST /claim` | `claim_id`, `edition_id`, `bench_id` | 固定领稿号、工位和 `proof` |
| `POST /apply` | `claim_id`, `operation_id`, `operation` | 固定实做单，含 `ordinal`、`operation`、`visible` |
| `POST /receive` | `claim_id`, `receipt` | 首次实收记录，含交来原单及收这笔时的 `accepted_through` |
| `GET /progress` | `claim_id` | 实收前缀、`received_ordinals`、`declared_last_ordinal`、`missing_ordinals`、`grid` |
| `POST /close` | `claim_id`, `close_id` | 固定声明，含 `claim_id`、`edition_id`、`close_id`、`last_ordinal` |
| `POST /seal` | `book_id`, `claim_id`, `declaration` | 固定册，含 `pages.proof`、`pages.grid`、`receipt_index` |
| `GET /lookup` | `book_id` | 同一固定册 |

一份发行可用不同领稿号开启相互独立的单台实做。`receipt` 为完整 `/apply` 响应，`declaration` 为完整 `/close` 响应。领稿及发行可用同参 POST 读回。已有实做按领稿和原单号复领。色表按名称排序，实做格集合按行、列排序并去重，锚点记录保留提交顺序。

`rows[y][x]` 是颜色或 `null`。`anchors` 是两份 `{"grid":[x,y],"paper":[X,Y]}`，整数纸面坐标满足 `paper = origin + pitch × grid`。`pitch` 是两轴共用的正整数。`window` 为 `[x0,y0,x1,y1]`，半开端可贴图边。稿件尺寸按 `[宽,高]` 表示。`pages.proof.cells` 的 `cell` 是局部格，`grid` 是原图格，`paper` 是纸面点。

补色操作形如 `{"kind":"paint","cells":[[0,0]],"color":"蓝"}`。擦色操作形如 `{"kind":"erase","cells":[[0,0]]}`。每格保存实做层次，同色笔也有各自原单号。擦除只去掉一层补色。原底擦不掉，空格仍为空；这两种实做均有任次。可见来源中的 `paper` 类型指向原图格，`paint` 类型指向实际领稿、原单号和任次，空色的来源为 `null`。

馆端从原底起按连续任次重放，台端已做但未到馆的操作不会出现在馆端稿。收台声明到馆之前，进度中的末任次和缺项均为 `null`。第一次携合法声明签册时，欠件返回 HTTP 409 和 `{"error":"incomplete","missing_ordinals":[...]}`。馆员可查到已核末任次，补齐后原册号可以签册。册索引同时保留被盖住、已擦去和无可擦层的笔。

## 错误和复领

无效标定、色、格或工作窗返回 400，未知原图、发行、领稿或册号返回 404。已绑定编号改参、实做或声明错配、跳收及收台后首次实做返回 409。`sequence_gap` 给出下一个可收任次。已收单复投返回首次实收，已收台仍可复领先前实做，已封册可同参复领。除欠件时登记有效声明外，业务拒绝不推进持久状态。每个 HTTP 请求在一份 SQLite 事务内完成，成功响应在提交后发送。
