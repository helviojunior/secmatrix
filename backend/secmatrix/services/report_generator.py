import base64
import io
import logging
import os
import re
from collections import Counter
from datetime import datetime

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

import markdown as md

from django.conf import settings
from django.db import models
from django.core.files.base import ContentFile
from django.template.loader import render_to_string

import weasyprint

from secmatrix.services.pdf_safety import make_safe_url_fetcher

from secmatrix.models import (
    Activity, ActivityEvidence, CompanyMember, Framework, OwaspItem, Pentest,
    PentestMember, Report, Retest, RetestActivity, RetestEvidence, User,
)
from secmatrix.views.pentest import FRAMEWORK_PRIORITY
from secmatrix.services.report_i18n import DEFAULT_LANGUAGE, get_labels

logger = logging.getLogger(__name__)

# Default-language (pt-br) label maps, kept for backwards compatibility.
# Language-aware code should use `get_labels(lang)` instead.
_PT_LABELS = get_labels(DEFAULT_LANGUAGE)

MONTHS_PT = _PT_LABELS['months']

RISK_ORDER = ['critical', 'high', 'medium', 'low', 'info']

RISK_DISPLAY = {
    'critical': 'CRITICAL',
    'high': 'HIGH',
    'medium': 'MEDIUM',
    'low': 'LOW',
    'info': 'INFORMATIONAL',
}

RISK_COLORS = {
    'critical': '#dc3545',
    'high': '#fd7e14',
    'medium': '#ffc107',
    'low': '#28a745',
    'info': '#17a2b8',
}

STATUS_DISPLAY = _PT_LABELS['status_display']

STATUS_COLORS = {
    'running': '#9ca3af',     # gray-400
    'success': '#34d399',     # emerald-400
    'failure': '#ef4444',     # red-500
    'caveat': '#fb923c',      # orange-400
}

RETEST_STATUS_DISPLAY = _PT_LABELS['retest_status_display']

RETEST_STATUS_COLORS = {
    'pending': '#9ca3af',
    'mitigated': '#28a745',
    'not_reproducible': '#ffc107',
    'not_fixed': '#dc3545',
}

PENTEST_TYPE_DISPLAY = {
    'web': 'Web Application',
    'mobile': 'Mobile Application',
    'infra': 'Infrastructure',
    'cloud': 'Cloud',
    'purple': 'Ataque e Defesa',
    'wargame': 'Ataque e Defesa',  # legacy slug (pre-0090 rename)
    'ics_ot': 'ICS/OT',
    'api': 'API',
}

def _get_pentest_type_display(pentest):
    """Get display name for pentest type (supports both FK and legacy slug)."""
    if pentest.pentest_type:
        return pentest.pentest_type.name
    return ''


REPORTS_TEMPLATE_DIR = os.path.join(
    os.path.dirname(__file__), '..', 'templates', 'reports',
)


def _load_image_b64(filename):
    """Load an image file as base64 for embedding in the report."""
    try:
        path = os.path.join(REPORTS_TEMPLATE_DIR, filename)
        with open(path, 'rb') as f:
            return base64.b64encode(f.read()).decode('utf-8')
    except Exception as e:
        logger.warning(f'Could not load image {filename}: {e}')
        return ''


def _ensure_blank_before_lists(text):
    """Insert a blank line before the FIRST list item of a block when missing,
    so the markdown parser detects them as lists. Preserves indented sub-items."""
    import re
    list_re = re.compile(r'^(\s*)(\d+\.\s+|- )')
    lines = text.split('\n')
    result = []
    in_list = False
    for i, line in enumerate(lines):
        is_list_item = bool(list_re.match(line))
        if is_list_item:
            if not in_list:
                # Starting a new list block — ensure blank line before it
                prev = result[-1] if result else ''
                if prev.strip():
                    result.append('')
                in_list = True
        else:
            if line.strip() == '':
                pass  # blank lines are fine inside or outside lists
            else:
                in_list = False
        result.append(line)
    return '\n'.join(result)


def _quoted_lines_to_blockquote(text):
    """Turn a line that is nothing but a quoted sentence into a block quote.

    Writers type a citation as its own line between quotes — an assessment
    objective, a client question — and expect it to stand out. Markdown has no
    syntax for that, so the line is rewritten as `> "..."`.

    The quotes are the marker, not content: once the line is styled as a
    citation they are redundant, so they are dropped from the output.

    A line with several quoted fragments is left alone: the inner text must
    contain no quote of its own.
    """
    import re
    quote_re = re.compile(r'^\s*(?:"([^"]+)"|“([^”]+)”)\s*$')
    lines = text.split('\n')
    result = []
    for line in lines:
        match = quote_re.match(line)
        prev = result[-1] if result else ''
        # A block quote has to start its own block, and the paragraph after it
        # must not be swallowed as a lazy continuation.
        if bool(match) != prev.startswith('> ') and prev.strip() and (match or line.strip()):
            result.append('')
        if match:
            inner = (match.group(1) or match.group(2)).strip()
            result.append(f'> {inner}')
        else:
            result.append(line)
    return '\n'.join(result)


def _md_to_html(text):
    """Convert markdown text to HTML. Returns empty string if blank."""
    if not text or not text.strip():
        return ''
    text = _quoted_lines_to_blockquote(text)
    text = _ensure_blank_before_lists(text)
    return md.markdown(
        text,
        extensions=['tables', 'fenced_code', 'nl2br', 'sane_lists'],
    )


def _number_and_color_headings(html, prefix):
    """Turn headings in rendered body HTML into numbered subitems of `prefix`.

    A level-2 heading (``##``) becomes ``prefix.1``, ``prefix.2``, ... ; a
    level-3 heading (``###``) nests as ``prefix.1.1`` and so on. Each heading
    is tagged ``report-subitem`` so the template paints it in the theme accent
    color (like the section heading it sits under). Returns
    ``(html, top_level_count)`` where the count is the number of level-2
    headings, so a caller can continue the numbering after the body.
    """
    counters = []
    top_level = 0

    def repl(match):
        nonlocal top_level
        level = int(match.group(1))          # 1..6 (h-tag number)
        attrs = match.group(2) or ''
        inner = match.group(3)
        depth = max(level - 1, 1)            # h2 -> depth 1, h3 -> depth 2
        while len(counters) < depth:
            counters.append(0)
        del counters[depth:]                 # drop deeper counters
        counters[depth - 1] += 1
        if depth == 1:
            top_level += 1
        number = prefix + '.' + '.'.join(str(c) for c in counters[:depth])
        if 'class="' in attrs:
            attrs = re.sub(r'class="([^"]*)"', r'class="\1 report-subitem"', attrs)
        else:
            attrs = attrs + ' class="report-subitem"'
        return f'<h{level}{attrs}>{number}. {inner}</h{level}>'

    html = re.sub(r'<h([1-6])([^>]*)>(.*?)</h\1>', repl, html, flags=re.DOTALL)
    return html, top_level


