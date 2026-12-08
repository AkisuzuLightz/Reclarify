# Reclarify

把 PDF 逐页栅格化、调亮度色阶，再合并回一个新的 PDF。用于扫描件/电子版统一提对比、去灰底。

- 只调**亮度**，色相与饱和度不变
- 全局参数 + 单页覆盖
- 拖入打开；渲染后可直接把文件拖出到文件夹
- 输出 300 dpi、JPEG 4:4:4、保持原页面尺寸

## 运行

依赖已解压在 `vendor/`（不走 pip）：

```bat
python run.py
python run.py samples\sample.pdf
```

`vendor/` 被删或换机器时，重新下载：

```bat
python tools\fetch_deps.py      :: 运行时依赖（PyMuPDF、PySide6）
```

## 测试

```bat
python -m unittest discover -s tests -v    :: 核心逻辑，25 项
python tools\smoke_ui.py                   :: 离屏跑完整界面并截图到 design/
```

`tools\make_sample.py` 生成 6 页示例 PDF。

## 打包

```bat
python tools\fetch_build.py     :: 首次需要，下载 PyInstaller
python tools\build_exe.py
```

产物在 `dist\Reclarify\`（约 270 MB）。onedir 形式，**整个目录要一起拷走**，不能只拿 exe。打包时会一并携带 `assets/`。

打包后无需界面即可自检：

```bat
dist\Reclarify\Reclarify.exe --selftest samples\sample.pdf
type %TEMP%\reclarify_selftest.log     :: 出现 OK pages=6 bytes=... 即正常
```

## 出问题怎么查

数据目录：**打包版在 exe 旁的 `data\`**，源码运行在 `%LOCALAPPDATA%\Reclarify`。日志和临时文件都在这里。

- **渲染报 PermissionError**：程序依次尝试三个临时目录（数据目录下 `temp`、系统临时目录、PDF 所在文件夹）；都不可写时弹窗让你选保存位置。完整错误在 `error.log`。
- **保存时“没有权限”**：先看 `startup.log` 的 `integrity=` 一行。若是 `Low`，说明程序从被沙箱化的目录启动，把程序换到普通目录即可。不要用管理员运行，那会让「拖入 PDF」失效。
- **Windows 提示“不受信任”**：exe 无代码签名。点「更多信息 → 仍要运行」。
- **无界面复现一次渲染**：`dist\Reclarify\Reclarify.exe --uitest "你的文件.pdf"`，结果在数据目录的 `uitest.log`。

## 已知限制

- 每页整页栅格化：文字不可搜索/复制，矢量线条放大后会糊，CMYK 会转 sRGB
- 预览按 150 dpi 渲染，放到 400% 会看到插值痕迹
- 参数存在数据目录的 `projects\`，源文件改动后作废
- **临时文件在退出时删除**：渲染后没保存就关程序，需要重新渲染
- 没有撤销；「全部应用」有二次确认

## 目录

```
reclarify/          程序
  model.py          参数模型与存档
  imaging.py        LUT / 亮度调整 / 直方图 / 自动黑白场
  renderer.py       PDF 渲染
  exporter.py       导出与临时文件
  diag.py           诊断日志
  ui/               界面（含 icons.py 图标加载）
assets/             图标资源（SVG + 程序图标）
tools/              依赖下载、示例生成、冒烟测试、打包
tests/              核心单元测试
design/             运行截图
vendor/             依赖（wheel 解压，不入库）
dist/               打包产物（不入库）
```
