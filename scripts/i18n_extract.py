"""从 frontend/index.html 提取所有含中文的用户可见文案，输出待翻译清单。

用法：
    python scripts/i18n_extract.py [--out build/_i18n_keys.json] [--stats]

提取范围：
  1. HTML 静态文本节点（排除 script/style/注释）
  2. HTML 可见属性：placeholder / title / data-tip / aria-label / alt
  3. JS 字符串字面量（'...'、"..."、`...`）：
     - 不含 HTML 标签的：整串作为一个键（模板字面量里的 ${...} 归一化为 {0}、{1}…）
     - 含 HTML 标签的：按标签切出纯文本片段与可见属性值，再作为键
     - <option> 之类文本也包含在内
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "frontend" / "index.html"
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]")
ATTR_RE = re.compile(r'\b(placeholder|title|data-tip|aria-label|alt)="([^"]*)"')


def has_cjk(s: str) -> bool:
    return bool(CJK_RE.search(s))


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def html_extract(fragment: str, keys: set[str]) -> None:
    """从一段 HTML 片段里提取文本节点与可见属性值。"""
    frag = re.sub(r"<!--.*?-->", " ", fragment, flags=re.S)
    frag = re.sub(r"<(script|style)\b.*?</\1>", " ", frag, flags=re.S | re.I)
    for m in ATTR_RE.finditer(frag):
        v = norm_ws(m.group(2))
        if v and has_cjk(v):
            keys.add(v)
    # 去掉标签后剩下的都是文本节点（逐个标签之间的片段）
    for chunk in re.split(r"<[^>]*>", frag):
        v = norm_ws(chunk)
        if v and has_cjk(v):
            keys.add(v)


def extract_js_strings(src: str) -> list[tuple[str, str, bool]]:
    """扫描 JS 源码，返回 (kind, value, is_template)。value 里模板表达式换成 {0},{1}…"""
    out: list[tuple[str, str, bool]] = []
    i, n = 0, len(src)
    # 上一个有意义的 token，用于区分正则字面量与除号
    prev_significant = ""
    while i < n:
        ch = src[i]
        if ch in "'\"":
            quote = ch
            i += 1
            buf = []
            while i < n:
                c = src[i]
                if c == "\\":
                    if i + 1 < n:
                        buf.append(src[i:i + 2])
                        i += 2
                        continue
                    i += 1
                    break
                if c == quote:
                    i += 1
                    break
                if c == "\n":
                    i += 1
                    break
                buf.append(c)
                i += 1
            out.append((quote, "".join(buf), False))
            prev_significant = "str"
            continue
        if ch == "`":
            i += 1
            buf = []
            idx = 0
            while i < n:
                c = src[i]
                if c == "\\":
                    if i + 1 < n:
                        buf.append(src[i:i + 2])
                        i += 2
                        continue
                    i += 1
                    break
                if c == "`":
                    i += 1
                    break
                if c == "$" and i + 1 < n and src[i + 1] == "{":
                    # 跳过 ${...}（里层可能还有字符串/模板/大括号）
                    depth = 1
                    j = i + 2
                    while j < n and depth:
                        cj = src[j]
                        if cj in "'\"`":
                            q = cj
                            j += 1
                            while j < n:
                                if src[j] == "\\":
                                    j += 2
                                    continue
                                if src[j] == q:
                                    j += 1
                                    break
                                j += 1
                            continue
                        if cj == "{":
                            depth += 1
                        elif cj == "}":
                            depth -= 1
                        j += 1
                    buf.append("{%d}" % idx)
                    idx += 1
                    i = j
                    continue
                buf.append(c)
                i += 1
            out.append(("`", "".join(buf), True))
            prev_significant = "str"
            continue
        if ch == "/" and i + 1 < n and src[i + 1] == "/":
            j = src.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if ch == "/" and i + 1 < n and src[i + 1] == "*":
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if ch == "/" and prev_significant in ("", "(", ",", "=", ":", "[", "!", "&", "|", "?", "{", ";", "return", "=>", "+", "-", "*", "%", "<", ">"):
            # 正则字面量
            j = i + 1
            in_cls = False
            while j < n:
                cj = src[j]
                if cj == "\\":
                    j += 2
                    continue
                if cj == "[":
                    in_cls = True
                elif cj == "]":
                    in_cls = False
                elif cj == "/" and not in_cls:
                    j += 1
                    break
                elif cj == "\n":
                    break
                j += 1
            i = j
            prev_significant = "regex"
            continue
        if ch.isalnum() or ch in "_$":
            j = i
            while j < n and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            prev_significant = src[i:j]
            i = j
            continue
        if not ch.isspace():
            prev_significant = ch
        i += 1
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "build" / "_i18n_keys.json"))
    ap.add_argument("--stats", action="store_true")
    args = ap.parse_args()

    src = SRC.read_text(encoding="utf-8")
    keys: set[str] = set()

    # 1) HTML（逐段：把 script 块挖掉后提取）
    scripts = list(re.finditer(r"<script\b[^>]*>(.*?)</script>", src, re.S))
    html_parts = []
    last = 0
    for m in scripts:
        html_parts.append(src[last:m.start()])
        last = m.end()
    html_parts.append(src[last:])
    html_extract("\n".join(html_parts), keys)

    # 2) JS 字符串
    n_lit = 0
    for m in scripts:
        body = m.group(1)
        if not body.strip():
            continue
        for kind, value, is_tpl in extract_js_strings(body):
            if not value:
                continue
            # 模板字面量里的 HTML：提取文本片段/属性
            if "<" in value and ">" in value and re.search(r"</?[a-zA-Z][^>]*>", value):
                html_extract(value, keys)
                # 同时保留纯文本片段里带占位符的形式（上面 html_extract 已按标签切分，
                # 占位符 {0} 保留在片段中）
                continue
            # 换行/缩进归一
            v = norm_ws(value)
            if v and has_cjk(v):
                keys.add(v)
                n_lit += 1

    all_keys = sorted(keys)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"version": 1, "keys": all_keys}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"extracted {len(all_keys)} unique strings (js literals {n_lit}) -> {out_path}")
    if args.stats:
        patterns = [k for k in all_keys if re.search(r"\{\d+\}", k)]
        print("with placeholders:", len(patterns))
        for k in all_keys[:25]:
            print("  ", k[:80])
    return 0


if __name__ == "__main__":
    sys.exit(main())
