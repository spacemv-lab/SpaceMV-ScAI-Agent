from __future__ import annotations

import base64
import io
import os
import re
from typing import Any

from fastmcp import FastMCP

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager as fm
except Exception as import_error:  # pragma: no cover
    plt = None
    fm = None
    _IMPORT_ERROR = import_error
else:
    _IMPORT_ERROR = None


mcp = FastMCP("chart")

_CHINESE_FONT_CANDIDATES = [
    "Microsoft YaHei",
    "SimHei",
    "SimSun",
    "Noto Sans CJK SC",
    "Source Han Sans CN",
    "WenQuanYi Zen Hei",
    "PingFang SC",
    "Heiti SC",
    "Arial Unicode MS",
]
_selected_font: str | None = None
_selected_font_prop: Any = None
_NUMERIC_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$")
_FONT_PATH_ENV_KEYS = ("SCAI_CHART_FONT_PATH", "MPL_CHINESE_FONT_PATH")
_FONT_FILE_KEYWORDS = [
    "notosanscjk",
    "noto sans cjk",
    "sourcehansans",
    "source han sans",
    "wqy-zenhei",
    "wqy_microhei",
    "simhei",
    "simsun",
    "msyh",
    "yahei",
    "pingfang",
    "heiti",
    "droidsansfallback",
    "sarasa",
]


def _to_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    return [value]


def _parse_float(value: Any) -> float:
    if isinstance(value, bool):
        raise ValueError("布尔值不能作为数值")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        s = value.strip().replace(",", "")
        if not s:
            raise ValueError("空字符串不能作为数值")
        if s.endswith("%"):
            s = s[:-1].strip()
        if _NUMERIC_RE.match(s):
            return float(s)
    raise ValueError(f"无法解析为数值: {value!r}")


def _is_non_numeric_label(value: Any) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return False
    if not isinstance(value, str):
        return True
    try:
        _parse_float(value)
        return False
    except Exception:
        return True


def _normalize_xy_inputs(x_values: list[Any], y_values: list[Any]) -> tuple[list[str], list[Any], list[str]]:
    """Try to strip common header rows/labels in chart inputs."""
    notes: list[str] = []

    x = [str(v).strip() for v in x_values]
    y = list(y_values)

    if not x or not y:
        return x, y, notes

    # Case A: both x and y include header in first row.
    if len(x) == len(y) and len(x) >= 2 and _is_non_numeric_label(x[0]) and _is_non_numeric_label(y[0]):
        x = x[1:]
        y = y[1:]
        notes.append("已自动移除首行表头")
        return x, y, notes

    # Case B: y has one extra header item.
    if len(y) == len(x) + 1 and len(y) >= 2 and _is_non_numeric_label(y[0]):
        y = y[1:]
        notes.append("已自动移除 y 首项表头")
        return x, y, notes

    # Case C: x has one extra header item.
    if len(x) == len(y) + 1 and len(x) >= 2 and _is_non_numeric_label(x[0]):
        x = x[1:]
        notes.append("已自动移除 x 首项表头")
        return x, y, notes

    return x, y, notes


def _to_float_list(values: list[Any]) -> tuple[list[float], list[str]]:
    notes: list[str] = []

    parsed: list[float] = []
    failed: list[tuple[int, Any]] = []
    for idx, item in enumerate(values):
        try:
            parsed.append(_parse_float(item))
        except Exception:
            failed.append((idx, item))

    if not failed:
        return parsed, notes

    # Allow one common case: first item is label, rest are numeric.
    if len(failed) == 1 and failed[0][0] == 0 and len(values) > 1:
        tail = [_parse_float(v) for v in values[1:]]
        notes.append("已自动忽略 y 首项非数值标签")
        return tail, notes

    first_bad = failed[0]
    raise ValueError(f"y 包含非数值项: index={first_bad[0]}, value={first_bad[1]!r}")


def _font_name_from_path(path: str) -> tuple[str, Any]:
    if fm is None:
        return "", None
    fm.fontManager.addfont(path)
    font_prop = fm.FontProperties(fname=path)
    font_name = font_prop.get_name() or os.path.basename(path)
    return font_name, font_prop


