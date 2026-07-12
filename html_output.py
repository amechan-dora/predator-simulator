"""シミュレーション結果を一般視聴者向けに単一HTMLファイルで出力する"""

import csv
import datetime
import html
import math
import os
import re
from collections import Counter
from typing import Callable, Dict, List, Optional, Tuple

from config import GameConfig


HTML_FILENAME = "result.html"
CSV_FILENAME = "result_trials.csv"

# 分析CSVファイル名（analyzer.py の出力と一致させる）
ANALYSIS_CSV_REACH_ALL = "reach_rate_all_trials.csv"
ANALYSIS_CSV_REACH_CLEAR = "reach_rate_clear_trials.csv"
ANALYSIS_CSV_CLEARANCE = "clearance_rate_analysis.csv"
ANALYSIS_CSV_CUTOFF_EFFECT = "cutoff_effect_analysis.csv"

CELL_VALUE_RE = re.compile(r"([\d.]+)%(?:\((\d+)\))?")


def generate_html_report(
    output_dir: str,
    results: List[int],
    cutoff_counts: Dict[int, int],
    cutoff_rules_snapshot: List,
    first_snapshot: Optional[Dict],
    best_snapshot: Optional[Dict],
    mode_label: str,
    success_times: Optional[List[float]] = None,
    time_per_node_seconds: float = 30.0,
) -> str:
    """結果HTMLを output_dir に書き出し、保存先パスを返す"""
    n_effective = len(results)
    threshold = GameConfig.FIXED_THRESHOLD
    success = sum(1 for r in results if r >= threshold)
    avg = (sum(results) / n_effective) if n_effective else 0.0
    success_rate = (success / n_effective) if n_effective else 0.0
    total_cutoff = sum(cutoff_counts.values())
    total_started = n_effective + total_cutoff

    histogram_svg = _render_histogram_svg(results, threshold)
    summary_rows = [
        ("実行モード", mode_label),
        ("クリア閾値", f"{threshold} バトル以上"),
        ("開始した試行数", f"{total_started:,}"),
        ("足切り試行数", f"{total_cutoff:,}"),
        ("有効試行数（ゴール到達）", f"{n_effective:,}"),
        ("成功数", f"{success:,}"),
        ("成功率（有効試行ベース）", f"{success_rate:.4%}"),
        ("平均バトル数（有効試行）", f"{avg:.2f}"),
    ]
    # 成功試行のクリア時間統計（1成功までの累積時間。ゲーム間クールタイム30秒含む）
    if success_times:
        times_min = [t / 60.0 for t in success_times]
        avg_t = sum(times_min) / len(times_min)
        note = f"1マス踏破 = {time_per_node_seconds:.0f} 秒、試行間クールタイム {time_per_node_seconds:.0f} 秒込み"
        summary_rows.append(("クリアまでの平均時間", f"{avg_t:.1f} 分", note))
        if len(times_min) > 1:
            summary_rows.append(("最短クリア時間", f"{min(times_min):.1f} 分"))
            summary_rows.append(("最長クリア時間", f"{max(times_min):.1f} 分"))

    cutoff_table_html = _render_cutoff_table(cutoff_counts, cutoff_rules_snapshot, total_started)
    path_diagram_html = _render_path_diagrams(first_snapshot, best_snapshot)
    analysis_html = _render_analysis_heatmaps(output_dir)

    generated_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    html_doc = _HTML_TEMPLATE.format(
        title="プレデターシミュレーター 結果",
        summary_rows=_render_kv_table(summary_rows),
        histogram_svg=histogram_svg,
        cutoff_table=cutoff_table_html,
        path_diagram=path_diagram_html,
        analysis_section=analysis_html,
        generated_at=html.escape(generated_at),
    )

    out_path = os.path.join(output_dir, HTML_FILENAME)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_doc)

    _write_trials_csv(output_dir, results, threshold)
    return out_path


def _write_trials_csv(output_dir: str, results: List[int], threshold: int):
    """試行結果を1行1試行のCSVで出す（Excelで開けるように）"""
    path = os.path.join(output_dir, CSV_FILENAME)
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("試行番号,バトル数,成功\n")
        for i, r in enumerate(results, start=1):
            f.write(f"{i},{r},{'YES' if r >= threshold else 'NO'}\n")


def _render_kv_table(rows) -> str:
    parts = []
    for row in rows:
        if len(row) == 2:
            k, v = row
            note = None
        else:
            k, v, note = row
        note_html = f'<span class="kv-note">※{html.escape(note)}</span>' if note else ''
        parts.append(f"<tr><th>{html.escape(k)}</th><td>{html.escape(v)}{note_html}</td></tr>")
    return f"<table class='kv'>{''.join(parts)}</table>"


def _render_cutoff_table(cutoff_counts: Dict[int, int], rules_snapshot, total_started: int) -> str:
    if not rules_snapshot:
        return "<p class='placeholder'>足切りルール: なし</p>"
    rows = ["<tr><th>足切りポイント</th><th>ルール</th><th>発生数</th><th>発生率</th></tr>"]
    for i, rule in enumerate(rules_snapshot):
        step, battle = rule
        count = cutoff_counts.get(i, 0)
        rate = (count / total_started) if total_started else 0
        rows.append(
            f"<tr><td>{i + 1}</td>"
            f"<td>{step}マス目でバトル数 {battle} 未満なら終了</td>"
            f"<td>{count:,}</td>"
            f"<td>{rate:.2%}</td></tr>"
        )
    return f"<table class='data'>{''.join(rows)}</table>"


