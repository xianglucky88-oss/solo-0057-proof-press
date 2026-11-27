# Proof Press · 四色套印打样

将彩色栅格分成 C、M、Y、K 四版，试验纸基、墨量、网点和套印偏移，在浏览器比对版面并导出图像。

## 启动

```sh
python3 -m press
```

浏览器打开 `http://127.0.0.1:8057`。只使用 Python 标准库与原生浏览器 API，可用环境变量 `PORT` 修改端口。

## 操作

可使用内置色卡或上传图像。为黑生成、墨限、纸张及各版套印偏移设值，点击 Make proof。选择合成图或单版，查看分色和套印的覆盖率，可单张保存 PNG 或下载五图 ZIP。

## 构建与检查

```sh
python3 -m compileall -q press
```

主流程和领域约定见 [PROJECT_SPEC.md](PROJECT_SPEC.md)。
