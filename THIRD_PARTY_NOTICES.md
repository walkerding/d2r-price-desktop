# 第三方组件、数据及商标

本项目为独立制作的 D2R 国服挂单查询工具，不是 Blizzard、DD373 或 D2Core 官方产品，也不代表任何第三方对本项目的认可。Diablo II: Resurrected 及相关商标属于其权利人。

## 运行组件

- [Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/licenses.html)：Qt/PySide6 有商业许可证，也有 LGPL-3.0/GPL 选项。本项目使用动态库形式的 PySide6/Qt；适用许可证文本及组件信息随构建输出的 `THIRD-PARTY-LICENSES` 提供。Qt 源码可从 [Qt 官方源码服务](https://download.qt.io/official_releases/qt/) 取得，PySide6 源码可从 [Qt for Python 项目](https://code.qt.io/cgit/pyside/pyside-setup.git/) 取得。组件的各项授权依其实际许可证为准。
- [cryptography](https://github.com/pyca/cryptography)、[RapidOCR](https://github.com/RapidAI/RapidOCR)、[ONNX Runtime](https://github.com/microsoft/onnxruntime)、[Pillow](https://github.com/python-pillow/Pillow)：版本见 requirements.txt，具体许可证见发行包组件声明。
- [PyInstaller](https://github.com/pyinstaller/pyinstaller)：构建工具，其 GPL bootloader 含针对打包应用的分发例外。
- vendored `d2rprice` 源码来自本项目作者原有项目的本地快照。第三方依赖不因此改变许可。

## 装备数据

底材、词条等规则表包含实际游戏名称、数值及历史整理的翻译和检索用词。来源可在每个数据文件的 source 字段中核对，包括 [D2Core](https://www.d2core.com/d2r/data/normal)、D2Runewizard、WayPoint 及 DD373 市场信息。本项目不附带游戏可执行文件或游戏完整资源，不附带历史市场快照、卖家资料、账号或会话文件。

**发布前检查**：数据来源声明并不等同于取得再分发许可；D2Core 等上游数据和截图/图标的权利范围、Qt/模型等二进制分发义务及本项目自身许可需由仓库所有者确认。公共仓库可读亦不自动表示采用开源许可证。本项目未擅自指定新的许可证。