def _render_histogram_svg(results: List[int], threshold: int) -> str:
    if not results:
        return "<p class='placeholder'>データなし</p>"

    counts = Counter(results)
    min_v = 0
    max_v = max(max(counts.keys()), threshold + 5)
    bins = list(range(min_v, max_v + 1))
    values = [counts.get(b, 0) for b in bins]
    max_count = max(values) if values else 1

    width = 860
    height = 320
    margin_left = 50
    margin_right = 20
    margin_top = 20
    margin_bottom = 40
    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom
    bar_w = plot_w / len(bins)

    parts = [
        f'<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" class="histogram">'
    ]

    # 軸
    parts.append(
        f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{margin_top + plot_h}" stroke="#888"/>'
    )
    parts.append(
        f'<line x1="{margin_left}" y1="{margin_top + plot_h}" x2="{margin_left + plot_w}" y2="{margin_top + plot_h}" stroke="#888"/>'
    )

    # Y軸目盛（5刻み）
    for i in range(0, 6):
        y_val = max_count * i / 5
        y = margin_top + plot_h - (y_val / max_count * plot_h if max_count else 0)
        parts.append(
            f'<line x1="{margin_left - 4}" y1="{y}" x2="{margin_left}" y2="{y}" stroke="#888"/>'
        )
        parts.append(
            f'<text x="{margin_left - 6}" y="{y + 4}" text-anchor="end" font-size="11" fill="#555">{int(y_val)}</text>'
        )

    # 棒
    total_shown = sum(values) or 1
    for idx, (b, v) in enumerate(zip(bins, values)):
        x = margin_left + idx * bar_w
        h_ = (v / max_count * plot_h) if max_count else 0
        y = margin_top + plot_h - h_
        color = "#5a9bd4" if b < threshold else "#e67b3a"
        zone = "クリア閾値以上" if b >= threshold else "クリア閾値未満"
        pct = v / total_shown * 100
        tip_html = (
            '<div class="tip-header">'
            f'<span class="tip-type-main">バトル数 {b}</span>'
            '</div>'
            '<div class="tip-divider"></div>'
            '<div class="tip-battles-label">この回数で終わった試行</div>'
            f'<div class="tip-battles-val">{v:,}<span class="unit">試行</span></div>'
            '<div class="tip-divider"></div>'
            '<div class="tip-details">'
            f'<div>全体比: {pct:.2f}%</div>'
            f'<div>判定: {zone}</div>'
            '</div>'
        )
        tip_attr = html.escape(tip_html, quote=True)
        parts.append(
            f'<rect class="hist-bar" x="{x + 1}" y="{y}" width="{max(bar_w - 2, 1)}" height="{h_}" fill="{color}" '
            f'data-tooltip-html="{tip_attr}"/>'
        )

    # X軸ラベル（5刻み）
    for idx, b in enumerate(bins):
        if b % 5 == 0:
            x = margin_left + idx * bar_w + bar_w / 2
            parts.append(
                f'<text x="{x}" y="{margin_top + plot_h + 16}" text-anchor="middle" font-size="11" fill="#555">{b}</text>'
            )

    # 閾値ライン
    threshold_idx = bins.index(threshold) if threshold in bins else None
    if threshold_idx is not None:
        tx = margin_left + threshold_idx * bar_w
        parts.append(
            f'<line x1="{tx}" y1="{margin_top}" x2="{tx}" y2="{margin_top + plot_h}" stroke="#c0392b" stroke-dasharray="4 3"/>'
        )
        parts.append(
            f'<text x="{tx + 4}" y="{margin_top + 12}" font-size="11" fill="#c0392b">クリア閾値 {threshold}</text>'
        )

    parts.append(
        f'<text x="{margin_left + plot_w / 2}" y="{height - 6}" text-anchor="middle" font-size="12" fill="#333">バトル数</text>'
    )
    parts.append(
        f'<text x="14" y="{margin_top + plot_h / 2}" text-anchor="middle" font-size="12" fill="#333" transform="rotate(-90 14 {margin_top + plot_h / 2})">試行数</text>'
    )

    parts.append("</svg>")
    return "".join(parts)


# ---------------------------------------------------------------------------
# 経路図（六角形ハニカム）
# ---------------------------------------------------------------------------

NODE_TYPE_COLORS = {
    # 戦闘稼ぎ系（暖色＋紫）
    'battle': '#e67e7e',       # 赤
    'seiei': '#f7b733',        # 橙
    'w_battle': '#a569bd',     # 紫（蟲系）
    'warm_event': '#d1a3ff',   # 薄紫（蟲系）
    # 中立色（イベント・ボーナス）
    'event': '#58d68d',        # 緑
    'bonus': '#f4d03f',        # 黄
    # 戦闘稼ぎ薄い系（寒色・無彩色）
    'shop': '#3498db',         # 青（戦闘稼げない代表）
    'challenge': '#7fb3d5',    # 薄青
    'void': '#d5dbdb',         # 薄灰（何もなし）
}
NODE_TYPE_JP = {
    'battle': 'バトル',
    'w_battle': '蟲バトル',
    'seiei': '精鋭',
    'warm_event': '蟲イベント',
    'event': 'イベント',
    'bonus': 'ボーナス',
    'shop': 'ショップ',
    'challenge': 'チャレンジ',
    'void': '虚無',
}

# ノード内に表示する短縮ラベル（六角形内に収まるサイズ）
NODE_TYPE_SHORT = {
    'battle': '戦',
    'w_battle': '蟲戦',
    'seiei': '精鋭',
    'warm_event': '蟲イ',
    'event': 'イベ',
    'bonus': '報酬',
    'shop': '店',
    'challenge': '挑戦',
    'void': '虚無',
}

SPECIAL_COLORS = {
    'start': '#27ae60',       # 濃緑（出発点、目立つ）
    'goal': '#e74c3c',        # 鮮赤（次元界3の最終ゴール）
    'boss': '#c0392b',        # 濃赤（次元界1/2の中ボス＝AG, BG）
    'checkpoint': '#48c9b0',  # ターコイズ（BT, CT）
}


def _render_path_diagrams(first_snapshot: Optional[Dict], best_snapshot: Optional[Dict]) -> str:
    parts = []
    if first_snapshot:
        trial_num = first_snapshot.get('trial_number', '?')
        total = first_snapshot.get('total_value', 0)
        parts.append(f"<h3>初回到達試行（試行#{trial_num} / バトル数 {total}）</h3>")
        parts.append(_render_single_map(first_snapshot, label="初回"))
    if best_snapshot:
        trial_num = best_snapshot.get('trial_number', '?')
        total = best_snapshot.get('total_value', 0)
        parts.append(f"<h3>最高報酬試行（試行#{trial_num} / バトル数 {total}）</h3>")
        parts.append(_render_single_map(best_snapshot, label="最高報酬"))
    if not parts:
        return "<p class='placeholder'>経路データがありません</p>"
    legend = _render_node_type_legend()
    return legend + "".join(parts)