def _md_to_html_numbered(text, prefix):
    """Like _md_to_html but numbers/colors headings as subitems of `prefix`.
    Returns (html, top_level_count)."""
    html = _md_to_html(text)
    if not html:
        return '', 0
    return _number_and_color_headings(html, prefix)


def _generate_severity_chart(risk_counts, lang=DEFAULT_LANGUAGE, risk_palette=None):
    """Generate a bar chart of severity distribution, return base64-encoded PNG.

    `risk_palette` overrides the per-severity colors (from the report theme);
    left None it uses the built-in defaults.
    """
    i18n = get_labels(lang)
    colors_map = risk_palette or RISK_COLORS
    labels = []
    values = []
    colors = []

    for risk in RISK_ORDER:
        count = risk_counts.get(risk, 0)
        labels.append(RISK_DISPLAY.get(risk, risk).capitalize())
        values.append(count)
        colors.append(colors_map.get(risk, '#999'))

    fig, ax = plt.subplots(figsize=(10, 3.5))
    bars = ax.bar(labels, values, color=colors, edgecolor='#333', linewidth=0.5)

    for bar, val in zip(bars, values):
        if val > 0:
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 0.15,
                str(val),
                ha='center', va='bottom', fontweight='bold', fontsize=10,
            )

    ax.set_title(i18n['chart_severity_title'], fontsize=14, fontweight='bold')
    ax.set_ylabel('')
    ax.set_ylim(0, max(values + [1]) + 1.5)
    ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=150, bbox_inches='tight', transparent=True)
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode('utf-8')


# Pastel fills (and matching darker borders) cycled across schedule phase bars.
_GANTT_PHASE_COLORS = [
    ('#f5b7b1', '#c0392b'),  # red
    ('#abebc6', '#1e8449'),  # green
    ('#aed6f1', '#2471a3'),  # blue
    ('#d2b4de', '#6c3483'),  # purple
    ('#fad7a0', '#b9770e'),  # orange
    ('#f9e79f', '#9a7d0a'),  # yellow
    ('#d5d8dc', '#566573'),  # gray
    ('#a3e4d7', '#117a65'),  # teal
]

# Strong colors cycled across milestone (dashed) lines and their badges.
_GANTT_MILESTONE_COLORS = ['#8b0000', '#1a1a1a', '#8b4513', '#283747', '#7b241c']


def _generate_schedule_gantt(schedule_items, lang=DEFAULT_LANGUAGE):
    """Render a pentest schedule (Cronograma) as a Gantt chart, returning a
    base64 PNG, or '' when there is nothing to draw.

    Each item with a distinct end date is a phase (a rounded horizontal bar);
    an item with no end date, or end == start, is a milestone (a dashed vertical
    line with a diamond marker, a label, and a day badge on the axis).
    """
    import datetime as _dt
    import matplotlib.dates as mdates
    from matplotlib.patches import FancyBboxPatch

    if not schedule_items:
        return ''

    def _is_ms(it):
        end = getattr(it, 'end_date', None)
        start = getattr(it, 'start_date', None)
        return end is None or end == start

    phases, milestones = [], []
    for it in schedule_items:
        (milestones if _is_ms(it) else phases).append(it)

    # Overall date span (pad a couple of days so bars/lines are not on the edge).
    all_dates = []
    for it in schedule_items:
        if it.start_date:
            all_dates.append(it.start_date)
        if getattr(it, 'end_date', None):
            all_dates.append(it.end_date)
    if not all_dates:
        return ''
    dmin, dmax = min(all_dates), max(all_dates)
    span_days = max((dmax - dmin).days, 1)
    pad = max(2, round(span_days * 0.04))
    x0 = mdates.date2num(dmin - _dt.timedelta(days=pad))
    x1 = mdates.date2num(dmax + _dt.timedelta(days=pad))

    n_rows = max(len(phases), 1)
    fig_h = 1.7 + 0.52 * n_rows
    fig, ax = plt.subplots(figsize=(13, fig_h))

    bar_h = 0.62
    top_y = n_rows  # top-most phase row sits here; axis/labels go above it
    # Faint alternating weekly background bands.
    wk = dmin - _dt.timedelta(days=dmin.weekday())
    band = 0
    while wk <= dmax + _dt.timedelta(days=pad):
        wstart = mdates.date2num(wk)
        wend = mdates.date2num(wk + _dt.timedelta(days=7))
        if band % 2 == 0:
            ax.axvspan(max(wstart, x0), min(wend, x1), ymin=0, ymax=1,
                       color='#f4f4f5', zorder=0)
        wk += _dt.timedelta(days=7)
        band += 1

    # Faint daily gridlines so the day-level granularity is easy to read.
    gday = dmin - _dt.timedelta(days=pad)
    gend = dmax + _dt.timedelta(days=pad)
    while gday <= gend:
        gt = mdates.date2num(gday)
        if x0 <= gt <= x1:
            # Monday (week start) a touch stronger than mid-week days.
            is_week_start = gday.weekday() == 0
            ax.axvline(gt, color='#dcdce0' if is_week_start else '#ededf0',
                       linewidth=0.6 if is_week_start else 0.4, zorder=1)
        gday += _dt.timedelta(days=1)

    # Phase bars (first item on top).
    for i, it in enumerate(phases):
        y = top_y - 1 - i + (1 - bar_h) / 2
        xs = mdates.date2num(it.start_date)
        xe = mdates.date2num(it.end_date or it.start_date)
        if xe <= xs:
            xe = xs + 0.8
        fill, edge = _GANTT_PHASE_COLORS[i % len(_GANTT_PHASE_COLORS)]
        patch = FancyBboxPatch(
            (xs, y), xe - xs, bar_h,
            boxstyle='round,pad=0,rounding_size=0.12',
            linewidth=1.2, edgecolor=edge, facecolor=fill,
            mutation_aspect=0.6, zorder=3,
        )
        ax.add_patch(patch)
        ax.text(xs + (x1 - x0) * 0.004, y + bar_h / 2, it.name,
                ha='left', va='center', fontsize=9, color='#1a1a1a', zorder=4)

    # Milestones: full-height dashed verticals with diamond, label and badge.
    for j, it in enumerate(milestones):
        color = _GANTT_MILESTONE_COLORS[j % len(_GANTT_MILESTONE_COLORS)]
        xm = mdates.date2num(it.start_date)
        ax.plot([xm, xm], [0, top_y + 0.55], linestyle=(0, (5, 4)),
                color=color, linewidth=1.3, zorder=5)
        # Diamond + label near the top of the plotting area. A milestone close
        # to the right edge gets its label on the left so it is not clipped.
        ax.plot([xm], [top_y + 0.1], marker='D', markersize=7,
                color=color, zorder=6)
        near_right = (xm - x0) > (x1 - x0) * 0.78
        lab_ha = 'right' if near_right else 'left'
        lab_dx = -(x1 - x0) * 0.006 if near_right else (x1 - x0) * 0.006
        ax.text(xm + lab_dx, top_y + 0.1, it.name,
                ha=lab_ha, va='center', fontsize=9, fontweight='bold',
                color=color, zorder=6)
        # Circular day badge sitting on the axis line.
        ax.plot([xm], [top_y + 0.62], marker='o', markersize=16,
                color=color, zorder=7)
        ax.text(xm, top_y + 0.62, str(it.start_date.day),
                ha='center', va='center', fontsize=8, fontweight='bold',
                color='#ffffff', zorder=8)

    # X axis: weekly day-number ticks + month labels above.
    week_ticks, week_labels = [], []
    wk = dmin - _dt.timedelta(days=dmin.weekday())
    while wk <= dmax + _dt.timedelta(days=pad):
        t = mdates.date2num(wk)
        if x0 <= t <= x1:
            week_ticks.append(t)
            week_labels.append(str(wk.day))
        wk += _dt.timedelta(days=7)
    ax.set_xticks(week_ticks)
    ax.set_xticklabels(week_labels, fontsize=8, color='#555')
    ax.tick_params(axis='x', length=0, pad=4)

    # Month labels centered over their visible span, above the week numbers.
    # Localized to the report language instead of matplotlib's English %B.
    month_names = get_labels(lang)['months']
    month_top = top_y + 0.92
    mcur = _dt.date(dmin.year, dmin.month, 1)
    end_pad = dmax + _dt.timedelta(days=pad)
    while mcur <= end_pad:
        if mcur.month == 12:
            nxt = _dt.date(mcur.year + 1, 1, 1)
        else:
            nxt = _dt.date(mcur.year, mcur.month + 1, 1)
        seg0 = max(mdates.date2num(mcur), x0)
        seg1 = min(mdates.date2num(nxt), x1)
        if seg1 > seg0:
            ax.text((seg0 + seg1) / 2, month_top, month_names[mcur.month].capitalize(),
                    ha='center', va='center', fontsize=10.5, fontweight='bold',
                    color='#1a1a1a')
        mcur = nxt

    ax.set_xlim(x0, x1)
    ax.set_ylim(0, top_y + 1.15)
    ax.set_yticks([])
    for sp in ('top', 'right', 'left'):
        ax.spines[sp].set_visible(False)
    ax.spines['bottom'].set_color('#d0d0d0')

    plt.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=150, bbox_inches='tight', transparent=True)
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode('utf-8')


