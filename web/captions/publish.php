<?php
// Church Translate — publish endpoint (operator -> Bluehost).
//
// The operator app's Flask server POSTs one finalized caption here (server to
// server, so the token never touches a browser and there is no CORS). Body is
// JSON: {"id","text","done","lang"?,"src"?,"t"?,"band"?} to add/update a segment, or {"action":"clear"} to
// wipe the wall between services. Auth: X-Publish-Token header must equal
// PUBLISH_TOKEN.
//
// Languages on request: {"action":"menu","on":[..],"speech":[..],"offer":[..],"names":{..}} every few
// seconds while Áron takes requests ({"action":"menu","off":true} when it stops). The
// answer carries how many phones read or ask for each language: {"ok":true,"want":{"pt":2}}.
// See ask-store.php and ask.php.
//
// Store (captions.json): {"epoch","rev","segs":[{"id","text","done","lang"?}]}.
//   lang   the language the caption was translated into ("ro", "en"), when the
//          app sends it, so a bilingual website can show each language its own
//   src    the words the caption translates, and t when the first of them was
//          spoken (epoch ms): kept for the archive (feed.php leaves them out)
//   band   with three languages or more, which band the caption is in (0: the
//          main one); a phone then shows the one language its reader picks
//   epoch  bumped on clear, so the viewer knows to reset its screen
//   rev    monotonic; every change bumps it, so feed.php can short-circuit polls
//   segs   last MAX_SEGS segments, in order; an edit updates the segment in place
//          under the same id (never a duplicate).

require __DIR__ . '/config.php';
// Tolerate a config.php written before audio/archive existed: fall back to sane
// defaults so publishing never fatals on a missing constant. Only ARCHIVE_KEY has
// no safe default — the archive pages refuse to serve until it is set.
if (!defined('CLIPS_DIR'))     define('CLIPS_DIR', __DIR__ . '/clips');
if (!defined('ARCHIVE_DIR'))   define('ARCHIVE_DIR', __DIR__ . '/archive');
if (!defined('KEEP_SESSIONS')) define('KEEP_SESSIONS', 20);

// Recursively delete a directory tree. Used only to prune archived services
// older than KEEP_SESSIONS; never touches anything outside ARCHIVE_DIR.
function ct_rmtree($dir) {
    if (!is_dir($dir)) { @unlink($dir); return; }
    foreach (scandir($dir) as $e) {
        if ($e === '.' || $e === '..') continue;
        $p = $dir . '/' . $e;
        is_dir($p) ? ct_rmtree($p) : @unlink($p);
    }
    @rmdir($dir);
}

// The whole service, line by line. The store keeps only the last MAX_SEGS lines (what
// viewers need), so every line written, and every later fix of one, is also appended
// to ARCHIVE_DIR/live/<epoch>.jsonl: {"at","id","text","done","lang"?,"src"?,"t"?},
// the last record of an id being its final form. Inside the htaccess-denied archive,
// so it's never served directly; a website archive reads it on the server, and Clear
// moves it into the service's folder as transcript.jsonl. Best-effort, like the rest.
function ct_ensure_archive_dir() {
    if (!is_dir(ARCHIVE_DIR)) {
        @mkdir(ARCHIVE_DIR, 0755, true);
        // The archive is served only through session.php (key-gated); deny any
        // direct download of the manifests and clips inside it.
        @file_put_contents(ARCHIVE_DIR . '/.htaccess',
            "Require all denied\n<IfModule !mod_authz_core.c>\nDeny from all\n</IfModule>\n");
    }
}
function ct_log_line($epoch, $seg) {
    try {
        if ((int) $epoch <= 0) return;
        ct_ensure_archive_dir();
        $dir = ARCHIVE_DIR . '/live';
        if (!is_dir($dir)) @mkdir($dir, 0755, true);
        @file_put_contents($dir . '/' . (int) $epoch . '.jsonl',
            json_encode(['at' => time()] + $seg, JSON_UNESCAPED_UNICODE) . "\n", FILE_APPEND | LOCK_EX);
    } catch (\Throwable $e) {}
}