def _render_node_type_legend() -> str:
    items = []
    for key, color in NODE_TYPE_COLORS.items():
        items.append(
            f"<span class='lg-item'><span class='lg-swatch' style='background:{color}'></span>{html.escape(NODE_TYPE_JP[key])}</span>"
        )
    items.append(f"<span class='lg-item'><span class='lg-swatch' style='background:{SPECIAL_COLORS['start']}'></span>スタート</span>")
    items.append(f"<span class='lg-item'><span class='lg-swatch' style='background:{SPECIAL_COLORS['checkpoint']}'></span>チェックポイント</span>")
    items.append(f"<span class='lg-item'><span class='lg-swatch' style='background:{SPECIAL_COLORS['boss']}'></span>ボス</span>")
    items.append(f"<span class='lg-item'><span class='lg-swatch' style='background:{SPECIAL_COLORS['goal']}'></span>ゴール</span>")
    return f"<div class='node-legend'>{''.join(items)}</div>"


def _classify_area(node: str) -> Optional[str]:
    if node == "S" or node == "AG":
        return "A"
    if node.startswith("A") and "_" in node:
        return "A"
    if node in ("BT", "BG"):
        return "B"
    if node.startswith("B") and "_" in node:
        return "B"
    if node in ("CT", "CG"):
        return "C"
    if node.startswith("C") and "_" in node:
        return "C"
    return None


def _node_position_local(node: str, area: str) -> Tuple[float, float]:
    """エリア内ローカル座標 (col, row) を返す"""
    if area == "A":
        if node == "S":
            return (0.0, 2.0)
        if node == "AG":
            return (4.0, 2.0)
        c = int(node[1])
        r = int(node[3])
        return (float(r), float(c))
    if area == "B":
        if node == "BT":
            return (0.0, 2.0)
        if node == "BG":
            return (6.0, 2.0)
        c = int(node[1])
        r = int(node[3])
        return (float(r), float(c - 1))
    if area == "C":
        if node == "CT":
            return (0.0, 2.0)
        if node == "CG":
            return (3.0, 2.0)
        c = int(node[1])
        r = int(node[3])
        return (float(r), float(c))
    return (0.0, 2.0)


def _render_single_map(snapshot: Dict, label: str) -> str:
    graph = snapshot.get('graph') or {}
    path = snapshot.get('path') or []
    path_details = snapshot.get('path_details') or []
    initial_types = snapshot.get('initial_node_types') or {}
    final_types = snapshot.get('final_node_types') or {}
    conversion_logs = snapshot.get('conversion_logs') or {}
    player_action_logs = snapshot.get('player_action_logs') or {}

    if not graph:
        return "<p class='placeholder'>マップ情報がありません</p>"

    path_index = {n: i for i, n in enumerate(path)}
    detail_by_node = {d['node']: d for d in path_details}

    # エリア別にノード分類
    area_nodes: Dict[str, List[str]] = {"A": [], "B": [], "C": []}
    for n in graph.keys():
        a = _classify_area(n)
        if a:
            area_nodes[a].append(n)

    ctx = dict(
        graph=graph, path_index=path_index, detail_by_node=detail_by_node,
        initial_types=initial_types, final_types=final_types,
        conversion_logs=conversion_logs, player_action_logs=player_action_logs,
    )

    svg_a = _render_area_svg(area_nodes["A"], "A", "次元界1", **ctx)
    svg_b = _render_area_svg(area_nodes["B"], "B", "次元界2", **ctx)
    svg_c = _render_area_svg(area_nodes["C"], "C", "次元界3", **ctx)

    conn1 = _render_area_connector_vertical("AG", "BT", path_index)
    conn2 = _render_area_connector_vertical("BG", "CT", path_index)

    return (
        "<div class='hex-wrap-v'>"
        + svg_a + conn1 + svg_b + conn2 + svg_c
        + "</div>"
    )


