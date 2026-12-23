import json
import secrets
import urllib.request
import webbrowser
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

BASE = Path(__file__).resolve().parent
CONFIG_FILE = BASE / "config.json"

DEFAULT_CONFIG = {
    "trailer_folder": r"K:\Trailers",
    "poster_folder": r"K:\Trailers\Posters",
    "caddy_url": "http://192.168.1.172:8080",
    "home_assistant_url": "http://192.168.1.155:8123",
    "pc_ip": "192.168.1.172",
    "port": 8082,
    "tablets": {
        "Dining table": "51d8d56c99c1a77287fc7b0df3a66e54"
    }
}

if not CONFIG_FILE.exists():
    config = dict(DEFAULT_CONFIG)
    config["control_token"] = secrets.token_urlsafe(24)
    config["webhook_id"] = secrets.token_urlsafe(32)
    CONFIG_FILE.write_text(
        json.dumps(config, indent=2),
        encoding="utf-8"
    )

CONFIG = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))

TRAILERS = Path(CONFIG["trailer_folder"])
POSTERS = Path(CONFIG["poster_folder"])
CADDY = CONFIG["caddy_url"].rstrip("/")
HA = CONFIG["home_assistant_url"].rstrip("/")
PREFIX = "/" + CONFIG["control_token"] + "/"

VIDEO_EXTENSIONS = {".mp4", ".m4v", ".mkv", ".webm", ".mov"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

CONTROL_URL = (
    f"http://{CONFIG['pc_ip']}:{CONFIG['port']}{PREFIX}"
)

AUTOMATION = """
alias: Cinema - Tablet poster and trailer
description: Receives selections from the local kiosk selector.
triggers:
  - trigger: webhook
    webhook_id: WEBHOOK_ID
    allowed_methods:
      - POST
    local_only: true
conditions:
  - condition: template
    value_template: >-
      {{ trigger.json.device_id in DEVICE_IDS }}
actions:
  - action: fully_kiosk.load_url
    data:
      device_id: "{{ trigger.json.device_id }}"
      url: "{{ trigger.json.url }}"
mode: queued
max: 20
""".strip()

AUTOMATION = AUTOMATION.replace(
    "WEBHOOK_ID", json.dumps(CONFIG["webhook_id"])
).replace(
    "DEVICE_IDS", json.dumps(list(CONFIG["tablets"].values()))
)

DASHBOARD_CARD = f"""
type: button
name: Tablet cinema displays
icon: mdi:tablet-dashboard
tap_action:
  action: url
  url_path: {json.dumps(CONTROL_URL)}
""".strip()

(BASE / "Home-Assistant-Automation.yaml").write_text(
    AUTOMATION + "\n", encoding="utf-8"
)
(BASE / "Home-Assistant-Dashboard-Card.yaml").write_text(
    DASHBOARD_CARD + "\n", encoding="utf-8"
)
(BASE / "Control-Link.txt").write_text(
    CONTROL_URL + "\n", encoding="utf-8"
)


def catalog():
    if not TRAILERS.is_dir():
        raise ValueError(f"Trailer folder not found: {TRAILERS}")
    if not POSTERS.is_dir():
        raise ValueError(f"Poster folder not found: {POSTERS}")

    root = TRAILERS.resolve()
    videos = defaultdict(list)
    images = defaultdict(list)

    # Only scan the trailer folder itself, not Previews or other subfolders.
    for path in TRAILERS.iterdir():
        if (
            path.is_file()
            and path.suffix.lower() in VIDEO_EXTENSIONS
            and path.resolve().is_relative_to(root)
        ):
            videos[path.stem.casefold()].append(path)

    for path in POSTERS.iterdir():
        if (
            path.is_file()
            and path.suffix.lower() in IMAGE_EXTENSIONS
            and path.resolve().is_relative_to(root)
        ):
            images[path.stem.casefold()].append(path)

    films = []
    warnings = []

    for key in sorted(set(videos) | set(images)):
        video_matches = videos.get(key, [])
        image_matches = images.get(key, [])

        if not video_matches:
            warnings.append(
                f"No matching trailer: {image_matches[0].name}"
            )
            continue

        if not image_matches:
            warnings.append(
                f"No matching poster: {video_matches[0].name}"
            )
            continue

        if len(video_matches) != 1 or len(image_matches) != 1:
            warnings.append(
                f"Multiple files share the name '{key}'. "
                "Keep one trailer and one poster for this name."
            )
            continue

        video = video_matches[0]
        image = image_matches[0]

        video_relative = video.resolve().relative_to(root).as_posix()
        image_relative = image.resolve().relative_to(root).as_posix()

        films.append({
            "id": video.name,
            "name": video.stem,
            "video": video_relative,
            "poster": image_relative,
            "thumbnail": CADDY + "/" + quote(image_relative, safe="/")
        })

    return {
        "films": films,
        "warnings": warnings,
        "tablets": CONFIG["tablets"]
    }


def send_to_home_assistant(device_id, url):
    payload = json.dumps({
        "device_id": device_id,
        "url": url
    }).encode("utf-8")

    request = urllib.request.Request(
        HA + "/api/webhook/" + CONFIG["webhook_id"],
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urllib.request.urlopen(request, timeout=10) as response:
        response.read()


PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tablet Cinema Displays</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }

  body {
    margin: 0;
    background: #111613;
    color: #eef2e9;
    font: 16px system-ui, sans-serif;
  }

  main {
    max-width: 1100px;
    margin: auto;
    padding: 30px 20px;
  }

  small {
    color: #aabd9e;
    letter-spacing: .16em;
  }

  h1 {
    font: normal 36px Georgia, serif;
    margin: 14px 0;
  }

  p {
    line-height: 1.5;
    color: #bdc6b9;
  }

  section {
    background: #1c251f;
    padding: 20px;
    margin: 20px 0;
    border-radius: 14px;
  }

  h2 { font-size: 19px; margin-top: 0; }

  .options {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 20px;
  }

  label {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    min-height: 44px;
  }

  input[type="checkbox"] {
    width: 20px;
    height: 20px;
    accent-color: #abc997;
  }

  input[type="number"] {
    width: 90px;
    padding: 10px;
    background: #101713;
    border: 1px solid #5c6c59;
    border-radius: 8px;
    color: white;
  }

  #search {
    width: 100%;
    padding: 12px;
    margin-bottom: 16px;
    background: #101713;
    color: white;
    border: 1px solid #5c6c59;
    border-radius: 8px;
    font-size: 16px;
  }

  button {
    min-height: 44px;
    padding: 11px 16px;
    border: 1px solid #5c6c59;
    border-radius: 9px;
    background: #304034;
    color: white;
    cursor: pointer;
    font: inherit;
  }

  button:disabled { opacity: .45; cursor: default; }

  .primary {
    background: #acc997;
    color: #172014;
    font-weight: 700;
  }

  #films {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
    gap: 16px;
  }

  .film {
    padding: 8px;
    background: #121a15;
    border: 2px solid transparent;
    text-align: left;
  }

  .film[aria-pressed="true"] {
    border-color: #b4d09f;
    background: #304034;
  }

  .film img {
    display: block;
    width: 100%;
    aspect-ratio: 2 / 3;
    object-fit: contain;
    background: black;
    border-radius: 5px;
  }

  .film span {
    display: block;
    padding: 10px 3px 4px;
    overflow-wrap: anywhere;
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-top: 16px;
  }

  #message {
    white-space: pre-line;
    overflow-wrap: anywhere;
  }

  #warnings {
    white-space: pre-line;
    color: #e8c393;
    font-size: 14px;
  }
