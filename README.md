# Proof Press · 四色套印打样

将彩色栅格分成 C、M、Y、K 四版，试验纸基、墨量、网点和套印偏移，在浏览器比对版面并导出图像。

## 启动

```sh
python3 -m press
```

浏览器打开 `http://127.0.0.1:8057`。只使用 Python 标准库与原生浏览器 API，可用环境变量 `PORT` 修改端口。

## 操作

可使用内置色卡或上传图像。为黑生成、墨限、纸张及各版套印偏移设值，点击 Make proof。选择合成图或单版，查看分色和套印的覆盖率，可单张保存 PNG 或下载五图 ZIP。

## 晒版修片

在 Screen-film retouch 区任选一支墨版，浏览器载入该版套准前的二值网屏底片（白为透光开口）。在开口上点选标记：红色为允许涂黑（至多 16 处）、蓝色为必须印出的细笔、绿色为必须留白的孔位，再次点击可擦除。录入 3×3 非负权重和低、高曝光门槛（高曝光门槛不得高于低曝光）后点击 Make retouch film。

后端枚举涂黑子集并以最少涂黑格求解；同一张修片底片分别模拟两端曝光，视图可切换修片底片、两张实际墨版和两张合成校样，覆盖率分别列出两次实际印迹。Save retouch bundle 下载同一张修片底片与两张成品校样。若标出的开口不足以同时保护细笔和孔位，返回提示且保留现有校样。

## 构建与检查

```sh
python3 -m compileall -q press
python3 -I tests/test_retouch.py
python3 -I tests/test_workflow.py
node tests/test_editor.mjs
```

主流程和领域约定见 [PROJECT_SPEC.md](PROJECT_SPEC.md)。