def _render_area_svg(nodes, area_key, area_label,
                     graph, path_index, detail_by_node,
                     initial_types, final_types, conversion_logs, player_action_logs):
    if not nodes:
        return ""

    hex_r = 22
    col_step = hex_r * math.sqrt(3)
    row_step = hex_r * 1.5

    positions = {n: _node_position_local(n, area_key) for n in nodes}

    # エリアBのBG位置は、BGに接続する一般ノードから動的に決定
    # （パターンによってBGの実座標が異なるため。最大col & row中央値の位置に配置）
    if area_key == "B" and "BG" in positions:
        bg_neighbors = [
            n for n, conns in graph.items()
            if "BG" in conns and n in positions and n != "BG"
        ]
        if bg_neighbors:
            neighbor_coords = [positions[n] for n in bg_neighbors]
            bg_col = max(c for c, _ in neighbor_coords)
            rows = [r for _, r in neighbor_coords]
            bg_row = (min(rows) + max(rows)) / 2
            positions["BG"] = (float(bg_col), float(bg_row))

    min_col = min(c for c, _ in positions.values())
    max_col = max(c for c, _ in positions.values())
    min_row = min(r for _, r in positions.values())
    max_row = max(r for _, r in positions.values())

    margin = 20
    width = int((max_col - min_col + 1.5) * col_step + margin * 2)
    height = int((max_row - min_row + 1.5) * row_step + margin * 2 + 20)  # ラベル用

    # 全エリア共通で偶数行を右にシフト（ゲーム実機と一致）
    xy = {}
    for node, (c, r) in positions.items():
        x_offset = 0 if (int(round(r)) % 2 == 1) else (col_step / 2)
        x = margin + (c - min_col) * col_step + x_offset
        y = margin + (r - min_row) * row_step + 18  # ラベル分
        xy[node] = (x, y)

    svg = [f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg" class="hex-map">']

    # エリアラベル
    svg.append(
        f'<text x="{width / 2}" y="14" text-anchor="middle" font-size="13" fill="#333" font-weight="bold">{html.escape(area_label)}</text>'
    )

    # エッジを「非通過」と「通過」に分離。描画順: 非通過→ノード→通過にして、経路ラインをノードの上に出す
    node_set = set(xy.keys())
    non_path_edges = []
    path_edges = []
    for node, conns in graph.items():
        if node not in node_set:
            continue
        x1, y1 = xy[node]
        for conn in conns:
            if conn not in node_set:
                continue
            x2, y2 = xy[conn]
            highlighted = (
                node in path_index and conn in path_index
                and path_index[conn] == path_index[node] + 1
            )
            if highlighted:
                path_edges.append((x1, y1, x2, y2))
            else:
                non_path_edges.append((x1, y1, x2, y2))

    # 1. 非通過エッジ（下層）
    for x1, y1, x2, y2 in non_path_edges:
        svg.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#d4d4d4" stroke-width="1"/>')

    # 2. ノード六角形（+ 累計戦闘回数のミニ表示）
    for node, (x, y) in xy.items():
        color, label_text = _node_display_attrs(node, initial_types, final_types)
        on_path = node in path_index
        stroke = "#c0392b" if on_path else "#888"
        stroke_w = 2.5 if on_path else 1
        opacity = 1.0 if on_path else 0.55

        hex_points = _hexagon_points(x, y, hex_r)
        battles = None
        if on_path:
            d = detail_by_node.get(node)
            if d is not None:
                battles = d.get('cumulative_battles')

        tooltip_html_str = _tooltip_html(
            node, initial_types, final_types, detail_by_node,
            conversion_logs, player_action_logs, path_index
        )
        tooltip_attr = html.escape(tooltip_html_str, quote=True)

        svg.append(
            f'<g class="hex-node" data-tooltip-html="{tooltip_attr}">'
            f'<polygon points="{hex_points}" fill="{color}" stroke="{stroke}" stroke-width="{stroke_w}" opacity="{opacity}"/>'
            f'<text x="{x}" y="{y - 2}" text-anchor="middle" font-size="9" fill="#111" pointer-events="none">{html.escape(label_text)}</text>'
        )
        if battles is not None:
            svg.append(
                f'<text x="{x}" y="{y + 11}" text-anchor="middle" font-size="11" fill="#7b1e1e" '
                f'font-weight="bold" pointer-events="none">{battles}</text>'
            )
        svg.append('</g>')

    # 3. 通過エッジ（ノードの上層に重ねる）。ノード中心から中心に細い赤線
    for x1, y1, x2, y2 in path_edges:
        svg.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
            f'stroke="#c0392b" stroke-width="2" stroke-linecap="round" '
            f'opacity="0.85" class="path-line"/>'
        )

    svg.append("</svg>")
    return f'<div class="hex-area">{"".join(svg)}</div>'


def _render_area_connector(src_node: str, dst_node: str, path_index: Dict[str, int]) -> str:
    highlighted = (
        src_node in path_index and dst_node in path_index
        and path_index[dst_node] == path_index[src_node] + 1
    )
    color = "#c0392b" if highlighted else "#888"
    stroke_w = 3 if highlighted else 1.5
    # 矢印付き水平線
    return (
        '<div class="area-connector">'
        f'<svg width="46" height="66" viewBox="0 0 46 66">'
        f'<line x1="2" y1="33" x2="40" y2="33" stroke="{color}" stroke-width="{stroke_w}"/>'
        f'<polygon points="40,27 44,33 40,39" fill="{color}"/>'
        '</svg></div>'
    )


def _render_area_connector_vertical(src_node: str, dst_node: str, path_index: Dict[str, int]) -> str:
    """縦並び用の接続インジケータ（下向き矢印）"""
    highlighted = (
        src_node in path_index and dst_node in path_index
        and path_index[dst_node] == path_index[src_node] + 1
    )
    color = "#c0392b" if highlighted else "#888"
    stroke_w = 3 if highlighted else 1.5
    return (
        '<div class="area-connector-v">'
        f'<svg width="30" height="40" viewBox="0 0 30 40">'
        f'<line x1="15" y1="2" x2="15" y2="30" stroke="{color}" stroke-width="{stroke_w}"/>'
        f'<polygon points="9,28 15,38 21,28" fill="{color}"/>'
        '</svg></div>'
    )


def _hexagon_points(cx: float, cy: float, r: float) -> str:
    # pointy-top hex: 頂点が上下、辺が右/右下/左下/左/左上/右上を向く
    pts = []
    for i in range(6):
        angle_deg = 60 * i + 30
        angle = math.radians(angle_deg)
        px = cx + r * math.cos(angle)
        py = cy + r * math.sin(angle)
        pts.append(f"{px:.1f},{py:.1f}")
    return " ".join(pts)


def _node_display_attrs(node: str, initial_types: Dict, final_types: Dict) -> Tuple[str, str]:
    if node == "S":
        return SPECIAL_COLORS['start'], "START"
    if node == "CG":
        return SPECIAL_COLORS['goal'], "GOAL"
    if node in ("AG", "BG"):
        return SPECIAL_COLORS['boss'], "BOSS"
    if node in ("BT", "CT"):
        return SPECIAL_COLORS['checkpoint'], "CP"

    final_type = final_types.get(node) or initial_types.get(node) or 'battle'
    color = NODE_TYPE_COLORS.get(final_type, '#cccccc')
    return color, NODE_TYPE_SHORT.get(final_type, final_type)