def _pick_font_from_env_path() -> tuple[str, Any]:
    for env_key in _FONT_PATH_ENV_KEYS:
        font_path = os.getenv(env_key, "").strip()
        if not font_path or not os.path.isfile(font_path):
            continue
        try:
            font_name, font_prop = _font_name_from_path(font_path)
            if font_name and font_prop is not None:
                return f"{font_name} ({font_path})", font_prop
        except Exception:
            continue
    return "", None


def _pick_font_from_registered_names() -> tuple[str, Any]:
    if fm is None:
        return "", None
    available_fonts = {font.name for font in fm.fontManager.ttflist}
    for candidate in _CHINESE_FONT_CANDIDATES:
        if candidate in available_fonts:
            return candidate, fm.FontProperties(family=candidate)
    return "", None


def _collect_system_font_files() -> list[str]:
    paths: set[str] = set()

    if fm is not None:
        try:
            paths.update(fm.findSystemFonts(fontext="ttf"))
        except Exception:
            pass
        try:
            paths.update(fm.findSystemFonts(fontext="otf"))
        except Exception:
            pass

    font_roots = [
        "/usr/share/fonts",
        "/usr/local/share/fonts",
        os.path.expanduser("~/.fonts"),
        "C:\\Windows\\Fonts",
    ]
    for root in font_roots:
        if not os.path.isdir(root):
            continue
        for dir_path, _, file_names in os.walk(root):
            for file_name in file_names:
                lower = file_name.lower()
                if lower.endswith((".ttf", ".otf", ".ttc")):
                    paths.add(os.path.join(dir_path, file_name))

    return list(paths)


def _pick_font_from_system_files() -> tuple[str, Any]:
    if fm is None:
        return "", None
    font_files = _collect_system_font_files()

    for path in font_files:
        file_name = os.path.basename(path).lower()
        if not any(keyword in file_name for keyword in _FONT_FILE_KEYWORDS):
            continue
        try:
            font_name, font_prop = _font_name_from_path(path)
            if font_name and font_prop is not None:
                return f"{font_name} ({path})", font_prop
        except Exception:
            continue
    return "", None


def _setup_chinese_font() -> tuple[str, Any]:
    """Configure matplotlib Chinese font and return selected font description + FontProperties."""
    global _selected_font, _selected_font_prop
    if _selected_font is not None:
        return _selected_font, _selected_font_prop

    chosen = ""
    font_prop = None

    chosen, font_prop = _pick_font_from_env_path()
    if not chosen:
        chosen, font_prop = _pick_font_from_registered_names()
    if not chosen:
        chosen, font_prop = _pick_font_from_system_files()

    matplotlib.rcParams["axes.unicode_minus"] = False

    current = matplotlib.rcParams.get("font.sans-serif", [])
    if isinstance(current, str):
        current = [current]
    current = [name for name in current if name]

    if chosen:
        chosen_name_for_rc = chosen.split(" (", 1)[0]
        sanitized_current = [name for name in current if name != chosen_name_for_rc]
        matplotlib.rcParams["font.family"] = "sans-serif"
        matplotlib.rcParams["font.sans-serif"] = [chosen_name_for_rc] + sanitized_current
    else:
        fallback = [name for name in _CHINESE_FONT_CANDIDATES if name not in current]
        matplotlib.rcParams["font.family"] = "sans-serif"
        matplotlib.rcParams["font.sans-serif"] = current + fallback

    _selected_font = chosen
    _selected_font_prop = font_prop
    return _selected_font, _selected_font_prop


def _apply_axis_font(ax: Any, font_prop: Any) -> None:
    if font_prop is None:
        return
    try:
        ax.title.set_fontproperties(font_prop)
        ax.xaxis.label.set_fontproperties(font_prop)
        ax.yaxis.label.set_fontproperties(font_prop)
        for tick in ax.get_xticklabels() + ax.get_yticklabels():
            tick.set_fontproperties(font_prop)
    except Exception:
        pass


