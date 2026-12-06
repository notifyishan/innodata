"""Serve the Click factory submission dashboard on this computer."""

import argparse
import io
import json
import re
import shutil
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
UI = ROOT / 'dashboard'
SUBMISSION = ROOT / 'submission'
DEMO = ROOT / 'pilot-output' / 'track-1-demo.mp4'
STYLES = {'/': ('index.html', 'text/html'), '/styles.css': ('styles.css', 'text/css'),
          '/app.js': ('app.js', 'text/javascript')}
TASKS = ('date-bounds', 'choice-aliases', 'empty-help-sections', 'underline-color', 'path-suffixes')


class Dashboard(BaseHTTPRequestHandler):
    def do_GET(self):
        self.serve()

    def do_HEAD(self):
        self.serve()

    def serve(self):
        path = urlsplit(self.path).path
        if path in STYLES:
            file, media = STYLES[path]
            self.file(UI / file, media + '; charset=utf-8')
        elif path == '/api/report':
            report = json.loads((SUBMISSION / 'validation.json').read_text(encoding='utf-8'))
            self.payload(json.dumps({**report, 'videoAvailable': DEMO.is_file()}).encode(), 'application/json')
        elif path == '/demo.mp4':
            self.file(DEMO, 'video/mp4', allow_ranges=True)
        elif path == '/demo-script.txt':
            self.file(ROOT / 'DEMO-SCRIPT.txt', 'text/plain; charset=utf-8')
        elif path == '/validation.json':
            self.file(SUBMISSION / 'validation.json', 'application/json')
        elif path == '/packages.zip':
            self.zip_tasks(TASKS, 'click-task-packages.zip')
        elif path.startswith('/api/tasks/'):
            self.task_route(path.removeprefix('/api/tasks/').split('/'))
        else:
            self.send_error(404)

    def task_route(self, parts):
        name, *action = parts
        if name not in TASKS:
            self.send_error(404)
        elif action == ['instruction']:
            self.file(SUBMISSION / 'tasks' / name / 'instruction.md', 'text/plain; charset=utf-8')
        elif action == ['package.zip']:
            self.zip_tasks((name,), name + '.zip')
        elif (len(action) == 3 and action[0] == 'logs' and action[1] in {'nop', 'oracle'}
              and action[2] in {'features.txt', 'regressions.txt'}):
            self.file(SUBMISSION / 'evidence' / name / action[1] / action[2], 'text/plain; charset=utf-8')
        else:
            self.send_error(404)

    def respond(self, status, media, length, **extra):
        self.send_response(status)
        self.send_header('Content-Type', media)
        self.send_header('Content-Length', str(length))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-cache')
        for name, value in extra.items():
            self.send_header(name, value)
        self.end_headers()

    def payload(self, data, media, **extra):
        self.respond(200, media, len(data), **extra)
        if self.command != 'HEAD':
            self.wfile.write(data)

    def zip_tasks(self, names, filename):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name in names:
                path = SUBMISSION / 'tasks' / name
                for file in sorted(path.rglob('*')):
                    if file.is_file():
                        archive.write(file, file.relative_to(SUBMISSION / 'tasks').as_posix())
        self.payload(buffer.getvalue(), 'application/zip', **{
            'Content-Disposition': f'attachment; filename="{filename}"',
        })

    def file(self, file, media, allow_ranges=False):
        if not file.is_file():
            self.send_error(404)
            return
        length = file.stat().st_size
        range_header = self.headers_in_range() if allow_ranges else None
        start, end = 0, length - 1
        extra = {'Accept-Ranges': 'bytes'} if allow_ranges else {}
        if range_header:
            match = re.fullmatch(r'bytes=(\d*)-(\d*)', range_header)
            if not match or not any(match.groups()):
                self.respond(416, media, 0, **{'Content-Range': f'bytes */{length}'})
                return
            first, last = match.groups()
            if first:
                start = int(first)
                end = min(int(last), end) if last else end
            else:
                start = max(0, length - int(last))
            if start > end:
                self.respond(416, media, 0, **{'Content-Range': f'bytes */{length}'})
                return
            extra['Content-Range'] = f'bytes {start}-{end}/{length}'
        self.respond(206 if range_header else 200, media, end - start + 1, **extra)
        if self.command == 'HEAD':
            return
        try:
            with file.open('rb') as source:
                if not range_header:
                    shutil.copyfileobj(source, self.wfile)
                else:
                    source.seek(start)
                    remaining = end - start + 1
                    while remaining:
                        block = source.read(min(remaining, 65536))
                        if not block:
                            break
                        self.wfile.write(block)
                        remaining -= len(block)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def headers_in_range(self):
        return self.headers.get('Range')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.port), Dashboard) as server:
        print(f'Dashboard: http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
