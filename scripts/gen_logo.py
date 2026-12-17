# -*- coding: utf-8 -*-
"""生成 LaputaSnap 最终标识 SVG（严格三重对称的精细化版本）。

来源：用户提供的手绘稿 E:/downloads/laputasnap.svg（Adobe Illustrator 导出，3640×2048 宽画布）。
原稿三片叶片与三枚三角形为手工绘制，尺寸/位置存在 0.5%~4% 的偏差：
  - 三角形底边 428 / 430 / 432，高 373.90 / 376.02 / 373.96，顶点横向偏移 0.78 / 0.02 / 1.00；
  - 叶片是同一形状旋转 120° 的近似副本，采样点云平均最近距离偏差 24~40（约 1000 单位尺度）；
  - 第二片叶片的 path 末尾还有一段无效的多余坐标对 `336.65-579.35`（浏览器会忽略）。
本脚本以精确几何重建：
  - 叶片：精确 60°/120° 平行四边形 + 单个标准圆角（半径 r=d/√3），三条叶片由同一 <use> 绕中心旋转 120°/240° 得到，数学上完全一致；
  - 三角形：统一底边 430、高 374.627（等边高 372.39，保留原稿略高的观感），顶点严格居中，
    三个位置按半径 442.742、基准角 2.713° 的 120° 三等分放置，形状与间距完全一致；
  - 配色：石墨蓝灰 #2A3140（叶片）+ 工业橙 #FF5A1F（三角形）；
  - 画布：改为正方形 0 0 512 512，标识在画布中居中，便于直接用作应用图标 / favicon。
"""
from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = 512 / 1760                     # 原画布单位 -> 512 正方形画布
OX, OY = -940 * S, -108 * S       # 原画布偏移
C0 = (1819.7633333333333, 1205.5611111111111)
R = 442.7415378935546
THETA = 2.713
TRI_B, TRI_H = 430.0, 374.6266666666667

GRAPHITE = "#2A3140"
ORANGE = "#FF5A1F"

U = (0.5, math.sqrt(3) / 2)        # 60° 长边方向
V = (-0.5, math.sqrt(3) / 2)        # 120° 斜切方向
Q = (1820.43, 211.68)               # 叶片外侧尖角（理论交点）
D = 87.77                           # 圆角切点距尖角
RAD = D / math.sqrt(3)               # 圆角半径（内角 60°）
LEN = 798.20                        # 长边长度
CUT = 321.62                        # 斜切长度


def f(x: float) -> str:
    return ("%.3f" % x).rstrip("0").rstrip(".")


def tx(x: float, y: float) -> tuple[float, float]:
    return x * S + OX, y * S + OY


def fp(p: tuple[float, float]) -> str:
    x, y = tx(*p)
    return f"{f(x)},{f(y)}"


def blade_d() -> str:
    A = (Q[0] + D * V[0], Q[1] + D * V[1])
    B = (Q[0] + D * U[0], Q[1] + D * U[1])
    P1 = (Q[0] + LEN * U[0], Q[1] + LEN * U[1])
    P2 = (P1[0] + CUT * V[0], P1[1] + CUT * V[1])
    P3 = (Q[0] + CUT * V[0], Q[1] + CUT * V[1])
    return (f"M{fp(A)}A{f(RAD * S)},{f(RAD * S)} 0 0 1 {fp(B)}"
            f"L{fp(P1)}L{fp(P2)}L{fp(P3)}Z")


def triangle(k: int) -> str:
    a = math.radians(THETA + 120 * k)
    cx, cy = C0[0] + R * math.cos(a), C0[1] + R * math.sin(a)
    yb, ya = cy + TRI_H / 3, cy - 2 * TRI_H / 3
    pts = [(cx - TRI_B / 2, yb), (cx + TRI_B / 2, yb), (cx, ya)]
    return '  <polygon points="' + " ".join(fp(p) for p in pts) + f'" fill="{ORANGE}" />'


def build(scale: float = 1.0, note: str = "") -> str:
    cx, cy = tx(*C0)
    wrap = ("" if scale == 1.0 else
            f'  <g transform="translate(256 256) scale({f(scale)}) translate(-256 -256)">\n')
    close = "" if scale == 1.0 else "  </g>\n"
    indent = "    "
    blade = f'    <path id="blade" d="{blade_d()}" fill="{GRAPHITE}" />'
    uses = "\n".join(indent + u for u in (
        '<use href="#blade" />',
        f'<use href="#blade" transform="rotate(120 {f(cx)} {f(cy)})" />',
        f'<use href="#blade" transform="rotate(240 {f(cx)} {f(cy)})" />'))
    tris = "\n".join(indent + line.strip() for line in (triangle(k) for k in range(3)))
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
  <!-- LaputaSnap 标识：三片石墨蓝灰 {GRAPHITE} 叶片 + 三枚工业橙 {ORANGE} 三角形，严格 120° 三重旋转对称{note} -->
{wrap}  <defs>
{blade}
  </defs>
  <g id="blades">
{uses}
  </g>
  <g id="triangles">
{tris}
  </g>
{close}</svg>
'''


if __name__ == "__main__":
    logo = build()
    (ROOT / "frontend" / "assets" / "logo.svg").write_text(logo, encoding="utf-8")
    (ROOT / "release" / "LaputaSnap-Logo.svg").write_text(logo, encoding="utf-8")
    tray = build(1.05, "；托盘版整体放大 1.05 倍以便小尺寸辨识")
    (ROOT / "frontend" / "assets" / "tray.svg").write_text(tray, encoding="utf-8")
    print("written: frontend/assets/logo.svg, frontend/assets/tray.svg, release/LaputaSnap-Logo.svg")
