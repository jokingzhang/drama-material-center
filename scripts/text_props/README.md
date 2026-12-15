# 本地图文道具

用 Python 3.10+ 和 Pillow 10+ 做透明片名、数学卷、背签、点名册、相纸和推荐码占位图。无需浏览器、网络、模型或第三方服务。项目配置与产物只存放在该项目的生产记录里。已在 macOS、Python 3.13、Pillow 13 上验证。

## 在仓库根目录运行

先把 `PROJECT` 设为项目目录，把 `JOB` 设为已有图文批次的项目内相对路径。默认使用仓库本地 Python，也可换成装有 Pillow 的解释器。

```sh
PY=ops-workspace/.jy-venv/bin/python
"$PY" -B scripts/text_props/cli.py verify "$PROJECT/$JOB"
"$PY" -B -m unittest discover -s scripts/text_props -v
```

要修改字稿，把已有批次的 `settings-v01.json` 复制到新批次，编辑副本，将 `version` 改为 `v02`。使用下列命令重新排版。

```sh
NEXT="生产记录/程序化图文/分集范围/新批次-v02"
mkdir -p "$PROJECT/$NEXT"
cp -n "$PROJECT/$JOB/settings-v01.json" "$PROJECT/$NEXT/settings-v02.json"
# 先编辑副本再运行下一行
"$PY" -B scripts/text_props/cli.py render --project "$PROJECT" --config "$PROJECT/$NEXT/settings-v02.json" --out "$NEXT"
```

`--out` 必须位于项目内的 `生产记录/<用途>/<范围>/<批次>`，目录可为空或仅含此次参数文件。不会覆盖旧文件，剩余空间将降至 15 GiB 时停止写入。中途报错的批次没有完整清单，保留它并改用新批次即可。

## 设置与图层

| 字段 | 操作 |
| --- | --- |
| `sources` | 每项提供项目内相对路径 `path` 和 `sha256`。必需 `wordmark` 1920×1080 透明主标、`lettering` 旧集名字层、`photo` 3∶2 空白背面。可选 `outline`、`episode`、`reference_exam`。所有输入先核哈希。 |
| `titles` | 键为 EP 加两位数字。值为带集次、标点的完整一行。关联大纲时按对应二级分集标题核对字串。关联分集正文时再核对同集字串，脚本文件名须以集号加短横线开头。 |
| `ink`、`nightInk` | 浅底集名字色、深底集名字色。每集分别输出主标原件、单行透明集名、透明整版及深底预览。主标文件逐字节复用，整版沿用旧版定位，预览的雪景不会烘入透明层。 |
| `exam.questions` | 共五个数组。首项为题干，其后支持 `lim` 加分子、分母，`int01` 或 `int` 加被积式，`plain` 加普通公式。首题锁为公共小尺寸题版。 |
| `exam.variants` | 设分集、分数、卷名、学生名、复印灰度、红圈、五个答案和批记。可选 `scoreInk` 为 `#RRGGBB`，只改变右上角分数及其划线或圆圈。缺省沿用卷面批记色。批记可用 X、V、扣分字样或空串。每份卷的 `override` 只允许改第 2–5 题。首题逐像素校验。 |
| `photo` | `text` 题字、`signers` 四人署名、`date` 落款。四种笔迹按左上、左下、右上、右下排列。另存同尺寸透明墨迹层，原背面不动。 |
| `roster` | `rows` 在 1–36 之间。`fill` 按行号给予姓名、出勤、备注三个字符串，如 `{"1":["甲","",""]}`。同时保留空页。 |
| `paper` | `caption` 可置空。`lines` 可用一行或三行，合并后与大纲逐字核对。相纸窗和推荐码窗为透明区，范围写在 `manifest.json` 的 `replaceableWindows`，左上闭右下开。实际相片或码放在窗层下方。空白背面、墨迹和合成预览分别输出。 |
| `fonts` | 默认使用本机 HanziPen、Hannotate、行楷、楷体、宋体、Times New Roman、Bradley Hand。缺字体时显式覆盖对应角色，例如 `{"pen":["Hannotate.ttc",0]}`。角色见 `lettering.py` 的 `FACES`。字体只读本机已安装文件，不打包字库。 |

`render` 在输出后自动执行 `verify`。后者只核对本批次参数、PNG 解码、尺寸、透明度、哈希、主标同源及第一题像素。更换字库或解释器后应重新检查笔画与换行。脚本不判断答案正确性、签名真实性或素材是否获准入库。

## 只补印一张试卷或重排相纸

在原批次下新建 `changes-v02.json`。将 `baseSha256` 填为该目录中 `manifest.json` 的实际哈希。按需保留 `exam` 和 `paper` 中的一项或两项。下例为示意，集号、分数必须能匹配本批次的具体试卷，相纸只可换行，字和标点均须与原稿相同。

```json
{
  "version": "v02",
  "baseSha256": "填入原清单的完整 SHA-256",
  "exam": {"episode": "EP01", "score": 80, "scoreInk": "#b0122a"},
  "paper": {"lines": ["甲乙丙"]}
}
```

```sh
"$PY" -B scripts/text_props/cli.py revise --project "$PROJECT" --job "$JOB" --changes changes-v02.json
"$PY" -B scripts/text_props/cli.py revise --project "$PROJECT" --job "$JOB" --changes changes-v02.json --check
```

首条仅追加选中图层和 `revision-v02.json`。第二条只在内存中重排并与追加件逐字节比较。已有版本不可覆盖。原批次仍使用 `verify` 单独复核，追加版用对应的 `--check`。