DETECTION_STATUS_ORDER = [
    'blocked', 'partial_block', 'not_detected', 'detected',
    'partial_detect', 'not_applicable', 'not_integrated',
]

DETECTION_STATUS_COLORS = {
    'blocked': '#10b981',
    'partial_block': '#eab308',
    'not_detected': '#ef4444',
    'detected': '#3b82f6',
    'partial_detect': '#f97316',
    'not_applicable': '#6b7280',
    'not_integrated': '#374151',
}

DETECTION_STATUS_LABELS = _PT_LABELS['detection_status_labels']


def _generate_detection_donuts(by_status_tool, by_status_siem, tool_rate, siem_rate,
                               lang=DEFAULT_LANGUAGE):
    """Generate a single image with two donut charts side by side + legends, matching dashboard."""
    import matplotlib.patches as mpatches
    from matplotlib.patches import FancyBboxPatch as FBP

    i18n = get_labels(lang)
    status_labels = i18n['detection_status_labels']

    fig = plt.figure(figsize=(8, 6.5))

    # 2 columns x 2 rows (donut + legend)
    gs = fig.add_gridspec(2, 2, height_ratios=[3, 2.2],
                          hspace=0.05, wspace=0.25,
                          top=0.95, bottom=0.03, left=0.05, right=0.95)

    def _draw_donut(ax, by_status, title, rate):
        pie_sizes = []
        pie_colors = []
        for st in DETECTION_STATUS_ORDER:
            count = by_status.get(st, 0)
            if count > 0:
                pie_sizes.append(count)
                pie_colors.append(DETECTION_STATUS_COLORS.get(st, '#999'))

        if not pie_sizes:
            pie_sizes = [1]
            pie_colors = ['#e5e7eb']

        ax.pie(
            pie_sizes, colors=pie_colors, startangle=90,
            wedgeprops=dict(width=0.32, edgecolor='#fff', linewidth=1.5),
        )
        ax.set_aspect('equal')
        ax.text(0, 0.06, f'{rate:.2f}%', ha='center', va='center',
                fontsize=16, fontweight='bold', color='#333')
        ax.text(0, -0.18, i18n['chart_detection_rate'], ha='center', va='center',
                fontsize=7, color='#888')
        ax.set_title(title, fontsize=9, fontweight='bold', pad=6)

    def _draw_legend(ax, by_status):
        ax.set_xlim(0, 10)
        ax.set_ylim(0, len(DETECTION_STATUS_ORDER) + 0.2)
        ax.axis('off')

        for i, st in enumerate(DETECTION_STATUS_ORDER):
            y = len(DETECTION_STATUS_ORDER) - i - 0.5
            color = DETECTION_STATUS_COLORS.get(st, '#999')
            label = status_labels.get(st, st)
            count = by_status.get(st, 0)

            ax.add_patch(mpatches.FancyBboxPatch(
                (0.3, y - 0.12), 0.3, 0.3, boxstyle='round,pad=0.04',
                facecolor=color, edgecolor='none',
            ))
            ax.text(0.9, y, label, ha='left', va='center', fontsize=8, color='#333')
            ax.text(9.7, y, str(count), ha='right', va='center',
                    fontsize=8, fontweight='bold', color='#333')

    # Left: security tools
    _draw_donut(fig.add_subplot(gs[0, 0]), by_status_tool, i18n['chart_tools_title'], tool_rate)
    _draw_legend(fig.add_subplot(gs[1, 0]), by_status_tool)

    # Right: SIEM
    _draw_donut(fig.add_subplot(gs[0, 1]), by_status_siem, i18n['chart_siem_title'], siem_rate)
    _draw_legend(fig.add_subplot(gs[1, 1]), by_status_siem)

    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=150, bbox_inches='tight', transparent=True)
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode('utf-8')


