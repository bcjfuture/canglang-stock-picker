# 沧浪之水智能选股 Desktop 3.2

Windows 本地选股与策略研究工作台，源码更新于 2026 年 12 月 16 日。桌面端使用 Python 和 CustomTkinter，行情及数据服务基于 InStock 和 MariaDB。

## 3.2 主要更新

- **首页策略介绍**　点击四张策略卡片查看全市场精选、科技进攻、反弹趋势和郑希景气精选的筛选条件和风险。点击表格或卡片详情中的按钮进入对应的模拟持仓。
- **个股诊断**　日 K、周 K 和 5 分钟图新增均线、趋势通道、支撑压力区和 11 种形态识别。灵敏模式会额外标出候选形态。点击 K 线可按当时已有行情回看，日 K 的成交量旁显示当日涨跌幅。
- **四档方向判断**　日 K 用最近 21 根有效日线估计未来 5 个交易日的方向。强信号显示看多或看空，弱信号显示偏多或偏空。周 K 和 5 分钟图描述当前走势。形态候选不参与方向判断，信号强弱不等于预测准确率。
- **账户收益**　以 2026 年 12 月 15 日收盘时各模拟账户的总资产为基准，保留原持仓、交易明细和全期回测。缺少基准日估值时显示空值。起算日期见 [account_period.py](InStockDesktopApp/src/instock_app/account_period.py)。
- **AI 概率**　默认按 5 日跑赢沪深 300 的概率从高到低排列，点击表头可切换排序方向。

## 3.1 主要更新

- **选股与共振**　全市场精选、科技进攻、反弹趋势、郑希景气精选四套策略可横向比较。三日、五日共识之外，增加同日跨策略重合、连续入选和排名变化。
- **市场与个股**　市场情绪、板块轮动、行业资金热力图、个股诊断、日线和周线、自选与历史入选。打开五分钟行情时会向腾讯公开行情服务查询对应证券代码。
- **回测与模拟持仓**　按时点筛选存档榜单，区分首日浮盈和可卖收益，模拟手续费、滑点、无法成交和延迟退出。支持按区间查看排名分组、净值、回撤和月度收益，并对照沪深 300 与中证 1000。
- **模型与风险**　新增八因子分析、滚动权重检验、LightGBM 概率观察、仓位与回撤监测。模型页展示样本外误差和历史均值基线，预测只用于研究。完成回测后自动生成本地收盘研报。
- **界面**　表格正文和表头统一为 12 磅，调整行高和列宽。选股中心双击股票可查看诊断，Ctrl+C 复制股票代码。

## 源码布局

| 目录 | 内容 |
| --- | --- |
| [InStockDesktopApp/src](InStockDesktopApp/src) | 桌面界面、任务控制、历史验证与模拟账户 |
| [InStockDesktopApp/engine](InStockDesktopApp/engine) | 选股策略、模型及配置 |
| [InStockDesktopApp/workers](InStockDesktopApp/workers) | 更新、选股、板块预测、回测、建模与导出 |
| [InStockDesktopApp/tests](InStockDesktopApp/tests) | 单元测试、回归测试及集成测试 |
| [InStockDesktopApp/research32](InStockDesktopApp/research32/README.txt) | 五日方向模型的特征提取、按年训练和历史复核方法 |
| [InStock](InStock) | 数据后端、网页资源及上游文档 |

## 运行条件

本次使用 Windows、Python 3.11 和 MariaDB 12.3。以下命令从仓库根目录运行，假定本地服务、行情数据库和 Python 虚拟环境已经准备好。依赖未在全新机器上完整验证。

默认安装根目录为 C:\InStockLocal。仓库中的 InStockDesktopApp 对应安装目录 C:\InStockLocal\CanglangDesktop3.2。后端目录为 C:\InStockLocal\InStock，虚拟环境目录为 C:\InStockLocal\venv。可将桌面源码放到对应目录，或在未占用的路径下建立指向源码目录的目录联接。已有安装请先备份数据与设置。其他部署路径需检查 [settings.py](InStockDesktopApp/src/instock_app/settings.py) 和引擎中的固定路径。

~~~powershell
$python = 'C:\InStockLocal\venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
& $python InStockDesktopApp\src\instock_desktop_entry.py
~~~

根依赖清单包含 [LightGBM 与 SciPy](InStockDesktopApp/ml-requirements.txt)。分析任务也支持在桌面程序目录的 ml_runtime 下单独安装这两项依赖。首次运行需在本地完成数据库初始化、行情更新和选股，积累开盘前的有效榜单后才能进行历史验证。无存档时不会凭空生成过去的选股结果。

## 测试与打包

在上述环境中，从仓库根目录切换到桌面源码目录执行以下命令。打包需保留同目录的 app.ico 和 version_info.txt。

~~~powershell
Set-Location InStockDesktopApp
$env:PYTHONPATH = "$PWD\src;$PWD;$PWD\engine"
& $python -m unittest discover -s tests
& $python src\instock_desktop_entry.py --smoke-test
& $python -m PyInstaller InStockSmartPicker.spec
~~~

打包产物仍需本地的 workers、engine、Python 环境、行情缓存和数据库。模拟交易以日线为基础，无法完整还原排队成交或除权分红，不连接券商下单。

## 上传范围与配置

上传桌面端和后端源码、策略配置、模型、测试、打包配置及后端静态资源。未上传安装后的 EXE、虚拟环境、数据库、行情缓存、运行结果、日志、旧备份及自动运行的 GitHub 工作流。

交易账户配置 `InStock/instock/config/trade_client.json` 未上传。上传副本中的行情接口 Token 改为读取 `INSTOCK_CHIP_RACE_TOKEN`；网页 Cookie 密钥改为读取 `INSTOCK_COOKIE_SECRET`，未设置时使用进程启动时生成的随机值。本机安装文件未改动。

原有源码仍包含本地数据库的默认连接配置。部署到其他环境前需要核对数据库配置；这些默认配置不代表可用于公网部署的完整配置。

## 上游来源

`InStock/` 保留上游文档与 Apache-2.0 许可证，详见 [原项目说明](InStock/README.md) 和 [原许可证](InStock/LICENSE)。本仓库保存本机已有修改，并非上游项目的官方发行版。

选股和回测结果用于研究，历史表现不代表未来收益。