</style>
</head>

<body>
<main>
  <small>THE OLD METHODIST CHAPEL</small>
  <h1>Tablet cinema displays</h1>
  <p>Choose a film and send its poster and trailer to your tablets.</p>

  <section>
    <h2>Tablets</h2>
    <div id="tablets" class="options"></div>
  </section>

  <section>
    <h2>Playback</h2>
    <div class="options">
      <label>
        <input id="auto" type="checkbox" checked>
        Autoplay
      </label>

      <label>
        <input id="sound" type="checkbox" checked>
        Sound
      </label>

      <label>
        Poster interval
        <input id="minutes" type="number"
               value="10" min="1" max="120">
        minutes
      </label>
    </div>

    <p id="selected">No film selected.</p>

    <div class="actions">
      <button id="send" class="primary" disabled>Show on tablets</button>
      <button id="now" disabled>Play trailer now</button>
      <button id="refresh">Refresh files</button>
    </div>

    <p id="message" role="status"></p>
  </section>

  <section>
    <h2>Films</h2>
    <input id="search" type="search"
           placeholder="Find a film…" aria-label="Find a film">
    <div id="films"></div>
    <p id="warnings"></p>
  </section>
</main>

<script>
const $ = id => document.getElementById(id);
let films = [];
let selected = null;
let busy = false;

async function request(path, body) {
  const response = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: body ? {"Content-Type": "application/json"} : {},
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store"
  });

  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed.");
  return data;
}

function updateButtons() {
  const hasTablet = !!document.querySelector("#tablets input:checked");
  $("send").disabled = busy || !selected || !hasTablet;
  $("now").disabled = busy || !selected || !hasTablet;
}

function drawFilms() {
  $("films").replaceChildren();
  const query = $("search").value.toLowerCase();

  for (const film of films.filter(f => f.name.toLowerCase().includes(query))) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "film";
    button.setAttribute("aria-pressed", String(selected === film.id));

    const image = document.createElement("img");
    image.src = film.thumbnail;
    image.alt = film.name + " poster";
    image.loading = "lazy";

    const name = document.createElement("span");
    name.textContent = film.name;

    button.append(image, name);
    button.onclick = () => {
      selected = film.id;
      $("selected").textContent = "Selected: " + film.name;
      drawFilms();
      updateButtons();
    };

    $("films").append(button);
  }
}