DETECTION_METHOD_LABELS = _PT_LABELS['detection_method_labels']

CONFIDENCE_LABELS = _PT_LABELS['confidence_labels']

CONFIDENCE_COLORS = {
    'critical': '#7e22ce',
    'high': '#ef4444',
    'medium': '#f97316',
    'low': '#eab308',
    'sem_apontamento': '#6b7280',
}

RESPONSE_STATUS_LABELS = _PT_LABELS['response_status_labels']

RESPONSE_STATUS_ORDER = ['no_incident', 'responding', 'contained', 'eradicated', 'recovered', 'closed']


def _generate_confidence_chart(by_confidence, lang=DEFAULT_LANGUAGE):
    """Generate a horizontal bar chart for confidence levels, return base64 PNG."""
    i18n = get_labels(lang)
    confidence_labels = i18n['confidence_labels']
    order = ['critical', 'high', 'medium', 'low', 'sem_apontamento']
    labels = []
    values = []
    colors = []

    for conf in order:
        count = by_confidence.get(conf, 0)
        labels.append(confidence_labels.get(conf, conf))
        values.append(count)
        colors.append(CONFIDENCE_COLORS.get(conf, '#999'))

    if not any(values):
        return ''

    fig, ax = plt.subplots(figsize=(8, 2.5))
    bars = ax.barh(labels[::-1], values[::-1], color=colors[::-1],
                   edgecolor='#333', linewidth=0.5, height=0.6)

    for bar, val in zip(bars, values[::-1]):
        if val > 0:
            ax.text(bar.get_width() + 0.2, bar.get_y() + bar.get_height() / 2,
                    str(val), ha='left', va='center', fontweight='bold', fontsize=9)

    ax.set_title(i18n['chart_confidence_title'], fontsize=11, fontweight='bold')
    ax.set_xlim(0, max(values + [1]) + 1.5)
    ax.xaxis.set_major_locator(plt.MaxNLocator(integer=True))
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode('utf-8')


def _generate_method_chart(by_method, lang=DEFAULT_LANGUAGE):
    """Generate a horizontal bar chart for detection methods, return base64 PNG."""
    i18n = get_labels(lang)
    # Sort by count descending, exclude sem_apontamento
    items = sorted(
        [(k, v) for k, v in by_method.items() if k != 'sem_apontamento' and v > 0],
        key=lambda x: x[1], reverse=True,
    )
    if not items:
        return ''

    labels = [i18n['detection_method_labels'].get(k, k) for k, _ in items]
    values = [v for _, v in items]

    fig, ax = plt.subplots(figsize=(8, max(2, len(items) * 0.5 + 1)))
    bars = ax.barh(labels[::-1], values[::-1], color='#3b82f6',
                   edgecolor='#333', linewidth=0.5, height=0.6)

    for bar, val in zip(bars, values[::-1]):
        if val > 0:
            ax.text(bar.get_width() + 0.2, bar.get_y() + bar.get_height() / 2,
                    str(val), ha='left', va='center', fontweight='bold', fontsize=9)

    ax.set_title(i18n['chart_method_title'], fontsize=11, fontweight='bold')
    ax.set_xlim(0, max(values + [1]) + 1.5)
    ax.xaxis.set_major_locator(plt.MaxNLocator(integer=True))
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode('utf-8')


def _fit_attack_chain_layout(build_layout, canvas_px, node_h):
    """Pick attack-chain spacing that fills a target box as fully as possible.

    Two things decide how large the chart ends up once scaled into the box:

    * the share of the height eaten by the gaps between levels. The drawing is
      scaled to fit, so only the ratio of node to gap matters — tightening the
      vertical gap makes every node proportionally bigger. This is where a deep
      tree wins the most.
    * whatever width is left once the height is settled. Spending it on wider
      nodes costs nothing until the tree is as wide as the box, and buys room
      for longer activity names.

    Returns `(node_w, h_gap, v_gap, positions, total_w, total_h)`.
    """
    canvas_w, canvas_h = canvas_px
    if not (canvas_w and canvas_h):
        positions, total_w, total_h = build_layout(3.0, 0.5, 1.2)[:3]
        return 3.0, 0.5, 1.2, positions, total_w, total_h

    target_aspect = canvas_w / canvas_h

    # Enough vertical room for the elbow connector and its arrowhead, no more.
    v_gap = 0.5
    h_gap = 0.45
    node_w = 3.0

    positions, total_w, total_h = build_layout(node_w, h_gap, v_gap)[:3]

    # Grow the nodes into the leftover width. Capped so a single straight chain
    # does not turn into a row of absurdly stretched boxes.
    budget_w = total_h * target_aspect
    for _ in range(24):
        if total_w >= budget_w or node_w >= 3.0 * 2.5:
            break
        step = min(0.25, (3.0 * 2.5) - node_w)
        cand_w = node_w + step
        cand_positions, cand_total_w, cand_total_h = build_layout(
            cand_w, h_gap + step * 0.15, v_gap,
        )[:3]
        if cand_total_w > budget_w:
            break
        node_w, h_gap = cand_w, h_gap + step * 0.15
        positions, total_w, total_h = cand_positions, cand_total_w, cand_total_h

    return node_w, h_gap, v_gap, positions, total_w, total_h