def _tooltip_header_html(node, initial_types, final_types) -> str:
    """ツールチップ最上部のタイプ表示（変換があれば "元→現" で左小・右大）"""
    if node == "S":
        return '<div class="tip-header"><span class="tip-type-main">スタート</span></div>'
    if node == "CG":
        return '<div class="tip-header"><span class="tip-type-main">ゴール</span></div>'
    if node in ("AG", "BG"):
        return '<div class="tip-header"><span class="tip-type-main">ボス</span></div>'
    if node in ("BT", "CT"):
        return '<div class="tip-header"><span class="tip-type-main">チェックポイント</span></div>'

    initial = initial_types.get(node)
    final = final_types.get(node)
    final_type = final or initial or 'battle'
    initial_type = initial or final_type

    main_name = NODE_TYPE_JP.get(final_type, final_type)
    if initial_type != final_type:
        prev_name = NODE_TYPE_JP.get(initial_type, initial_type)
        return (
            f'<div class="tip-header">'
            f'<span class="tip-type-prev">{html.escape(prev_name)}→</span>'
            f'<span class="tip-type-main">{html.escape(main_name)}</span>'
            f'</div>'
        )
    return (
        f'<div class="tip-header">'
        f'<span class="tip-type-main">{html.escape(main_name)}</span>'
        f'</div>'
    )


def _tooltip_html(node, initial_types, final_types, detail_by_node,
                  conversion_logs, player_action_logs, path_index) -> str:
    """ツールチップ全体のHTML。Type→バトル累計→詳細→NodeID(右下小)の順"""
    parts = [_tooltip_header_html(node, initial_types, final_types)]

    on_path = node in path_index
    d = detail_by_node.get(node) if on_path else None

    # バトル累計（デカ表示）
    if d is not None and d.get('cumulative_battles') is not None:
        parts.append('<div class="tip-divider"></div>')
        parts.append('<div class="tip-battles-label">この時点でのバトル累計</div>')
        parts.append(
            f'<div class="tip-battles-val">{d.get("cumulative_battles")}'
            f'<span class="unit">回</span></div>'
        )

    # 詳細情報（conversion_logs は Type ヘッダーと重複するため除外）
    details = []
    if on_path:
        details.append(f'通過順: {path_index[node] + 1}')
        if d:
            details.append(f'獲得: {d.get("value_gained", 0)} / 累計: {d.get("cumulative_battles", 0)}')
            dr = d.get('dice_remaining')
            cr = d.get('cheat_remaining')
            if dr is not None and cr is not None:
                details.append(f'残ダイス:{dr} / 残チート:{cr}')
    if node in player_action_logs:
        for action in player_action_logs[node]:
            details.append(f'操作: {action}')

    if details:
        parts.append('<div class="tip-divider"></div>')
        parts.append('<div class="tip-details">')
        for line in details:
            parts.append(f'<div>{html.escape(line)}</div>')
        parts.append('</div>')

    # 右下に小さくNodeID
    parts.append(f'<div class="tip-footer">{html.escape(node)}</div>')

    return ''.join(parts)


