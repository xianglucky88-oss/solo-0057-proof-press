# Proof Press · 四色套印与光栅黑版打样

将彩色栅格分成 C、M、Y、K 四版，试验纸基、墨量、网点和套印偏移，在浏览器比对版面并导出图像；并提供光栅翻看卡黑版的精确求解、双角度校样与外部黑版导入。

## 启动

```sh
python3 -m press
```

浏览器打开 `http://127.0.0.1:8057`，光栅翻看卡工作线在 `http://127.0.0.1:8057/lenticular.html`。只使用 Python 标准库与原生浏览器 API，可用环境变量 `PORT` 修改端口。

## 操作

四色套印：可使用内置色卡或上传图像。为黑生成、墨限、纸张及各版套印偏移设值，点击 Make proof。选择合成图或单版，查看分色和套印的覆盖率，可单张保存 PNG 或下载五图 ZIP。

光栅翻看卡：填写纸面格数、纸基、黑版整格偏移、两角度的目标 RGB 图与采样表（每格 1-5 个 3×3 内位置、权重 1-16）及逐通道容差，点击「求解 / 校样」。服务在两角度全部合格的版中返回黑格最少的一张，并提供套准前黑版与两角度校样的单图及 ZIP 下载。也可导入同规格二值黑版 PNG 直接校样，超差图格按角度逐通道列出；两角度无共用合格版时提示无解并保留上一张可下载的版。

## 构建与检查

```sh
python3 -m compileall -q press
python3 -I tests/test_lenticular.py
python3 -I tests/test_optimality.py
python3 -I tests/test_stress.py
python3 -I tests/test_http.py
```

主流程和领域约定见 [PROJECT_SPEC.md](PROJECT_SPEC.md)。