def _generate_attack_chain_chart(activities, pentest_name, lang=DEFAULT_LANGUAGE,
                                 canvas_px=None, risk_palette=None):
    """Generate a dependency graph (attack chain) as a landscape base64 PNG.

    Root node = pentest name.
    Activities with no depends_on link directly to root.
    Others follow their depends_on chain.

    `risk_palette` overrides the per-severity node accent colors (from the
    report theme); left None it uses the built-in defaults.

    `canvas_px` is the `(width, height)` in pixels of the box the chart will be
    displayed in. Given it, the chart is laid out to fill that box instead of
    taking whatever shape the tree happens to have: a deep, narrow chain would
    otherwise render as a tall image that gets scaled down to the height of the
    box, wasting the whole width. Left as None the chart keeps its natural
    proportions, which is what the PDF wants.
    """
    from matplotlib.patches import FancyBboxPatch
    import matplotlib.patheffects as pe

    act_list = list(activities)
    if not act_list:
        return ''

    by_id = {str(a.pk): a for a in act_list}

    # Build graph (M2M: each activity can depend on multiple parents)
    # Pre-fetch M2M dependencies
    dep_map = {}  # activity_id -> [parent_id, ...]
    for a in act_list:
        dep_map[str(a.pk)] = [str(d.pk) for d in a.depends_on_activities.all() if str(d.pk) in by_id]

    children_map = {}  # parent_id -> [activity] (tree: each child under first parent)
    extra_edges = []   # (parent_id, child_id) for additional parents
    roots = []
    for a in act_list:
        parents = dep_map.get(str(a.pk), [])
        if not parents:
            roots.append(a)
        else:
            # Place under first parent for tree layout
            children_map.setdefault(parents[0], []).append(a)
            for parent_id in parents[1:]:
                extra_edges.append((parent_id, str(a.pk)))

    # Handle orphans
    visited = set()
    def _visit(a):
        if str(a.pk) in visited:
            return
        visited.add(str(a.pk))
        for c in children_map.get(str(a.pk), []):
            _visit(c)
    for r in roots:
        _visit(r)
    for a in act_list:
        if str(a.pk) not in visited:
            roots.append(a)
            _visit(a)

    # Layout constants (in data coords)
    NODE_H = 0.65
    ROOT_H = 0.55

    def build_layout(node_w, h_gap, v_gap):
        """Place every node for one set of spacing constants.

        Returns `(positions, total_w, total_h, first_level_y)`.
        """
        sw_cache = {}

        def subtree_w(aid):
            if aid in sw_cache:
                return sw_cache[aid]
            ch = children_map.get(aid, [])
            if not ch:
                sw_cache[aid] = node_w
                return node_w
            w = sum(subtree_w(str(c.pk)) for c in ch) + h_gap * (len(ch) - 1)
            sw_cache[aid] = max(node_w, w)
            return sw_cache[aid]

        positions = {}  # aid -> (cx, cy)  center of node
        max_y = [0]

        def position_subtree(aid, left, top):
            positions[aid] = (left + subtree_w(aid) / 2, top)
            max_y[0] = max(max_y[0], top)
            child_left = left
            for c in children_map.get(aid, []):
                position_subtree(str(c.pk), child_left, top + NODE_H + v_gap)
                child_left += subtree_w(str(c.pk)) + h_gap

        total_roots_w = (
            sum(subtree_w(str(r.pk)) for r in roots)
            + h_gap * max(len(roots) - 1, 0)
        )
        first_level_y = ROOT_H + v_gap

        start_x = 0.0
        for r in roots:
            position_subtree(str(r.pk), start_x, first_level_y)
            start_x += subtree_w(str(r.pk)) + h_gap

        return (
            positions,
            max(total_roots_w, node_w) + 1.0,
            max_y[0] + NODE_H + 0.8,
            first_level_y,
        )

    # Natural spacing, used as-is when no target box is given.
    NODE_W, H_GAP, V_GAP = 3.0, 0.5, 1.2
    positions, total_w, total_h, _ = build_layout(NODE_W, H_GAP, V_GAP)

    if canvas_px:
        NODE_W, H_GAP, V_GAP, positions, total_w, total_h = _fit_attack_chain_layout(
            build_layout, canvas_px, NODE_H,
        )

    root_y = 0.0

    # Root center
    root_cx = total_w / 2
    root_cy = root_y

    root_w_half = min(len(pentest_name) * 0.085 + 0.5, 4.0)

    def content_bbox():
        """Extent actually drawn, root box included, in data coordinates."""
        xs = [root_cx - root_w_half, root_cx + root_w_half]
        ys = [root_cy - ROOT_H / 2, root_cy + ROOT_H / 2]
        for cx, cy in positions.values():
            xs += [cx - NODE_W / 2, cx + NODE_W / 2]
            ys += [cy - NODE_H / 2, cy + NODE_H / 2]
        return min(xs), min(ys), max(xs), max(ys)

    risk_colors = risk_palette or {
        'critical': '#a855f7', 'high': '#ef4444', 'medium': '#f97316',
        'low': '#eab308', 'info': '#3b82f6',
    }
    status_labels = get_labels(lang)['attack_chain_status']

    # Create figure (landscape) — cap size to avoid decompression bomb
    fig_w = min(max(total_w * 1.1, 8), 40)
    fig_h = min(max(total_h * 1.1, 4), 25)

    # Text is sized in points, so it does not follow the data coordinates. This
    # is the inches-per-data-unit of the natural layout; the fonts below are
    # rescaled by however far the fitted layout departs from it, which keeps
    # the labels the same size relative to the boxes they sit in.
    NATURAL_SCALE = 1.1
    font_k = 1.0

    if canvas_px:
        canvas_w, canvas_h = canvas_px
        fig_w, fig_h = canvas_w / 150, canvas_h / 150

        # Frame the tree in a view box with the canvas proportions, so the
        # saved PNG needs no padding to fit and lands at full size. Centring on
        # what is actually drawn keeps the margins even.
        target_aspect = fig_w / fig_h
        bx0, by0, bx1, by1 = content_bbox()
        margin = NODE_H * 0.6
        content_w, content_h = (bx1 - bx0) + 2 * margin, (by1 - by0) + 2 * margin
        view_h = max(content_h, content_w / target_aspect)
        view_w = view_h * target_aspect
        cx0, cy0 = (bx0 + bx1) / 2, (by0 + by1) / 2

        fig, ax = plt.subplots(figsize=(fig_w, fig_h))
        fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
        ax.set_xlim(cx0 - view_w / 2, cx0 + view_w / 2)
        ax.set_ylim(cy0 + view_h / 2, cy0 - view_h / 2)  # inverted y (top-down)
        font_k = max(min((fig_h / view_h) / NATURAL_SCALE, 2.5), 0.45)
    else:
        fig, ax = plt.subplots(figsize=(fig_w, fig_h))
        ax.set_xlim(-0.5, total_w + 0.5)
        ax.set_ylim(total_h + 0.4, -0.8)  # inverted y (top-down)

    ax.set_aspect('equal')
    ax.axis('off')
    fig.patch.set_alpha(0)
    ax.set_facecolor('none')

    # Draw edges
    def draw_edge(x1, y1, x2, y2):
        mid_y = (y1 + y2) / 2
        ax.plot([x1, x1, x2, x2], [y1, mid_y, mid_y, y2],
                color='#999', linewidth=1.2, solid_capstyle='round')
        # Arrowhead
        arrow_size = 0.08
        ax.plot([x2 - arrow_size, x2, x2 + arrow_size],
                [y2 - arrow_size * 1.5, y2, y2 - arrow_size * 1.5],
                color='#999', linewidth=1.2, solid_capstyle='round')

    # Root → first level edges
    for r in roots:
        pos = positions[str(r.pk)]
        draw_edge(root_cx, root_cy + ROOT_H / 2, pos[0], pos[1] - NODE_H / 2)

    # Parent → children edges
    def draw_children_edges(aid):
        ch = children_map.get(aid, [])
        if not ch:
            return
        px, py = positions[aid]
        for c in ch:
            cid = str(c.pk)
            cx, cy = positions[cid]
            draw_edge(px, py + NODE_H / 2, cx, cy - NODE_H / 2)
            draw_children_edges(cid)
    for r in roots:
        draw_children_edges(str(r.pk))

    # Extra edges (additional M2M parents) — dashed
    for parent_id, child_id in extra_edges:
        if parent_id in positions and child_id in positions:
            px, py = positions[parent_id]
            cx, cy = positions[child_id]
            mid_y = (py + NODE_H / 2 + cy - NODE_H / 2) / 2
            ax.plot([px, px, cx, cx],
                    [py + NODE_H / 2, mid_y, mid_y, cy - NODE_H / 2],
                    color='#999', linewidth=1.0, linestyle='dashed', solid_capstyle='round')

    # Draw root node
    root_box = FancyBboxPatch(
        (root_cx - root_w_half, root_cy - ROOT_H / 2), root_w_half * 2, ROOT_H,
        boxstyle="round,pad=0.1", facecolor='#059669', edgecolor='#047857', linewidth=1.5,
    )
    ax.add_patch(root_box)
    ax.text(root_cx, root_cy, pentest_name, ha='center', va='center',
            fontsize=9 * font_k, fontweight='bold', color='white',
            path_effects=[pe.withStroke(linewidth=2, foreground='#047857')])

    # Draw activity nodes
    def truncate(s, mx):
        return (s[:mx - 1] + '…') if s and len(s) > mx else (s or '')

    # Wider boxes fit more of the activity name; the natural layout allowed 30
    # characters across 3.0 units, and the ratio holds as the nodes grow.
    name_chars = max(int(NODE_W * 10), 12)

    for a in act_list:
        aid = str(a.pk)
        if aid not in positions:
            continue
        cx, cy = positions[aid]
        risk_color = risk_colors.get(a.risk, '#999')

        # Node box
        box = FancyBboxPatch(
            (cx - NODE_W / 2, cy - NODE_H / 2), NODE_W, NODE_H,
            boxstyle="round,pad=0.08", facecolor='#f8f8f8', edgecolor='#ccc', linewidth=0.8,
        )
        ax.add_patch(box)

        # Risk accent bar (top)
        ax.plot([cx - NODE_W / 2 + 0.1, cx + NODE_W / 2 - 0.1],
                [cy - NODE_H / 2, cy - NODE_H / 2],
                color=risk_color, linewidth=3, solid_capstyle='round')

        # Activity name
        name = truncate(a.name, name_chars)
        ax.text(cx, cy - 0.08, name, ha='center', va='center',
                fontsize=7 * font_k, fontweight='600', color='#222')

        # Status label
        status_text = status_labels.get(a.status, a.status or '')
        ax.text(cx, cy + 0.2, status_text, ha='center', va='center',
                fontsize=5.5 * font_k, color='#666')

    buf = io.BytesIO()
    if canvas_px:
        # No tight bbox: it would crop back to the drawing and undo the framing
        # that makes the PNG match the target box.
        fig.savefig(buf, format='png', dpi=150, pad_inches=0, transparent=True)
    else:
        plt.tight_layout(pad=0.3)
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight', transparent=True)
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode('utf-8')