async function refresh() {
  try {
    const previous = new Set(
      [...document.querySelectorAll("#tablets input:checked")]
        .map(input => input.value)
    );
    const firstLoad = !$("tablets").children.length;

    const data = await request("catalog");
    films = data.films;

    if (!films.some(f => f.id === selected)) {
      selected = null;
      $("selected").textContent = "No film selected.";
    }

    $("tablets").replaceChildren();

    for (const [name, id] of Object.entries(data.tablets)) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = id;
      input.checked = firstLoad || previous.has(id);
      input.onchange = updateButtons;
      label.append(input, document.createTextNode(name));
      $("tablets").append(label);
    }

    $("warnings").textContent = data.warnings.join("\n");
    if (!films.length) {
      $("message").textContent =
        "No matching pairs found. Check the folders and filenames.";
    } else {
      $("message").textContent = films.length + " matching film(s) found.";
    }

    drawFilms();
    updateButtons();
  } catch (error) {
    $("message").textContent = error.message;
  }
}

async function send(playNow) {
  busy = true;
  updateButtons();
  $("message").textContent = "Sending selection…";

  try {
    const devices = [
      ...document.querySelectorAll("#tablets input:checked")
    ].map(input => input.value);

    const result = await request("display", {
      film: selected,
      devices,
      auto: $("auto").checked,
      sound: $("sound").checked,
      minutes: Number($("minutes").value),
      play_now: playNow
    });

    $("message").textContent = result.message;
  } catch (error) {
    $("message").textContent = error.message;
  } finally {
    busy = false;
    updateButtons();
  }
}

$("search").oninput = drawFilms;
$("refresh").onclick = refresh;
$("send").onclick = () => send(false);
$("now").onclick = () => send(true);
refresh();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, data, status=200, content_type="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlsplit(self.path).path

        if path == PREFIX:
            self.respond(
                PAGE.encode("utf-8"),
                content_type="text/html; charset=utf-8"
            )
        elif path == PREFIX + "catalog":
            try:
                self.respond(catalog())
            except Exception as error:
                self.respond({"error": str(error)}, 400)
        else:
            self.respond({"error": "Use the private control link."}, 404)

    def do_POST(self):
        if urlsplit(self.path).path != PREFIX + "display":
            self.respond({"error": "Not found."}, 404)
            return

        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):
            self.respond({"error": "Request origin rejected."}, 403)
            return

        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 16384:
                raise ValueError("Invalid request size.")

            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("Invalid request.")

            devices = body.get("devices", [])
            allowed_devices = set(CONFIG["tablets"].values())

            if (
                not isinstance(devices, list)
                or not devices
                or any(not isinstance(d, str) for d in devices)
                or not set(devices).issubset(allowed_devices)
            ):
                raise ValueError("Select a configured tablet.")

            minutes = int(body.get("minutes", 10))
            if not 1 <= minutes <= 120:
                raise ValueError("Choose an interval from 1 to 120 minutes.")

            films = catalog()["films"]
            film = next(
                (f for f in films if f["id"] == body.get("film")),
                None
            )
            if film is None:
                raise ValueError("Film pair no longer available. Refresh files.")

            parameters = {
                "poster": film["poster"],
                "video": film["video"],
                "auto": "1" if body.get("auto", True) else "0",
                "muted": "0" if body.get("sound", True) else "1",
                "delay": str(minutes * 60),
                "v": secrets.token_hex(4)
            }

            if body.get("play_now"):
                parameters["play"] = "1"

            url = CADDY + "/cinema.html?" + urlencode(parameters)
            sent = 0

            for device_id in dict.fromkeys(devices):
                try:
                    send_to_home_assistant(device_id, url)
                    sent += 1
                except Exception:
                    self.respond({
                        "error": (
                            f"Sent {sent} request(s), then Home Assistant "
                            "could not be reached or rejected the request. "
                            "Check its address and connection."
                        )
                    }, 502)
                    return

            self.respond({
                "message": (
                    f"Sent to Home Assistant for {sent} tablet(s). "
                    "Check the tablet display. If unchanged, check "
                    "the automation is enabled and inspect its trace."
                )
            })

        except Exception as error:
            self.respond({"error": str(error)}, 400)


if __name__ == "__main__":
    server = ThreadingHTTPServer(
        ("0.0.0.0", int(CONFIG["port"])),
        Handler
    )

    print("\nTablet cinema selector")
    print("Control page:", CONTROL_URL)
    print("\nHome Assistant files generated in:", BASE)
    print("Keep this window open. Ctrl+C stops the selector.\n")

    webbrowser.open(CONTROL_URL)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()