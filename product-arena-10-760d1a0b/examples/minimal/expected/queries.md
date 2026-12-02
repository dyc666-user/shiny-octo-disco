# 已执行查询与证据

## Q1（case）case: EchoBlock 在 TinyVision-10 上达到多少准确率？

命中边 3 条

- [R0002] EchoBlock —ACHIEVES→ accuracy，值 88.1%，条件 TinyVision-10 clean test split，冲突组 CF001
  - 证据 primary/p0001（verified=True）：EchoBlock reaches 88.1% accuracy
- [R0008] EchoBlock —ACHIEVES→ accuracy，值 71.4%，条件 TinyVision-10 with 20% label noise，冲突组 CF001
  - 证据 secondary/p0001（verified=True）：EchoBlock reaches only 71.4% accuracy
- [R0015] PlainNet —ACHIEVES→ TinyVision-10，值 86.2%，条件 on TinyVision-10
  - 证据 primary/p0005（verified=True）：Prior work [3] reported that PlainNet achieves 86.2% on TinyVision-10, which is close to our measurement.

## Q2（case）case: EchoBlock 是否优于 PlainNet？

命中边 1 条

- [R0003] EchoBlock —OUTPERFORMS→ PlainNet，值 88.1% versus 85.8%，条件 TinyVision-10 clean test split
  - 证据 primary/p0004（verified=True）：EchoBlock improves accuracy on TinyVision-10, reaching 88.1% versus 85.8% on the clean test split

## Q3（case）case: EchoBlock 使用了哪些技术或组件？

命中边 2 条

- [R0005] EchoBlock —USES→ depthwise convolutions
  - 证据 primary/p0003（verified=True）：EchoBlock uses depthwise convolutions
- [R0006] EchoBlock —USES→ Adam optimizer，值 learning rate 0.001，条件 training
  - 证据 primary/p0003（verified=True）：Training uses the Adam optimizer with a learning rate of 0.001