def _compute_blue_team_data(pentest, activities, lang=DEFAULT_LANGUAGE):
    """Compute all blue team data for the PDF report using stats_service."""
    from secmatrix.stats_service import get_or_compute_stats

    i18n = get_labels(lang)

    total_items = len(activities)
    if total_items == 0:
        return None

    stats = get_or_compute_stats(pentest)

    det = stats.get('detection_summary', {})
    met = stats.get('metrics', {})
    resp = stats.get('response_summary', {})

    by_status_tool = det.get('by_status_tool', {})
    by_status_siem = det.get('by_status_siem', {})

    def calc_rate(by_st):
        detected = (
            by_st.get('blocked', 0) + by_st.get('partial_block', 0) +
            by_st.get('detected', 0) + by_st.get('partial_detect', 0)
        )
        if total_items == 0:
            return 0
        return round((detected / total_items) * 10000) / 100

    tool_rate = calc_rate(by_status_tool)
    siem_rate = calc_rate(by_status_siem)
    gap = round((tool_rate - siem_rate) * 100) / 100

    # Generate combined donut chart (single image with both donuts)
    detection_donuts_b64 = _generate_detection_donuts(
        by_status_tool, by_status_siem, tool_rate, siem_rate, lang,
    )

    # Build comparison table rows
    comparison_rows = []
    for st in DETECTION_STATUS_ORDER:
        comparison_rows.append({
            'status': st,
            'label': i18n['detection_status_labels'].get(st, st),
            'tool_count': by_status_tool.get(st, 0),
            'siem_count': by_status_siem.get(st, 0),
        })

    # MTTD delta
    mttd_tool_s = det.get('mttd_tool_seconds')
    mttd_siem_s = det.get('mttd_siem_seconds')
    mttd_delta = None
    if mttd_tool_s and mttd_siem_s and mttd_tool_s > 0:
        mttd_delta = f'{(mttd_siem_s / mttd_tool_s):.1f}x'

    # MTTC geral (média dos canais com dados)
    from secmatrix.stats_service import _format_duration
    mttc_tool_s = det.get('mttc_tool_seconds')
    mttc_siem_s = det.get('mttc_siem_seconds')
    mttc_vals = [v for v in (mttc_tool_s, mttc_siem_s) if v]
    mttc_seconds = sum(mttc_vals) / len(mttc_vals) if mttc_vals else None
    mttc_formatted = _format_duration(mttc_seconds) if mttc_seconds else '—'

    # Detection method chart
    by_method = det.get('by_method', {})
    method_chart_b64 = _generate_method_chart(by_method, lang)

    # Method table rows (sorted by count desc, for table fallback)
    method_rows = sorted(
        [
            {'method': i18n['detection_method_labels'].get(k, k), 'count': v}
            for k, v in by_method.items() if v > 0
        ],
        key=lambda x: x['count'], reverse=True,
    )

    # Confidence chart
    by_confidence = det.get('by_confidence', {})
    confidence_chart_b64 = _generate_confidence_chart(by_confidence, lang)

    # Confidence rows
    confidence_order = ['critical', 'high', 'medium', 'low', 'sem_apontamento']
    confidence_rows = [
        {
            'label': i18n['confidence_labels'].get(c, c),
            'count': by_confidence.get(c, 0),
            'color': CONFIDENCE_COLORS.get(c, '#999'),
        }
        for c in confidence_order
    ]

    # Response summary — "no_incident" = total findings minus those with other statuses
    resp_by_status = resp.get('by_status', {})
    other_response_count = sum(
        resp_by_status.get(st, 0)
        for st in RESPONSE_STATUS_ORDER if st != 'no_incident'
    )
    no_incident_count = max(total_items - other_response_count, 0)
    response_rows = []
    response_labels = i18n['response_status_labels']
    for st in RESPONSE_STATUS_ORDER:
        if st == 'no_incident':
            response_rows.append({'label': response_labels[st], 'count': no_incident_count})
        else:
            response_rows.append({'label': response_labels.get(st, st), 'count': resp_by_status.get(st, 0)})
    has_responses = resp.get('total', 0) > 0

    return {
        # KPI cards
        'detection_coverage': f'{met.get("detection_coverage", 0):.2f}',
        'mttd_formatted': met.get('mttd_formatted') or '—',
        'mttr_formatted': met.get('mttr_formatted') or '—',
        'simulation_efficiency': f'{met.get("simulation_efficiency", 0):.2f}',
        'fully_handled': met.get('fully_handled_activities', 0),
        # Donuts (single combined image)
        'donuts_b64': detection_donuts_b64,
        'tool_rate': f'{tool_rate:.2f}',
        'siem_rate': f'{siem_rate:.2f}',
        'gap': gap,
        'gap_formatted': f'{gap:+.2f}' if gap != 0 else '',
        'comparison_rows': comparison_rows,
        # MTTD & MTTC
        'mttd_tool_formatted': det.get('mttd_tool_formatted') or '—',
        'mttd_siem_formatted': det.get('mttd_siem_formatted') or '—',
        'mttd_delta': mttd_delta or '—',
        'mttc_tool_formatted': det.get('mttc_tool_formatted') or '—',
        'mttc_siem_formatted': det.get('mttc_siem_formatted') or '—',
        # Detection method
        'method_chart_b64': method_chart_b64,
        'method_rows': method_rows,
        # Confidence
        'confidence_chart_b64': confidence_chart_b64,
        'confidence_rows': confidence_rows,
        # Tool efficacy heatmap
        'tool_heatmap_rows': stats.get('tool_heatmap', {}).get('rows', []),
        # Position coverage heatmap
        'position_heatmap_rows': stats.get('position_heatmap', {}).get('rows', []),
        # Metrics
        'false_positive_rate': f'{met.get("false_positive_rate", 0):.2f}',
        'true_positives': det.get('true_positives', 0),
        # Response
        'has_responses': has_responses,
        'response_total': resp.get('total', 0),
        'response_rows': response_rows,
    }


