#!/usr/bin/env python3
"""
iPadMusic - Ultra-lightweight streaming music player for old iPads (iOS 5 / 512MB RAM).
Uses Python stdlib only (~10-12 MB RAM) and streams MP3s from Internet Archive
with zero local storage or database.
"""

import http.server
import json
import os
import socketserver
import urllib.parse
import urllib.request

PORT = int(os.environ.get("PORT", 5001))

HTML_PAGE = rb"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0">
<title>iPadMusic</title>
<style>
body {
  margin: 0;
  padding: 12px;
  background: #000;
  color: #fff;
  font-family: "Courier New", Courier, monospace;
  font-size: 14px;
}
h1 {
  margin: 0 0 12px 0;
  font-size: 16px;
  letter-spacing: 2px;
  text-transform: uppercase;
  border-bottom: 2px solid #fff;
  padding-bottom: 6px;
}
form {
  margin-bottom: 12px;
}
input[type="text"] {
  width: 68%;
  padding: 8px;
  font-family: "Courier New", Courier, monospace;
  font-size: 14px;
  background: #000;
  color: #fff;
  border: 1px solid #fff;
  border-radius: 0;
}
button {
  width: 26%;
  padding: 8px;
  font-family: "Courier New", Courier, monospace;
  font-size: 14px;
  background: #fff;
  color: #000;
  border: 1px solid #fff;
  border-radius: 0;
  font-weight: bold;
  text-transform: uppercase;
}
#player-box {
  background: #000;
  padding: 10px;
  margin-bottom: 10px;
  border: 1px solid #fff;
}
#now-playing {
  font-size: 13px;
  color: #fff;
  margin-bottom: 8px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
audio {
  width: 100%;
}
#status {
  font-size: 12px;
  color: #aaa;
  margin-bottom: 8px;
  text-transform: uppercase;
}
ul {
  list-style: none;
  margin: 0;
  padding: 0;
  border-top: 1px solid #444;
}
li {
  padding: 10px 8px;
  border-bottom: 1px solid #444;
  cursor: pointer;
}
li.active {
  background: #fff;
  color: #000;
}
.artist {
  display: block;
  font-size: 11px;
  color: #999;
  margin-top: 2px;
}
li.active .artist {
  color: #333;
}
</style>
</head>
<body>
<h1>iPadMusic</h1>
<form id="search-form">
  <input type="text" id="q" placeholder="Search music..." value="lofi">
  <button type="submit">Go</button>
</form>
<div id="player-box">
  <div id="now-playing">Tap a track to play</div>
  <audio id="audio" controls="controls" preload="none"></audio>
</div>
<div id="status">Ready</div>
<ul id="list"></ul>

