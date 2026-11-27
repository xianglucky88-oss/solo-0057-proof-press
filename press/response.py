import json


def response(start, status, kind, content):
    start(status, [('Content-Type',kind),('Content-Length',str(len(content))),('Cache-Control','no-store')])
    return [content]


def send_json(start, status, data):
    return response(start, status, 'application/json; charset=utf-8', json.dumps(data, separators=(',',':')).encode())