// Roll a finished service into ARCHIVE_DIR/<YYYY-MM-DD_HHMM>/ so it can be browsed
// and replayed later: a session.json manifest plus the session's clips, moved out
// of the live clips folder. Called on Clear, before the store is reset. Empty
// services (no captions) are skipped. Best-effort: an archive hiccup must not stop
// the wall being cleared, so failures are swallowed.
function ct_archive_session($store) {
    try {
        $segs = $store['segs'] ?? [];
        if (!is_array($segs) || count($segs) === 0) return;   // nothing spoken — skip
        $epoch = (int) ($store['epoch'] ?? 0);
        if ($epoch <= 0) return;

        ct_ensure_archive_dir();
        // Folder name is the service's start, host-local. A rare second service in
        // the same minute gets a -2, -3… suffix rather than clobbering the first.
        $stamp = date('Y-m-d_Hi', $epoch);
        $dest  = ARCHIVE_DIR . '/' . $stamp;
        for ($i = 2; is_dir($dest); $i++) $dest = ARCHIVE_DIR . '/' . $stamp . '-' . $i;
        if (!@mkdir($dest, 0755, true)) return;

        // Move the session's clips (if any) alongside the manifest, and note which
        // segments have audio so the replay page knows what to offer.
        $withAudio = 0;
        $src = CLIPS_DIR . '/' . $epoch;
        if (is_dir($src)) {
            @mkdir($dest . '/clips', 0755, true);
            foreach (scandir($src) as $e) {
                if ($e === '.' || $e === '..') continue;
                if (@rename($src . '/' . $e, $dest . '/clips/' . $e) && substr($e, -4) === '.mp3') $withAudio++;
            }
            ct_rmtree($src);
        }

        // The whole service's lines (the store holds only the last MAX_SEGS).
        $log = ARCHIVE_DIR . '/live/' . $epoch . '.jsonl';
        $full = is_file($log) && @rename($log, $dest . '/transcript.jsonl');

        $manifest = [
            'stamp'    => $stamp,
            'started'  => $epoch,
            'ended'    => (int) ($store['t1'] ?? $epoch),
            'duration' => max(0, (int) ($store['t1'] ?? $epoch) - $epoch),
            'segs'     => array_values($segs),
            'count'    => count($segs),
            'clips'    => $withAudio,
            'transcript' => $full ? 'transcript.jsonl' : '',
        ];
        @file_put_contents($dest . '/session.json',
            json_encode($manifest, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT));

        // Prune the oldest services beyond KEEP_SESSIONS.
        $all = array_filter(glob(ARCHIVE_DIR . '/*', GLOB_ONLYDIR) ?: [], fn($d) => basename($d) !== 'live');
        if (count($all) > KEEP_SESSIONS) {
            sort($all);   // stamps sort chronologically
            foreach (array_slice($all, 0, count($all) - KEEP_SESSIONS) as $old) ct_rmtree($old);
        }
    } catch (\Throwable $e) {
        // swallow — clearing the wall must always succeed
    }
}

header('Content-Type: application/json; charset=utf-8');

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
    http_response_code(405);
    echo json_encode(['error' => 'POST only']);
    exit;
}

$body = json_decode(file_get_contents('php://input'), true);
if (!is_array($body)) $body = [];

$token = $_SERVER['HTTP_X_PUBLISH_TOKEN'] ?? ($body['token'] ?? '');
if (!hash_equals(PUBLISH_TOKEN, (string) $token)) {
    http_response_code(403);
    echo json_encode(['error' => 'bad token']);
    exit;
}