def _tooltip_text(node, initial_types, final_types, detail_by_node, conversion_logs, player_action_logs, path_index) -> str:
    lines = [f"ノード: {node}"]
    initial = initial_types.get(node)
    final = final_types.get(node)
    if initial and final:
        if initial == final:
            lines.append(f"タイプ: {NODE_TYPE_JP.get(final, final)}")
        else:
            lines.append(f"タイプ: {NODE_TYPE_JP.get(initial, initial)} → {NODE_TYPE_JP.get(final, final)}")

    if node in path_index:
        lines.append(f"通過順: {path_index[node] + 1}")
        d = detail_by_node.get(node)
        if d:
            lines.append(f"獲得: {d.get('value_gained', 0)} / 累計: {d.get('cumulative_battles', 0)}")
            dr = d.get('dice_remaining')
            cr = d.get('cheat_remaining')
            if dr is not None and cr is not None:
                lines.append(f"残ダイス:{dr} / 残チート:{cr}")
    if node in conversion_logs:
        lines.append(f"変換: {conversion_logs[node]}")
    if node in player_action_logs:
        for action in player_action_logs[node]:
            lines.append(f"操作: {action}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 詳細分析ヒートマップ（CSVから生成）
# ---------------------------------------------------------------------------

def _render_analysis_heatmaps(output_dir: str) -> str:
    """出力先にあるCSV 4本を読んでヒートマップHTMLセクションを返す"""
    sections = []

    specs = [
        (ANALYSIS_CSV_REACH_ALL, "到達率（全試行ベース）",
         "各マス目に到達したとき、その時点までに何回バトルを踏んでいたかの分布。",
         _color_blue_linear),
        (ANALYSIS_CSV_REACH_CLEAR, "到達率（クリア試行ベース）",
         "クリアに成功した試行のみで見た、マス目×バトル数の分布。",
         _color_green_linear),
        (ANALYSIS_CSV_CLEARANCE, "クリア率（そのマス×バトル数時点からゴールまで）",
         "そのマス目・バトル数の状態からゴールまで到達してクリアに成功した確率（対数色）。",
         _color_pink_log),
        (ANALYSIS_CSV_CUTOFF_EFFECT, "足切り時間短縮率",
         "足切りを入れることで、平均クリア時間が何倍になるか。1.0未満で短縮、1.0超で逆効果。",
         _color_cutoff_effect),
    ]

    for idx, (fname, title, desc, color_fn) in enumerate(specs):
        path = os.path.join(output_dir, fname)
        if not os.path.isfile(path):
            continue
        rows = _read_csv_rows(path)
        if not rows or len(rows) < 2:
            continue
        header = rows[0]
        body = rows[1:]
        trimmed_header, trimmed_body = _strip_empty_rows_cols(header, body)
        open_attr = " open" if idx == 0 else ""
        if not trimmed_body:
            sections.append(
                f"<details class='heatmap-section'{open_attr}>"
                f"<summary>{html.escape(title)}</summary>"
                f"<div class='heatmap-body'><p class='placeholder'>データなし</p></div>"
                f"</details>"
            )
            continue
        table_html = _render_heatmap_table(trimmed_header, trimmed_body, color_fn)
        sections.append(
            f"<details class='heatmap-section'{open_attr}>"
            f"<summary>{html.escape(title)}</summary>"
            f"<div class='heatmap-body'>"
            f"<p class='desc'>{html.escape(desc)}</p>"
            f"{table_html}"
            f"</div>"
            f"</details>"
        )

    if not sections:
        return ""
    return "".join(sections)


def _read_csv_rows(path: str) -> List[List[str]]:
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        return [row for row in reader]


def _parse_cell(s: str) -> Tuple[Optional[float], Optional[str]]:
    """セル値をパース。'14.2%' → (0.142, None), '14.2%(9)' → (0.142, '9'), '-' → (None, None)"""
    s = (s or "").strip()
    if not s or s == "-":
        return None, None
    m = CELL_VALUE_RE.match(s)
    if m:
        return float(m.group(1)) / 100.0, m.group(2)
    return None, None


def _strip_empty_rows_cols(header: List[str], body: List[List[str]]):
    """全セルが '-' の行と列を除去"""
    n_cols = len(header)

    # 使用されている列（先頭のラベル列は常に保持）
    used_cols = {0}
    for row in body:
        for i in range(1, min(n_cols, len(row))):
            v, _ = _parse_cell(row[i])
            if v is not None:
                used_cols.add(i)

    col_indices = sorted(used_cols)
    new_header = [header[i] if i < len(header) else "" for i in col_indices]

    new_body = []
    for row in body:
        has_data = False
        new_row = []
        for i in col_indices:
            if i >= len(row):
                new_row.append("")
                continue
            new_row.append(row[i])
            if i != 0:
                v, _ = _parse_cell(row[i])
                if v is not None:
                    has_data = True
        if has_data:
            new_body.append(new_row)

    return new_header, new_body


_SHORTEN_RE = re.compile(r"^(-?\d+)(?:\.\d+)?(%?)")


def _shorten_cell_label(label: str) -> str:
    """セル表示を短縮: '14.2%(9)' → '14%', '100.0%' → '100%'"""
    # カッコ内（サンプル数）を削除
    if "(" in label:
        label = label.split("(", 1)[0]
    label = label.strip()
    m = _SHORTEN_RE.match(label)
    if m:
        return m.group(1) + m.group(2)
    return label


def _render_heatmap_table(header: List[str], body: List[List[str]], color_fn: Callable[[float], Optional[str]]) -> str:
    parts = ["<table class='heatmap'>"]
    head_cells = "".join(f"<th>{html.escape(h)}</th>" for h in header)
    parts.append(f"<thead><tr>{head_cells}</tr></thead><tbody>")
    for row in body:
        cells = [f"<th class='rowhead'>{html.escape(row[0])}</th>"]
        for raw in row[1:]:
            v, note = _parse_cell(raw)
            if v is None:
                cells.append("<td class='empty'></td>")
                continue
            color = color_fn(v)
            style = f" style=\"background:{color};\"" if color else ""
            label = raw.strip()
            tip = f"値: {label}"
            cells.append(f"<td{style} title=\"{html.escape(tip)}\">{html.escape(label)}</td>")
        parts.append("<tr>" + "".join(cells) + "</tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


# ---------------------------------------------------------------------------
# 色マッピング（値 v は 0.0-1.0 前提、ただし cutoff_effect は超えてもよい）
# ---------------------------------------------------------------------------

def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def _color_blue_linear(v: float) -> str:
    t = _clamp01(v)
    r = int(255 - 175 * t)
    g = int(255 - 110 * t)
    b = 255
    return f"rgb({r},{g},{b})"


def _color_green_linear(v: float) -> str:
    t = _clamp01(v)
    r = int(255 - 190 * t)
    g = int(255 - 40 * t)
    b = int(255 - 190 * t)
    return f"rgb({r},{g},{b})"


def _color_pink_log(v: float) -> str:
    t = _clamp01(v)
    # 0〜1 を対数的に0〜1に写像（0は0、0.01で約0.33、0.1で約0.67、1.0で1.0）
    scaled = math.log10(1 + 99 * t) / 2.0 if t > 0 else 0.0
    r = 255
    g = int(255 - 160 * scaled)
    b = int(255 - 100 * scaled)
    return f"rgb({r},{g},{b})"


def _color_cutoff_effect(v: float) -> Optional[str]:
    """cutoff_effect: 1.0 基準。1超=赤、1未満=青、1.0で白に近い"""
    if v is None:
        return None
    if v >= 1.0:
        t = _clamp01((v - 1.0) / 0.5)  # 1.0→0, 1.5→1.0
        r = 255
        g = int(255 - 180 * t)
        b = int(255 - 180 * t)
    else:
        t = _clamp01((1.0 - v) / 1.0)  # 1.0→0, 0.0→1.0
        r = int(255 - 160 * t)
        g = int(255 - 100 * t)
        b = 255
    return f"rgb({r},{g},{b})"


_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
  :root {{
    --bg: #f5f6f8;
    --surface: #ffffff;
    --border: #e2e5ea;
    --text: #222;
    --muted: #6b7280;
    --accent: #1a73e8;
    --accent-soft: #e8f0fe;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Segoe UI", "Yu Gothic UI", "Meiryo", sans-serif;
    margin: 0;
    background: var(--bg);
    color: var(--text);
    line-height: 1.6;
  }}
  .page {{ max-width: 1400px; margin: 0 auto; }}
  header.page-header {{
    padding: 18px 26px 14px;
    background: var(--surface);
    border-bottom: 1px solid var(--border);
  }}
  header.page-header h1 {{
    margin: 0;
    font-size: 20px;
    font-weight: 600;
    color: #1f2937;
    letter-spacing: 0.02em;
  }}
  header.page-header .meta {{
    color: var(--muted);
    font-size: 12px;
    margin-top: 4px;
  }}
  nav.tabs {{
    display: flex;
    gap: 6px;
    padding: 8px 22px 0;
    background: #e8edf3;
    border-bottom: 2px solid var(--accent);
    position: sticky;
    top: 0;
    z-index: 10;
  }}
  .tab-button {{
    background: #ffffff;
    border: 1px solid var(--border);
    border-bottom: none;
    border-radius: 8px 8px 0 0;
    padding: 10px 22px;
    cursor: pointer;
    font-size: 14px;
    color: #4b5563;
    font-family: inherit;
    font-weight: 500;
    transition: color .15s, background .15s, transform .1s, box-shadow .15s;
    position: relative;
    bottom: -1px;
  }}
  .tab-button:hover {{
    color: var(--accent);
    background: #f5f8fd;
    box-shadow: 0 -2px 4px rgba(26, 115, 232, 0.08);
  }}
  .tab-button.active {{
    background: var(--accent);
    color: #ffffff;
    border-color: var(--accent);
    font-weight: 600;
    box-shadow: 0 -2px 6px rgba(26, 115, 232, 0.25);
    z-index: 2;
  }}
  .tab-button.active:hover {{
    background: #1557b0;
    color: #ffffff;
  }}
  .tab-content {{ display: none; padding: 20px 26px 32px; }}
  .tab-content.active {{ display: block; }}
  .card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 16px 20px;
    margin-bottom: 16px;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  }}
  .grid-2 {{
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: 16px;
    margin-bottom: 16px;
  }}
  .grid-2 > .card {{ margin-bottom: 0; }}
  @media (max-width: 900px) {{
    .grid-2 {{ grid-template-columns: 1fr; }}
  }}
  .card h2 {{
    margin: 0 0 10px;
    font-size: 15px;
    font-weight: 600;
    color: #333;
  }}
  .card p.hint {{ margin: -4px 0 10px; font-size: 12px; color: var(--muted); }}
  table {{ border-collapse: collapse; margin: 4px 0 6px; }}
  table.kv {{ width: 100%; max-width: 560px; }}
  table.kv th {{ text-align: left; background: #f4f6fa; padding: 7px 14px; width: 220px; font-weight: normal; color: #444; font-size: 13px; }}
  table.kv td {{ padding: 7px 14px; border-bottom: 1px solid var(--border); font-weight: 600; font-size: 13px; }}
  table.kv td .kv-note {{ display: inline-block; margin-left: 10px; font-size: 11px; font-weight: 400; color: var(--muted); letter-spacing: 0; }}
  table.data th, table.data td {{ border: 1px solid var(--border); padding: 6px 10px; font-size: 13px; }}
  table.data th {{ background: #f4f6fa; }}
  .histogram {{ width: 100%; height: auto; max-width: 100%; background: #fafbfc; border: 1px solid var(--border); border-radius: 4px; }}
  .hist-bar {{ cursor: pointer; transition: filter .1s, opacity .1s; }}
  .hist-bar:hover {{ filter: brightness(1.15) drop-shadow(0 0 4px rgba(0,0,0,0.25)); opacity: 1; }}
  .placeholder {{ color: #9ca3af; font-style: italic; }}
  .legend {{ font-size: 12px; color: #555; margin: 6px 0 0; }}
  .legend span {{ display: inline-block; width: 12px; height: 12px; vertical-align: middle; margin-right: 4px; border-radius: 2px; }}
  p.desc {{ font-size: 12px; color: var(--muted); margin: 2px 0 8px; }}
  table.heatmap {{ border-collapse: collapse; font-size: 11px; table-layout: fixed; }}
  table.heatmap th, table.heatmap td {{ border: 1px solid #dde1e6; padding: 2px 4px; min-width: 30px; width: 30px; text-align: right; font-variant-numeric: tabular-nums; overflow: hidden; white-space: nowrap; }}
  table.heatmap thead th {{ background: #eef1f5; text-align: center; font-weight: normal; }}
  table.heatmap th.rowhead {{ background: #f4f6fa; text-align: right; font-weight: normal; min-width: 48px; width: 48px; }}
  table.heatmap td.empty {{ background: #fff; color: #ccc; }}
  .hex-wrap-v {{
    background: #fafbfc;
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 14px;
    margin-bottom: 14px;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 2px;
    overflow-x: auto;
  }}
  .hex-area {{ display: block; }}
  .area-connector-v {{ display: flex; align-items: center; justify-content: center; }}
  .hex-map {{ display: block; }}
  .hex-node {{ cursor: pointer; transition: filter .12s; }}
  .hex-node:hover polygon {{
    stroke: #1a73e8;
    stroke-width: 3.5;
    filter: drop-shadow(0 0 5px rgba(26, 115, 232, 0.55));
  }}
  .hex-node polygon {{ transition: stroke .12s, stroke-width .12s; }}
  #hex-tip {{
    position: fixed;
    pointer-events: none;
    background: rgba(17, 24, 39, 0.97);
    color: #f9fafb;
    padding: 12px 16px;
    border-radius: 10px;
    font-size: 13px;
    line-height: 1.55;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
    max-width: 340px;
    z-index: 1000;
    display: none;
    font-family: inherit;
    border: 1px solid rgba(255,255,255,0.12);
  }}
  #hex-tip .tip-header {{
    display: flex;
    align-items: baseline;
    gap: 5px;
    margin-bottom: 2px;
  }}
  #hex-tip .tip-type-prev {{
    font-size: 11px;
    color: #9ca3af;
    letter-spacing: 0.02em;
  }}
  #hex-tip .tip-type-main {{
    font-size: 18px;
    font-weight: 700;
    color: #fff;
    letter-spacing: 0.02em;
  }}
  #hex-tip .tip-battles-label {{
    font-size: 10.5px;
    color: #fca5a5;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    margin-bottom: 2px;
  }}
  #hex-tip .tip-battles-val {{
    font-size: 34px;
    font-weight: 700;
    color: #fff;
    line-height: 1.05;
    letter-spacing: -0.02em;
  }}
  #hex-tip .tip-battles-val .unit {{
    font-size: 14px;
    font-weight: 500;
    color: #e5e7eb;
    margin-left: 4px;
  }}
  #hex-tip .tip-divider {{
    border-top: 1px solid rgba(255,255,255,0.18);
    margin: 8px -16px;
  }}
  #hex-tip .tip-details {{
    color: #d1d5db;
    font-size: 12px;
    line-height: 1.55;
  }}
  #hex-tip .tip-details > div {{ margin-bottom: 1px; }}
  #hex-tip .tip-footer {{
    margin-top: 8px;
    font-size: 10px;
    color: rgba(255,255,255,0.35);
    text-align: right;
    letter-spacing: 0.04em;
    font-family: ui-monospace, Consolas, monospace;
  }}
  .node-legend {{ font-size: 11px; color: #333; margin: 4px 0 10px; }}
  .lg-item {{ display: inline-block; margin-right: 12px; }}
  .lg-swatch {{ display: inline-block; width: 12px; height: 12px; vertical-align: middle; margin-right: 3px; border: 1px solid #999; border-radius: 2px; }}
  details.heatmap-section {{
    border: 1px solid var(--border);
    border-radius: 6px;
    margin-bottom: 10px;
    background: #fff;
    overflow: hidden;
  }}
  details.heatmap-section summary {{
    padding: 10px 14px;
    background: #f4f6fa;
    cursor: pointer;
    font-size: 13px;
    color: #333;
    font-weight: 600;
    list-style: none;
    position: relative;
    user-select: none;
  }}
  details.heatmap-section summary::-webkit-details-marker {{ display: none; }}
  details.heatmap-section summary::before {{
    content: "▶";
    display: inline-block;
    margin-right: 8px;
    font-size: 10px;
    color: var(--muted);
    transition: transform .15s;
  }}
  details.heatmap-section[open] summary::before {{ transform: rotate(90deg); }}
  details.heatmap-section[open] summary {{ border-bottom: 1px solid var(--border); }}
  .heatmap-body {{ padding: 12px 14px; overflow-x: auto; }}
  footer {{ margin-top: 8px; padding: 12px 26px; color: var(--muted); font-size: 12px; border-top: 1px solid var(--border); background: var(--surface); }}
  @media (max-width: 720px) {{
    nav.tabs {{ padding: 0 6px; overflow-x: auto; }}
    .tab-button {{ padding: 10px 12px; font-size: 13px; white-space: nowrap; }}
    .tab-content {{ padding: 14px 12px 24px; }}
    header.page-header {{ padding: 14px 16px 10px; }}
  }}
</style>
</head>
<body>
<!-- 全SVGで共有する経路矢印マーカー（グローバル<defs>） -->
<svg width="0" height="0" style="position:absolute" aria-hidden="true">
  <defs>
    <marker id="path-arrow" viewBox="0 0 10 10" refX="8" refY="5"
            markerWidth="5" markerHeight="5" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#c0392b"/>
    </marker>
  </defs>
</svg>
<div id="hex-tip"></div>
<div class="page">
  <header class="page-header">
    <h1>{title}</h1>
    <div class="meta">生成: {generated_at}</div>
  </header>

  <nav class="tabs" role="tablist">
    <button class="tab-button active" data-tab="tab-overview" role="tab">結果サマリ</button>
    <button class="tab-button" data-tab="tab-path" role="tab">経路図</button>
    <button class="tab-button" data-tab="tab-analysis" role="tab">詳細分析</button>
  </nav>

  <section id="tab-overview" class="tab-content active" role="tabpanel">
    <div class="grid-2">
      <div class="card">
        <h2>サマリ</h2>
        {summary_rows}
      </div>
      <div class="card">
        <h2>足切り統計</h2>
        {cutoff_table}
      </div>
    </div>
    <div class="card">
      <h2>バトル数の分布</h2>
      {histogram_svg}
      <p class="legend">
        <span style="background:#5a9bd4"></span>クリア閾値未満
        <span style="background:#e67b3a; margin-left:14px"></span>クリア閾値以上
      </p>
    </div>
  </section>

  <section id="tab-path" class="tab-content" role="tabpanel">
    <div class="card">
      <h2>経路図</h2>
      <p class="hint">初回試行と最高報酬試行の2パターンを表示。赤いハイライトが通過経路。</p>
      {path_diagram}
    </div>
  </section>

  <section id="tab-analysis" class="tab-content" role="tabpanel">
    <div class="card">
      <h2>詳細分析ヒートマップ</h2>
      <p class="hint">各項目をクリックで展開。マス数×バトル数のクロス分析。</p>
      {analysis_section}
    </div>
  </section>

  <footer>生成日時: {generated_at}</footer>
</div>

<script>
  // タブ切り替え
  document.addEventListener('click', function(e) {{
    var btn = e.target.closest('.tab-button');
    if (!btn) return;
    var id = btn.getAttribute('data-tab');
    document.querySelectorAll('.tab-button').forEach(function(b) {{ b.classList.remove('active'); }});
    document.querySelectorAll('.tab-content').forEach(function(c) {{ c.classList.remove('active'); }});
    btn.classList.add('active');
    var target = document.getElementById(id);
    if (target) target.classList.add('active');
  }});

  // ノードのカスタムツールチップ
  (function() {{
    var tip = document.getElementById('hex-tip');
    if (!tip) return;

    function findHolder(el) {{
      if (!el || !el.closest) return null;
      return el.closest('[data-tooltip-html]');
    }}

    document.addEventListener('mouseover', function(e) {{
      var holder = findHolder(e.target);
      if (!holder) return;
      var html = holder.getAttribute('data-tooltip-html');
      if (!html) return;
      tip.innerHTML = html;
      tip.style.display = 'block';
    }});

    document.addEventListener('mousemove', function(e) {{
      if (tip.style.display !== 'block') return;
      var x = e.clientX + 16;
      var y = e.clientY + 16;
      var rect = tip.getBoundingClientRect();
      if (x + rect.width > window.innerWidth - 10) x = e.clientX - rect.width - 16;
      if (y + rect.height > window.innerHeight - 10) y = e.clientY - rect.height - 16;
      if (y < 10) y = 10;
      tip.style.left = x + 'px';
      tip.style.top = y + 'px';
    }});

    document.addEventListener('mouseout', function(e) {{
      var holder = findHolder(e.target);
      if (!holder) return;
      var related = findHolder(e.relatedTarget);
      if (related === holder) return;
      tip.style.display = 'none';
    }});
  }})();
</script>
</body>
</html>
"""
