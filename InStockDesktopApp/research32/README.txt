沧浪之水 3.2   日线方向复核
仅在源码副本中运行。安装目录无需运行这些研究程序。需要 Python、NumPy、pandas 和本机行情，行情与个人数据未打包。

以下步骤中的源码根目录指 InStockDesktopApp。请在它的上一级创建 accuracy31 目录。将 research32/accuracy31 中的两个脚本复制进去，同时放入 含方向判断功能的 3.1 版 src（也可使用本仓库 3.2 版 src，复核调用的是保留的旧版方向规则）、原行情快照 quotes-v4.db（命名为 quotes.db）和中证 1000 日历 000852.csv（命名为 calendar.csv）。在该目录依次运行 replay.py 与 older.py，生成 signals.csv 与 older.csv。后者和 extract.py 读取本机 C 盘 InStockLocal 下的 backtest_cache/daily_bars，历史缓存可能随更新而改变。

回到 3.2 源码根目录，设置 PYTHONPATH 为 src。依次运行 research32/extract.py、research32/fit.py、research32/verify32.py。fit.py 会重写本副本中的 direction_weights.py。2024、2025、2026 年分别使用前一年底前已得到完整五日结果的样本训练。上涨、下跌两类训练权重各半，使用带 L2 正则的逻辑回归，平盘不参与训练但在验证中按未命中计。分数是模型内部量，绝对值达到 0.10 时显示看多或看空，弱信号显示偏多或偏空。脚本中的 new 只统计强信号，model 包含强弱信号，unchanged 在同一批强信号样本上计算旧版规则的表现。比较时对照同一批股票、日期和五日结果。无需在用户电脑上自动重训。