// Languages on request: what the service offers goes in, what the phones want comes back.
// Before the caption store is opened: this one is asked every few seconds.
if (($body['action'] ?? '') === 'menu') {
    require_once __DIR__ . '/ask-store.php';
    [$afp, $asks] = ct_asks_open();
    if (!$afp) {
        http_response_code(500);
        echo json_encode(['error' => 'store not writable']);
        exit;
    }
    $now = time();
    $on    = ct_ask_codes($body['on'] ?? [], 5);
    $offer = ct_ask_codes($body['offer'] ?? [], ASK_MAX_MENU);
    $asks['menu'] = !empty($body['off']) ? null : [
        'at'     => $now,
        'on'     => $on,
        'speech' => ct_ask_codes($body['speech'] ?? [], 5),
        'offer'  => $offer,
        'names'  => ct_ask_names($body['names'] ?? [], array_merge($on, $offer)),
    ];
    ct_asks_prune($asks, $now);
    ct_asks_close($afp, $asks);
    echo json_encode(['ok' => true, 'want' => (object) ct_asks_count($asks)]);
    exit;
}

$fp = fopen(STORE_FILE, 'c+');
if (!$fp) {
    http_response_code(500);
    echo json_encode(['error' => 'store not writable']);
    exit;
}
flock($fp, LOCK_EX);
$raw = stream_get_contents($fp);
$store = json_decode($raw, true);
if (!is_array($store) || !isset($store['segs'])) {
    $store = ['epoch' => time(), 'rev' => 0, 't1' => time(), 'segs' => []];
}

$action = $body['action'] ?? 'seg';
if ($action === 'clear') {
    ct_archive_session($store);   // roll the finished service off to the archive first
    $store = ['epoch' => time(), 'rev' => $store['rev'] + 1, 't1' => time(), 'segs' => []];
} else {
    $id = (string) ($body['id'] ?? '');
    if ($id === '') {
        flock($fp, LOCK_UN);
        fclose($fp);
        http_response_code(400);
        echo json_encode(['error' => 'missing id']);
        exit;
    }
    $text = (string) ($body['text'] ?? '');
    if (mb_strlen($text) > 2000) $text = mb_substr($text, 0, 2000);  // display text; never long
    $done = !empty($body['done']);
    $lang = strtolower(preg_replace('/[^A-Za-z-]/', '', (string) ($body['lang'] ?? '')));
    $lang = substr($lang, 0, 12);
    $src = (string) ($body['src'] ?? '');
    if (mb_strlen($src) > 2000) $src = mb_substr($src, 0, 2000);
    $t = (int) ($body['t'] ?? 0);
    // Three languages or more: every caption is in a band (0 is the service's main one), and
    // a phone shows the one language its reader picks (index.html).
    $band = isset($body['band']) && is_int($body['band']) ? max(0, min(7, $body['band'])) : null;

    $found = false;
    foreach ($store['segs'] as &$s) {                 // edit-in-place by id
        if (($s['id'] ?? null) === $id) {
            $s['text'] = $text;
            $s['done'] = $done;
            if ($lang !== '') $s['lang'] = $lang;
            if ($src !== '' && empty($s['src'])) $s['src'] = $src;
            if ($t > 0 && empty($s['t'])) $s['t'] = $t;
            if ($band !== null) $s['band'] = $band;
            $found = true;
            break;
        }
    }
    unset($s);
    if (!$found) $store['segs'][] = ['id' => $id, 'text' => $text, 'done' => $done] + ($lang !== '' ? ['lang' => $lang] : [])
        + ($src !== '' ? ['src' => $src] : []) + ($t > 0 ? ['t' => $t] : []) + ($band !== null ? ['band' => $band] : []);
    foreach ($store['segs'] as $s) {                  // the line as it now stands, to the full log
        if (($s['id'] ?? null) === $id) { ct_log_line($store['epoch'] ?? 0, $s); break; }
    }
    if (count($store['segs']) > MAX_SEGS) {
        $store['segs'] = array_slice($store['segs'], -MAX_SEGS);
    }
    $store['rev']++;
    $store['t1'] = time();   // last activity — the archive uses it for duration
}

rewind($fp);
ftruncate($fp, 0);
fwrite($fp, json_encode($store, JSON_UNESCAPED_UNICODE));
fflush($fp);
flock($fp, LOCK_UN);
fclose($fp);

echo json_encode(['ok' => true, 'rev' => $store['rev'], 'epoch' => $store['epoch']]);
