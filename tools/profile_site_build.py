"""Measure local site build stages on an isolated checkout without sending notifications."""

import argparse
import ast
import json
import os
from pathlib import Path
import resource
import sys
from time import perf_counter


STAGES = {
    'p = load_prices(': 'prices',
    'P = panels(': 'panels',
    'f = features(': 'features',
    'S = tiers(': 'tiers',
    '# ---- 大盤狀態': 'market_and_signal_log',
    '# ---- 追蹤報酬': 'tracking_returns',
    '# ---- 持有追蹤': 'position_tracking',
    '# ---- 籌碼': 'chips_and_stock_list',
    '# ---- 模型評分': 'model',
    '# ---- 新高突破': 'new_high',
    'cscore = {}': 'composite_scores_and_detection',
    '# ---- 每月前20': 'monthly_selection',
    '# ---- 月營收年增率': 'revenue_to_stock_payload',
    '# ---- 撿跌深真實紀錄': 'forward_reports_and_render',
    '# ---- Telegram 通知': 'notification_preparation',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--timestamp', default='2026-12-25T06:00:00Z')
    args = parser.parse_args()
    for key in ('TELEGRAM_BOT_TOKEN', 'TELEGRAM_CHAT_ID'):
        os.environ.pop(key, None)
    sys.path.insert(0, str(Path.cwd()))

    path = Path('build_site.py')
    source = path.read_text(encoding='utf-8')
    tree = ast.parse(source, filename=str(path))
    lines = source.splitlines()
    stages = {}
    for prefix, label in STAGES.items():
        points = [i for i, line in enumerate(lines, 1) if line.startswith(prefix)]
        if len(points) != 1:
            raise ValueError(f'Expected one marker for {label}')
        stmt = next(stmt for stmt in tree.body if stmt.lineno >= points[0])
        stages[stmt.lineno] = label

    class FreezeClock(ast.NodeTransformer):
        def visit_Call(self, node):
            self.generic_visit(node)
            if ast.unparse(node.func) == 'pd.Timestamp.now':
                return ast.copy_location(ast.Call(
                    func=ast.Attribute(value=ast.Name(id='pd', ctx=ast.Load()), attr='Timestamp', ctx=ast.Load()),
                    args=[ast.Constant(args.timestamp)], keywords=[]), node)
            return node

    FreezeClock().visit(tree)
    for index, stmt in reversed(list(enumerate(tree.body))):
        if stmt.lineno in stages:
            marker = ast.parse(f'mark({stages[stmt.lineno]!r})').body[0]
            tree.body.insert(index, ast.copy_location(marker, stmt))

    ticks = [('startup', perf_counter())]
    globals_ = {'__name__': '__main__', '__file__': str(path), 'mark': lambda name: ticks.append((name, perf_counter()))}
    exec(compile(ast.fix_missing_locations(tree), str(path), 'exec'), globals_)
    end = perf_counter()
    stages = {label: stop - start for (label, start), (_, stop) in zip(ticks, ticks[1:] + [('', end)])}
    result = {'seconds': end - ticks[0][1], 'peak_rss_mib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
              'stages_seconds': stages}
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