@mcp.tool()
def draw_chart(
    chart_type: str,
    title: str,
    x: list[str] | str,
    y: list[float] | list[int] | str,
    xlabel: str = "",
    ylabel: str = "",
) -> str:
    """
    根据输入数据绘制图表，并返回可在 Markdown 中直接显示的图片。
    Args:
        chart_type: 图表类型，可选 line / bar / scatter / pie
        title: 图表标题
        x: X 轴数据（数组或逗号分隔字符串）
        y: Y 轴数据（数组或逗号分隔字符串）
        xlabel: X 轴名称（可选）
        ylabel: Y 轴名称（可选）
    Returns:
        Markdown 图片字符串（data:image/png;base64,...）
    """
    if plt is None:
        return f"图表工具不可用：matplotlib 导入失败：{_IMPORT_ERROR}"

    selected_font, selected_font_prop = _setup_chinese_font()

    raw_x = _to_list(x)
    raw_y = _to_list(y)
    x_values, y_raw_values, normalize_notes = _normalize_xy_inputs(raw_x, raw_y)
    y_values, y_notes = _to_float_list(y_raw_values)

    if not x_values or not y_values:
        return "图表绘制失败：x 或 y 为空"

    chart_type_normalized = (chart_type or "").strip().lower()
    if chart_type_normalized != "pie" and len(x_values) != len(y_values):
        return (
            "图表绘制失败：x 与 y 长度不一致。"
            f" x={len(x_values)}, y={len(y_values)}"
            f"; x_head={x_values[:3]}, y_head={y_values[:3]}"
        )

    fig, ax = plt.subplots(figsize=(8, 4.8), dpi=140)

    try:
        if chart_type_normalized == "line":
            ax.plot(x_values, y_values, marker="o", linewidth=2)
        elif chart_type_normalized == "bar":
            ax.bar(x_values, y_values)
        elif chart_type_normalized == "scatter":
            ax.scatter(x_values, y_values, s=45)
        elif chart_type_normalized == "pie":
            if len(x_values) != len(y_values):
                return (
                    "图表绘制失败：饼图要求 x 与 y 长度一致。"
                    f" x={len(x_values)}, y={len(y_values)}"
                )
            pie_kwargs: dict[str, Any] = {}
            if selected_font_prop is not None:
                pie_kwargs["textprops"] = {"fontproperties": selected_font_prop}
            ax.pie(y_values, labels=x_values, autopct="%1.1f%%", **pie_kwargs)
            ax.axis("equal")
        else:
            return f"图表绘制失败：不支持的 chart_type={chart_type}"

        if selected_font_prop is not None:
            ax.set_title(title or "Chart", fontproperties=selected_font_prop)
        else:
            ax.set_title(title or "Chart")
        if chart_type_normalized != "pie":
            if xlabel:
                if selected_font_prop is not None:
                    ax.set_xlabel(xlabel, fontproperties=selected_font_prop)
                else:
                    ax.set_xlabel(xlabel)
            if ylabel:
                if selected_font_prop is not None:
                    ax.set_ylabel(ylabel, fontproperties=selected_font_prop)
                else:
                    ax.set_ylabel(ylabel)
            ax.grid(alpha=0.2)
        _apply_axis_font(ax, selected_font_prop)

        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png")
        buf.seek(0)
        image_b64 = base64.b64encode(buf.read()).decode("utf-8")

        notes: list[str] = []
        if selected_font:
            notes.append(f"已使用字体：{selected_font}")
        else:
            notes.append(
                "未检测到可用中文字体。请安装 Noto Sans CJK SC/WenQuanYi 或设置 "
                "SCAI_CHART_FONT_PATH=/path/to/font.ttf"
            )
        notes.extend(normalize_notes)
        notes.extend(y_notes)
        note_text = "；".join(dict.fromkeys(notes))

        return f"{note_text}\n\n![{title or 'chart'}](data:image/png;base64,{image_b64})"
    finally:
        plt.close(fig)


if __name__ == "__main__":
    mcp.run()
