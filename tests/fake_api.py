"""Stands in for automatio.ai in the ComfyUI job, which has no API key."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer

PICTURE = "https://raw.githubusercontent.com/automatio-co/comfyui-automatio/main/icon.png"


class Handler(BaseHTTPRequestHandler):
    def answer(self, body):
        raw = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.answer({"jobId": "job-1", "status": "completed", "result": "A blue and white tram on a wet street.", "creditsSpent": 5})

    def do_POST(self):
        self.rfile.read(int(self.headers["content-length"]))
        if self.path.endswith("/agent"):
            self.answer({"jobId": "job-1", "status": "running"})
        else:
            self.answer({"success": True, "data": {"screenshotUrl": PICTURE, "title": "Example"}})


HTTPServer(("127.0.0.1", 9000), Handler).serve_forever()
