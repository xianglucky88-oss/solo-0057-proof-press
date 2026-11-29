# Proof Press · 四色套印打样

将彩色栅格分成 C、M、Y、K 四版，试验纸基、墨量、网点和套印偏移，在浏览器比对版面并导出图像；并按交付单为连续小卡排一份可上机的清洁计划、复验实印。

## 启动

```sh
python3 -m press
```

浏览器打开 `http://127.0.0.1:8057`。只使用 Python 标准库与原生浏览器 API，可用环境变量 `PORT` 修改端口。

## 操作

单张打样在首页：可使用内置色卡或上传图像，为黑生成、墨限、纸张及各版套印偏移设值，点击 Make proof；选择合成图或单版，查看分色和套印的覆盖率，可单张保存 PNG 或下载五图 ZIP。

连续小卡在 `/batch.html`：

1. 粘贴交付单 JSON，点击 Preview sheets 得到每张阅读方向的干净样张。
2. 选一张样张，在画布上拖出要保护的区域，并填入逐通道允许的灰度差；圈出的区域随该张保存。
3. 点击 Plan the run，得到每张装纸方向与清洁空档；不可行时给出无法安全送张的位置。
4. 班组把实印方向与清洁记录填入 Record JSON 并点击 Verify actual run：合法的记录会回放整批，按阅读方向给出每张含蹭墨的实印合成，超差时列出印张与纸面落点；Download batch ZIP 可下载整批合成与四版灰图。

交付单形如：

```json
{
  "sheets": [
    {"name": "Card 1", "artwork": {"width": 40, "height": 30, "pixels": "<base64 RGBA>"},
     "orientations": ["forward", "turn"],
     "regions": [{"x": 6, "y": 8, "width": 8, "height": 8, "tolerance": [4, 4, 4]}],
     "tolerance": [0, 0, 0], "settings": {"paper": "white", "cell": 0}},
    "…"
  ],
  "gaps": [0, 2],
  "contacts": [[0, 15], [39, 15]]
}
```

`gaps` 按张间序号标记可清洁空档（也可用 `gaps_after_sheet` 以张后序号列出）；`contacts` 是导纸轮在送纸坐标下的接触点。实际记录形如 `{"orientations": [...], "cleaning_gaps": [...]}`，可只带交付单令牌。

## 构建与检查

```sh
python3 -m compileall -q press
```

主流程和领域约定见 [PROJECT_SPEC.md](PROJECT_SPEC.md)。
