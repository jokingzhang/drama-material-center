"""Compare observed retention points. Reads only CLI arguments and writes stdout."""

import argparse
import math


def parse_point(text):
    try:
        fields = [float(value) for value in text.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("请输入数字，百分数不带 %") from exc
    if len(fields) not in (2, 3) or not all(map(math.isfinite, fields)):
        raise argparse.ArgumentTypeError("每点填 秒数,本片百分数[,同类百分数]")
    if fields[0] < 0 or any(not 0 <= p <= 100 for p in fields[1:]):
        raise argparse.ArgumentTypeError("时间不能为负，百分数应在 0 到 100 之间")
    return fields


def render(points):
    compare = len(points[0]) == 3
    if any(len(p) != len(points[0]) for p in points):
        raise ValueError("要对照时每个时间点都需同类数据，缺失时可只算本片")
    if any(b[0] <= a[0] for a, b in zip(points, points[1:])):
        raise ValueError("秒数必须严格递增，请核实重复或倒序的记录")
    columns = ["时间（秒）", "本片留存", "本片区间变化（百分点）"]
    if compare:
        columns += ["同类留存", "本片减同类（百分点）"]
    columns += ["本片末值/前值"]
    if compare:
        columns += ["同类末值/前值"]
    rows = [columns, ["---"] * len(columns)]
    for i, point in enumerate(points):
        prev = points[i - 1] if i else None
        row = [f"{point[0]:g}", f"{point[1]:.2f}%",
               f"{point[1] - prev[1]:+.2f}" if prev else "—"]
        if compare:
            row += [f"{point[2]:.2f}%", f"{point[1] - point[2]:+.2f}"]
        for j in range(1, len(point)):
            row.append(f"{point[j] / prev[j]:.2%}" if prev and prev[j] else "—")
        rows.append(row)
    return "\n".join("| " + " | ".join(row) + " |" for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("points", type=parse_point, nargs="+", metavar="秒数,本片[,同类]")
    parser.add_argument("--plays", type=int, help="页面总播放")
    parser.add_argument("--paid", type=int, help="页面单列的投放播放")
    args = parser.parse_args()
    if len(args.points) < 2:
        parser.error("请至少提供两个同口径的时间点")
    if (args.plays is None) != (args.paid is None):
        parser.error("比较投放量与总量需同时提供 --plays 和 --paid，未知时两个都省略")
    if args.plays is not None and (args.plays <= 0 or args.paid < 0):
        parser.error("总播放须大于零，投放播放不能为负")
    try:
        print(render(args.points))
    except ValueError as exc:
        parser.error(str(exc))
    print("\n末值/前值只比较相邻曲线读数，不能据此认定流失原因。")
    if any(b[j] > a[j] for a, b in zip(args.points, args.points[1:])
           for j in range(1, len(a))):
        print("曲线有回升，请核实回看、跳转和统计口径，不将比值解释为继续观看的概率。")
    if args.plays is not None:
        if args.paid > args.plays:
            print("投放大于总量，先核对口径和时间窗口，未计算比值。")
        else:
            print(f"投放读数 ÷ 总播放读数约 {args.paid / args.plays:.1%}。"
                  "仅作量级提示，不能反推自然流量、自然留存或账号状态。")


if __name__ == "__main__":
    main()