def _get_evidence_data(evidence, figure_counter):
    """Read evidence file and return data for rendering in the report."""
    ext = evidence.file_name.rsplit('.', 1)[-1].lower() if '.' in evidence.file_name else ''
    is_image = evidence.file_type == 'image'
    is_text = evidence.file_type in ('source_code', 'text')
    is_note = evidence.file_type == 'note'
    is_body_text = evidence.file_type == 'body_text'

    result = {
        'name': evidence.name,
        'file_name': evidence.file_name,
        'file_type': evidence.file_type,
        'file_type_display': evidence.get_file_type_display(),
        'is_image': is_image,
        'is_text': is_text,
        'is_note': is_note,
        'is_body_text': is_body_text,
        'extension': ext if ext != 'jpg' else 'jpeg',
        'base64': '',
        'text_content': '',
        'figure_num': figure_counter,
    }

    if not evidence.file:
        return result

    try:
        evidence.file.open('rb')
        data = evidence.file.read()
        evidence.file.close()

        if is_image:
            result['base64'] = base64.b64encode(data).decode('utf-8')
        elif is_body_text:
            raw = data.decode('utf-8', errors='replace')
            result['text_content'] = _md_to_html(raw)
        elif is_text or is_note:
            raw = data.decode('utf-8', errors='replace')
            result['text_content'] = _md_to_html(raw) if is_note else raw
    except Exception as e:
        logger.warning(f'Could not read evidence file {evidence.file_name}: {e}')

    return result


