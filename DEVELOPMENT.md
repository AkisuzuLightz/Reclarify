# 开发说明

面向开发者。功能与使用说明见 [README.md](README.md)。

## 环境

- Python 3.12（64 位）
- 运行时依赖放在 `vendor/`，不走 pip。首次使用或依赖缺失时：

```bat
python tools\fetch_deps.py
python tools\fetch_build.py     :: 首次打包前需要，下载 PyInstaller
```

## 目录结构

```
src/                源代码（Python 包，名为 src）
  app.py            入口；--selftest / --uitest 无界面自检
  model.py          色阶参数、数据目录选择
  imaging.py        LUT / 亮度调整 / 直方图 / 自动黑白场 / JPEG 编码
  renderer.py       PyMuPDF 渲染
  exporter.py       导出合并、临时目录挑选与清理
  diag.py           诊断日志、异常钩子、完整性级别探测
  _bootstrap.py     把 vendor/ 加入 sys.path（源码运行时用）
  ui/
    theme.py         配色、字号常量、样式表
    icons.py         SVG 加载 / 染色 / QIcon 缓存 / 程序图标 / 标题图
    button_icons.py  给按钮挂图标并按主/次样式配色
    widgets.py       参数滑块行、直方图
    levels_panel.py  右栏
    thumb_panel.py   左栏
    canvas.py        预览、缩放、翻页、操作说明
    dialogs.py       四类弹窗与渲染进度
    main_window.py   三栏布局、状态机、拖放、渲染线程
assets/
  icons/           按钮图标（SVG）+ 程序图标 main.ico + 标题图 logo.svg
docs/              文档配图（README 里引用的流程图与截图）
tools/             依赖下载、示例生成、冒烟测试、打包
tests/             核心单元测试
design/            运行截图（由 `tools\smoke_ui.py` 生成）
vendor/            运行时依赖（由 `tools\fetch_deps.py` 下载）
dist/              打包产物（由 `tools\build_exe.py` 生成）
```

## 运行与测试

```bat
python run.py                       :: 源码运行
python -m unittest discover -s tests -v    :: 24 项单元测试
python tools\smoke_ui.py                   :: 离屏跑完整界面并截图到 design/
python tools\make_sample.py                :: 生成示例 PDF
```

## 打包

```bat
python tools\build_exe.py
```

产物在 `dist\Reclarify\`（约 270 MB），onedir 形式，整个目录一起分发。打包会携带 `assets/`，并把 `assets/icons/main.ico` 嵌入 exe。

打包后无界面自检：

```bat
dist\Reclarify\Reclarify.exe --selftest samples\sample.pdf
type %TEMP%\reclarify_selftest.log     :: 出现 OK pages=N bytes=... 即正常
```

## 排错

数据目录：**打包版在 exe 旁的 `data\`**，源码运行在 `%LOCALAPPDATA%\Reclarify`。日志与临时文件都在此。

- **渲染报 PermissionError**：程序依次尝试三个临时目录（数据目录 `temp` → 系统临时目录 → PDF 所在文件夹）；都不写时弹窗让用户选位置。完整错误在 `error.log`。
- **保存时“没有权限”**：查看 `startup.log` 的 `integrity=`。若为 `Low`，说明程序从被沙箱化的目录启动（低完整性只能写自身目录，也无法拖给资源管理器），换到普通目录运行。不要用管理员运行——那会让「拖入 PDF」被 UIPI 挡住。
- **无界面复现一次渲染**：`dist\Reclarify\Reclarify.exe --uitest "你的文件.pdf"`，结果在数据目录的 `uitest.log`。
