from pathlib import Path

from .response import response, send_json

ROOT = Path(__file__).resolve().parent.parent / 'web'
TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css'}
ALIASES = {'/lenticular': 'lenticular.html', '/lenticular/': 'lenticular.html'}


def serve(path, start):
    name = ALIASES.get(path, path.lstrip('/'))
    if name == '':
        name = 'index.html'
    file = (ROOT / name).resolve()
    if not file.is_relative_to(ROOT) or file.suffix not in TYPES:
        return send_json(start, '404 Not Found', {'error': 'Unknown asset.'})
    try:
        content = file.read_bytes()
    except OSError:
        return send_json(start, '404 Not Found', {'error': 'Unknown asset.'})
    return response(start, '200 OK', TYPES[file.suffix] + '; charset=utf-8', content)