def _build_finding_data(activity, figure_counter, lang=DEFAULT_LANGUAGE):
    """Transform an Activity into template-ready finding dict."""
    i18n = get_labels(lang)
    risk = activity.risk or 'info'

    # Build affected resources from origin + destination. The same host is
    # often both, so the list is deduplicated while keeping the order it was
    # entered in.
    resources = []
    seen_resources = set()
    for item in list(activity.origin or []) + list(activity.destination or []):
        value = (item if isinstance(item, str) else str(item)).strip()
        if not value or value in seen_resources:
            continue
        seen_resources.add(value)
        resources.append(value)
    affected_resources = ', '.join(resources) if resources else '-'

    # Load evidences (only image, source_code, text, note, body_text)
    evidences_data = []
    for ev in activity.evidences.filter(
        enabled=True, file_type__in=['image', 'source_code', 'text', 'note', 'body_text'],
    ).order_by('order', 'created'):
        figure_counter += 1
        evidences_data.append(_get_evidence_data(ev, figure_counter))

    # Framework catalog names: pt-br reports prefer the translated name
    def _catalog_name(obj):
        if lang == 'pt-br':
            return obj.name_pt or obj.name
        return obj.name or obj.name_pt

    # MITRE technique info
    technique_name = ''
    technique_id = ''
    if activity.technique:
        technique_name = _catalog_name(activity.technique)
        technique_id = activity.technique.mitre_id

    # OWASP item info
    owasp_item_name = ''
    owasp_item_id = ''
    if activity.owasp_item:
        owasp_item_name = _catalog_name(activity.owasp_item)
        owasp_item_id = activity.owasp_item.owasp_id

    # Framework reference (generic label for the template)
    framework_ref_label = ''
    framework_ref_value = ''
    if technique_id:
        framework_ref_label = 'MITRE ATT&CK'
        framework_ref_value = f'{technique_id} - {technique_name}'
    elif owasp_item_id:
        framework_ref_label = 'OWASP'
        framework_ref_value = f'{owasp_item_id} - {owasp_item_name}'

    return {
        'id': str(activity.pk),
        'name': activity.name,
        'start_datetime': activity.start_datetime,
        'end_datetime': activity.end_datetime,
        'risk': risk,
        'risk_display': RISK_DISPLAY.get(risk, risk),
        'status': activity.status,
        'status_display': i18n['status_display'].get(activity.status, activity.status),
        'status_color': STATUS_COLORS.get(activity.status, '#666'),
        'affected_resources': affected_resources,
        'tactical_position_name': activity.tactical_position.name if activity.tactical_position else '',
        'description': _md_to_html(activity.description),
        'caveat_description': _md_to_html(activity.caveat_description),
        'recommendation': _md_to_html(activity.recommendation),
        'technique_name': technique_name,
        'technique_id': technique_id,
        'owasp_item_name': owasp_item_name,
        'owasp_item_id': owasp_item_id,
        'framework_ref_label': framework_ref_label,
        'framework_ref_value': framework_ref_value,
        'evidences': evidences_data,
        # Retest fields (populated later if applicable)
        'retest_status': None,
        'retest_status_display': None,
        'retest_status_color': None,
        'retest_observations': None,
        'retest_evidences': [],
        # Detection fields (populated later if blue_team_enabled)
        'has_detection': False,
        'detection_detected_by': None,
        'detection_method': None,
        'detection_source': None,
        'detection_confidence': None,
        'detection_is_tp': None,
        'detection_status_tool': None,
        'detection_status_siem': None,
        'detection_tools': None,
        'detection_tool_other': None,
        'detection_tool_detected_at': None,
        'detection_tool_contained_at': None,
        'detection_siem_detected_at': None,
        'detection_siem_contained_at': None,
        'detection_observations': None,
        'detection_evidences': [],
        # Response fields
        'has_response': False,
        'response_status': None,
        'response_responded_by': None,
        'response_started_at': None,
        'response_completed_at': None,
        'response_containment': None,
        'response_eradication': None,
        'response_recovery': None,
        'response_observations': None,
    }, figure_counter


def _build_framework_sections(findings, activities, pentest_frameworks, lang=DEFAULT_LANGUAGE):
    """Group findings into framework sections, respecting priority order.

    Each section is a dict with 'name', 'framework_type', and 'findings'.
    Activities not matching any framework go into an 'Outros' section at the end.
    """
    if not pentest_frameworks:
        # No frameworks: single unnamed section with all findings
        return [{'name': '', 'framework_type': '', 'findings': findings}]

    # Build a map of activity_id -> finding_data
    act_list = list(activities)
    finding_map = {}
    for idx, act in enumerate(act_list):
        if idx < len(findings):
            finding_map[str(act.pk)] = findings[idx]

    # Get OWASP framework IDs
    owasp_fw_ids = {
        fw.id: fw for fw in pentest_frameworks
        if fw.framework_type.startswith('owasp_')
    }

    has_mitre = any(fw.framework_type == 'mitre_attack' for fw in pentest_frameworks)

    # Assign each finding to a framework
    fw_findings = {fw.id: [] for fw in pentest_frameworks}
    unassigned = []
    assigned_ids = set()

    for act in act_list:
        finding = finding_map.get(str(act.pk))
        if not finding:
            continue

        placed = False

        # Check MITRE
        if has_mitre and act.technique_id:
            mitre_fw = next(
                (fw for fw in pentest_frameworks if fw.framework_type == 'mitre_attack'),
                None,
            )
            if mitre_fw:
                fw_findings[mitre_fw.id].append(finding)
                assigned_ids.add(finding['id'])
                placed = True

        # Check OWASP
        if not placed and act.owasp_item_id and act.owasp_item:
            fw_id = act.owasp_item.framework_id
            if fw_id in owasp_fw_ids:
                fw_findings[fw_id].append(finding)
                assigned_ids.add(finding['id'])
                placed = True

        if not placed:
            unassigned.append(finding)

    sections = []
    for fw in pentest_frameworks:
        section_findings = fw_findings.get(fw.id, [])
        if section_findings:
            sections.append({
                'name': fw.name,
                'framework_type': fw.framework_type,
                'findings': section_findings,
            })

    if unassigned:
        sections.append({
            'name': get_labels(lang)['other_section'],
            'framework_type': '',
            'findings': unassigned,
        })

    return sections


def generate_pentest_report(report):
    """Generate a PDF report for a pentest and save it to the Report model."""
    report.status = 'generating'
    report.save()

    try:
        from secmatrix.services.report_data_collector import collect_report_data

        pentest = report.pentest
        company = pentest.company

        # Collect all report data (shared with PPTX generator)
        context = collect_report_data(report)

        # Render HTML
        html_content = render_to_string('reports/pentest_report.html', context)

        # Generate PDF with WeasyPrint
        pdf_bytes = weasyprint.HTML(
            string=html_content,
            base_url=settings.BASE_DIR if hasattr(settings, 'BASE_DIR') else '.',
            url_fetcher=make_safe_url_fetcher(),
        ).write_pdf(custom_metadata=True)

        # Save PDF to report
        epoch = int(datetime.now().timestamp())
        filename = (
            f'report_{company.name}_{pentest.name}_{report.version}_{epoch}'
            .replace(' ', '_')
            .replace('/', '-')
            + '.pdf'
        )
        filepath = f'{company.id}/{filename}'
        report.file.save(filepath, ContentFile(pdf_bytes), save=False)
        report.status = 'completed'
        report.save()

        logger.info(f'Report generated successfully: {report.id}')
        return report

    except Exception as e:
        logger.exception(f'Failed to generate report {report.id}: {e}')
        report.status = 'failed'
        report.error_message = str(e)
        report.save()
        raise