<script>
(function() {
  var form = document.getElementById("search-form");
  var input = document.getElementById("q");
  var list = document.getElementById("list");
  var status = document.getElementById("status");
  var audio = document.getElementById("audio");
  var nowPlaying = document.getElementById("now-playing");
  var activeLi = null;

  function search(query) {
    status.innerHTML = "Searching...";
    list.innerHTML = "";
    var xhr = new XMLHttpRequest();
    xhr.open("GET", "/api/search?q=" + encodeURIComponent(query), true);
    xhr.onreadystatechange = function() {
      if (xhr.readyState === 4) {
        if (xhr.status === 200) {
          var data = JSON.parse(xhr.responseText);
          renderList(data.tracks || []);
        } else {
          status.innerHTML = "Search error (" + xhr.status + ")";
        }
      }
    };
    xhr.send();
  }

  function renderList(tracks) {
    status.innerHTML = tracks.length + " track(s)";
    for (var i = 0; i < tracks.length; i++) {
      (function(t) {
        var li = document.createElement("li");
        li.innerHTML = escapeHtml(t.title) + '<span class="artist">' + escapeHtml(t.artist) + '</span>';
        li.onclick = function() {
          playTrack(t, li);
        };
        list.appendChild(li);
      })(tracks[i]);
    }
  }

  function playTrack(t, li) {
    if (activeLi) {
      activeLi.className = "";
    }
    activeLi = li;
    li.className = "active";
    nowPlaying.innerHTML = "Loading: " + escapeHtml(t.title);

    var xhr = new XMLHttpRequest();
    xhr.open("GET", "/api/stream_url?id=" + encodeURIComponent(t.id), true);
    xhr.onreadystatechange = function() {
      if (xhr.readyState === 4) {
        if (xhr.status === 200) {
          var data = JSON.parse(xhr.responseText);
          if (data.url) {
            nowPlaying.innerHTML = escapeHtml(t.title);
            audio.src = data.url;
            audio.play();
          } else {
            nowPlaying.innerHTML = "No MP3 found for this item";
          }
        } else {
          nowPlaying.innerHTML = "Failed to load track";
        }
      }
    };
    xhr.send();
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  form.onsubmit = function(e) {
    if (e && e.preventDefault) e.preventDefault();
    var q = input.value.replace(/^\s+|\s+$/g, "");
    if (q) search(q);
    return false;
  };

  search("lofi");
})();
</script>
</body>
</html>
"""


def fetch_json(url: str, timeout: int = 20) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "iPadMusic/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def search_audius(query: str) -> list:
    url = (
        f"https://discoveryprovider.audius.co/v1/tracks/search"
        f"?query={urllib.parse.quote(query)}&app_name=iPadMusic"
    )
    data = fetch_json(url)
    tracks = []
    for d in data.get("data", [])[:25]:
        tid = d.get("id")
        if not tid:
            continue
        title = d.get("title") or "Unknown"
        artist = (d.get("user") or {}).get("name") or "Unknown"
        tracks.append({
            "id": "url:" + f"https://discoveryprovider.audius.co/v1/tracks/{tid}/stream?app_name=iPadMusic",
            "title": str(title),
            "artist": str(artist),
        })
    return tracks


def search_archive(query: str) -> list:
    q = urllib.parse.quote(f"({query}) AND mediatype:audio AND format:MP3")
    url = (
        f"https://archive.org/advancedsearch.php?q={q}"
        "&fl[]=identifier&fl[]=title&fl[]=creator"
        "&rows=25&page=1&output=json"
    )
    data = fetch_json(url)
    docs = data.get("response", {}).get("docs", [])
    tracks = []
    for d in docs:
        ident = d.get("identifier")
        if not ident:
            continue
        title = d.get("title") or ident
        if isinstance(title, list):
            title = title[0]
        creator = d.get("creator") or "Unknown"
        if isinstance(creator, list):
            creator = creator[0]
        tracks.append({"id": ident, "title": str(title), "artist": str(creator)})
    return tracks


def get_mp3_url(identifier: str) -> str:
    url = f"https://archive.org/metadata/{urllib.parse.quote(identifier)}/files"
    data = fetch_json(url)
    files = data.get("result", [])
    for f in files:
        name = f.get("name", "")
        if name.lower().endswith(".mp3"):
            return f"https://archive.org/download/{urllib.parse.quote(identifier)}/{urllib.parse.quote(name)}"
    return ""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, obj: dict, code: int = 200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(HTML_PAGE)))
            self.end_headers()
            self.wfile.write(HTML_PAGE)
        elif parsed.path == "/api/search":
            qs = urllib.parse.parse_qs(parsed.query)
            q = qs.get("q", [""])[0].strip()
            if not q:
                self._send_json({"tracks": []})
                return
            try:
                tracks = search_audius(q)
                if not tracks:
                    tracks = search_archive(q)
                self._send_json({"tracks": tracks})
            except Exception as e:
                try:
                    tracks = search_archive(q)
                    self._send_json({"tracks": tracks})
                except Exception:
                    self._send_json({"error": str(e)}, 500)
        elif parsed.path == "/api/stream_url":
            qs = urllib.parse.parse_qs(parsed.query)
            ident = qs.get("id", [""])[0].strip()
            if not ident:
                self._send_json({"url": ""})
                return
            if ident.startswith("url:"):
                self._send_json({"url": ident[4:]})
                return
            try:
                mp3 = get_mp3_url(ident)
                self._send_json({"url": mp3})
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
        else:
            self.send_error(404)


class ThreadingTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    print(f"iPadMusic listening on http://0.0.0.0:{PORT}")
    with ThreadingTCPServer(("0.0.0.0", PORT), Handler) as httpd:
        httpd.serve_forever()
