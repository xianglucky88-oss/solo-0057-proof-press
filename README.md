# Proof Press · 四色套印与开窗折套打样

将彩色栅格分成 C、M、Y、K 四版，试验纸基、墨量、网点和套印偏移，在浏览器比对版面并导出图像；另可求解开窗折套工单，把右片折到左片下面后从窗口核对背面签样并保证胶位无墨。

## 启动

```sh
python3 -m press
```

浏览器打开 `http://127.0.0.1:8057`。只使用 Python 标准库与原生浏览器 API，可用环境变量 `PORT` 修改端口。

## 操作

可使用内置色卡或上传图像。为黑生成、墨限、纸张及各版套印偏移设值，点击 Make proof。选择合成图或单版，查看分色和套印的覆盖率，可单张保存 PNG 或下载五图 ZIP。

开窗折套工单在 `http://127.0.0.1:8057/fold.html`：

1. 为正面（可选背面）选图，或直接用内置色卡。
2. 设压线、窗口、胶位、背面修补区，并给出签样与每通道容差。
3. 添加要验的刀口偏移与压线组合；名义组合总会被验证。
4. 点 **Make fold proof**。结果给出各工况成品图和取景原点，以及需要重出的背面墨版和改动网点数；下载 ZIP 含两面印版、各工况成品图和 `fold-order.json`。

也可把整份工单存成 JSON 从 **Load work-order JSON** 导入。无解时页面保留上一张可用打样并列出工况与落点。

## 构建与检查

```sh
python3 -m compileall -q press
python3 -I tests/test_fold.py
python3 -I tests/test_fold_opt.py
python3 -I tests/test_fold_brute.py
python3 -I tests/test_fold_http.py
python3 -I tests/test_fold_render.py
```

主流程和领域约定见 [PROJECT_SPEC.md](PROJECT_SPEC.md)。

## 开窗折套工单格式

工单 JSON（可整份从页面导入，`settings` 可省略）：

```json
{
  "crease": 180,
  "window": {"x": 60, "y": 40, "width": 24, "height": 18},
  "glue": [{"x": 40, "y": 200, "width": 30, "height": 10}],
  "signature": [[250, 249, 244]],
  "tolerance": [6, 6, 6],
  "patch": [{"x": 180, "y": 0, "width": 180, "height": 240}],
  "dies": [[0, 0], [2, 0]],
  "creases": [178, 180],
  "settings": {"cell": 5, "paper": "white"}
}
```

- `signature` 可以是整窗一组 RGB，或逐像素一组，或二维网格；始终按窗口像素顺序排列。
- `tolerance` 同上，按通道给出。
- `patch` 是允许修补的背面矩形（平张坐标），可给多个。
- `dies` × `creases` 组成要验的组合，`(0,0)` 与名义压线总会补入。
- 接口：`POST /api/fold`。成功 200；越界、失去承接或修补区无法满足时 422，`failures` 列出工况、`item`（window/glue）、`landing` 与原因；参数错误 400。
