# 术语表格式与维护

## 1. CSV 列

```csv
term,zh,notes,count,status
attention,注意力,seed dictionary,75,locked
residual connection,残差连接,,4,locked
faster r-cnn,,待定译名,19,new
```

| 列 | 含义 |
|---|---|
| `term` | 原文术语（大小写不敏感匹配，自动匹配复数与连字符变体） |
| `zh` | 锁定译名；为空表示尚未确定 |
| `notes` | 译法依据、来源或待确认说明 |
| `count` | 全文出现次数（`prepare` 自动统计） |
| `status` | `locked` 强制校验；`proposed` 建议；`new` 待定 |

只有 `locked` 且 `zh` 非空的行会进入强制校验。`proposed` 与 `new` 只出现在术语表，
不影响 `qa.errors`，便于先交付、后收敛。

## 2. 匹配规则

- 大小写不敏感；允许复数 `-s/-es`；
- 长术语优先：`multi-head attention` 先于 `attention`；
- 译文允许保留英文缩写：锁定 `transformer → Transformer` 时，译文写 `Transformer` 即通过；
- 同一术语在标题、正文、表头与图注中一视同仁，均由 `qa.py` 逐段检查。

## 3. 种子表

`assets/glossary_seed.csv` 含 48 条常见科研写作术语（注意力、编码器、困惑度、消融、基线等）。
`prepare` 默认加载：只会把**本文实际出现**的条目并入 `work/glossary.csv`，不会塞入无关行。
用 `--glossary your.csv` 可以换成自己的领域表（同样只保留出现过的条目）。

## 4. 领域扩展建议

1. 先跑 `prepare`，看 `work/glossary.csv` 的候选与计数；
2. 把本领域高频词补上 `zh`，`status` 改 `locked`；
3. 对多义术语在 `notes` 写清取舍（例：`attention` 在心理学语境不译“注意力”）；
4. 重新 `apply`，`qa.glossary_compliance` 应回到 1.0；未达标段落会在 `issues` 中列出具体术语。

## 5. 复用

术语表是独立资源：可直接复制到新论文的 `work/glossary.csv`，或用 `--glossary` 指向共享文件。
`glossary.csv` 与 `assets/glossary_seed.csv` 同为 UTF-8，可直接在 Excel/WPS 中编辑。
