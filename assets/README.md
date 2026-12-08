# 图标资源

`icons\*.svg` 为按钮图标，`app\reclarify.png` 为程序图标（待提供）。代码在运行时加载并按按钮文字色染色；文件缺失时按钮自动退回纯文字，不会崩。

## 按钮图标（SVG）

已提供：`open` `render` `save` `auto` `reset` `loading` `pending` `warning`。

新增或替换时遵循：

| 要求 | 说明 |
|---|---|
| 画布 | `viewBox="0 0 24 24"`，正方形，透明背景 |
| 颜色 | 单色，`stroke="currentColor"`，运行时替换为实际颜色 |
| 线宽 | 2，圆头端点、圆角连接 |
| 内容范围 | 图形落在 2–22 之间 |
| 小尺寸 | 缩到 16px 仍能辨认 |
| 禁止 | 文字、渐变、阴影、滤镜、多色、内嵌位图、`<style>`、`mask` |

后一条是硬约束：Qt 的 SVG 渲染器只支持子集，用了渐变或 `<style>` 会整张变空白。

图标用途：`open` 打开 PDF、`render` 渲染 PDF、`save` 保存到…、`auto` 自动定黑白场、`reset` 重置本页。`loading` / `pending` / `warning` 用于弹窗。

建议来源：Lucide / Feather / Tabler（MIT / ISC / Apache-2.0），请记录来源与许可证。

## 程序图标

`app\reclarify.png`，1024×1024，RGBA，正方形，不要文字，缩到 16px 仍可辨认。`.ico` 由构建脚本生成（多尺寸 16–256），用于 exe 与任务栏。
